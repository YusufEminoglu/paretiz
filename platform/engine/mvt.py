"""Minimal Mapbox Vector Tile 2.1 encoder (dependency-free).

Same encoding logic as the DİRİ platform's ``mvt.py`` (same author). PARETİZ serves
building footprints and road segments as vector tiles so the browser only loads what
is on screen, instead of capped bbox GeoJSON pages.

Wire format reference: https://github.com/mapbox/vector-tile-spec/tree/master/2.1
"""

from __future__ import annotations

import math
import struct
from typing import Any, Iterable, Sequence

from shapely.geometry import LineString, MultiLineString, MultiPoint, MultiPolygon, Point, Polygon, box
from shapely.geometry.base import BaseGeometry


EXTENT = 4096

# Geometry command ids from the spec.
_MOVE_TO = 1
_LINE_TO = 2
_CLOSE_PATH = 7

_GEOM_POINT = 1
_GEOM_LINESTRING = 2
_GEOM_POLYGON = 3

MAX_LATITUDE = 85.05112877980659


# =============================================================================
# Protobuf primitives
# =============================================================================

def _varint(value: int) -> bytes:
    if value < 0:
        raise ValueError("varint cannot encode a negative value")
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _key(field: int, wire_type: int) -> bytes:
    return _varint((field << 3) | wire_type)


def _bytes_field(field: int, payload: bytes) -> bytes:
    return _key(field, 2) + _varint(len(payload)) + payload


def _string_field(field: int, value: str) -> bytes:
    return _bytes_field(field, value.encode("utf-8"))


def _varint_field(field: int, value: int) -> bytes:
    return _key(field, 0) + _varint(value)


def _packed_uint32(field: int, values: Sequence[int]) -> bytes:
    payload = b"".join(_varint(value) for value in values)
    return _bytes_field(field, payload)


def _zigzag(value: int) -> int:
    return (value << 1) ^ (value >> 31)


def _encode_value(value: Any) -> bytes:
    """Encode one `Value` message. Bools are checked before ints on purpose."""
    if isinstance(value, bool):
        return _varint_field(7, 1 if value else 0)
    if isinstance(value, int):
        if value >= 0:
            return _varint_field(5, value)
        return _key(6, 0) + _varint((value << 1) ^ (value >> 63))
    if isinstance(value, float):
        return _key(3, 1) + struct.pack("<d", value)
    return _string_field(1, str(value))


# =============================================================================
# Tile geometry
# =============================================================================

def tile_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """West, south, east, north of an XYZ tile in WGS84 degrees."""
    n = 1 << z
    west = x / n * 360.0 - 180.0
    east = (x + 1) / n * 360.0 - 180.0
    north = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    south = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n))))
    return west, south, east, north


def tile_envelope(z: int, x: int, y: int, buffer_px: int = 64):
    """Tile bounds grown by a pixel buffer so clipped polygons stay seamless."""
    west, south, east, north = tile_bounds(z, x, y)
    pad_x = (east - west) * buffer_px / EXTENT
    pad_y = (north - south) * buffer_px / EXTENT
    return box(west - pad_x, south - pad_y, east + pad_x, north + pad_y)


def _projector(z: int, x: int, y: int):
    n = 1 << z

    def project(lon: float, lat: float) -> tuple[int, int]:
        clamped = max(-MAX_LATITUDE, min(MAX_LATITUDE, lat))
        radians = math.radians(clamped)
        world_x = (lon + 180.0) / 360.0 * n
        world_y = (1.0 - math.log(math.tan(radians) + 1.0 / math.cos(radians)) / math.pi) / 2.0 * n
        return (
            int(round((world_x - x) * EXTENT)),
            int(round((world_y - y) * EXTENT)),
        )

    return project


def _ring_points(coords: Iterable[Sequence[float]], project) -> list[tuple[int, int]]:
    points: list[tuple[int, int]] = []
    for coord in coords:
        point = project(coord[0], coord[1])
        if not points or points[-1] != point:
            points.append(point)
    # A closed ring repeats its first point; ClosePath re-adds it.
    if len(points) > 1 and points[0] == points[-1]:
        points.pop()
    return points


def _signed_area(points: Sequence[tuple[int, int]]) -> int:
    """Surveyor's formula (doubled) in tile space, where y grows downward."""
    total = 0
    for index in range(len(points)):
        x1, y1 = points[index]
        x2, y2 = points[(index + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return total


def _encode_line(points: Sequence[tuple[int, int]], cursor: list[int], close: bool) -> list[int]:
    commands: list[int] = [(_MOVE_TO & 0x7) | (1 << 3)]
    commands.append(_zigzag(points[0][0] - cursor[0]))
    commands.append(_zigzag(points[0][1] - cursor[1]))
    cursor[0], cursor[1] = points[0]

    if len(points) > 1:
        commands.append((_LINE_TO & 0x7) | ((len(points) - 1) << 3))
        for point in points[1:]:
            commands.append(_zigzag(point[0] - cursor[0]))
            commands.append(_zigzag(point[1] - cursor[1]))
            cursor[0], cursor[1] = point
    if close:
        commands.append((_CLOSE_PATH & 0x7) | (1 << 3))
    return commands


def _encode_polygon(polygon: Polygon, project, cursor: list[int]) -> list[int]:
    commands: list[int] = []
    rings = [(polygon.exterior, True)] + [(ring, False) for ring in polygon.interiors]
    for ring, is_exterior in rings:
        points = _ring_points(ring.coords, project)
        if len(points) < 3:
            continue
        area = _signed_area(points)
        if area == 0:
            continue
        # Exterior rings must have positive area, interior rings negative.
        if (area < 0) if is_exterior else (area > 0):
            points.reverse()
        commands.extend(_encode_line(points, cursor, close=True))
    return commands


def _encode_geometry(geometry: BaseGeometry, project) -> tuple[int, list[int]]:
    """Return the MVT geometry type and its command sequence, or (0, [])."""
    cursor = [0, 0]

    if isinstance(geometry, Point):
        return _GEOM_POINT, _encode_line([project(geometry.x, geometry.y)], cursor, close=False)[:3]
    if isinstance(geometry, MultiPoint):
        points = [project(part.x, part.y) for part in geometry.geoms]
        if not points:
            return 0, []
        commands: list[int] = [(_MOVE_TO & 0x7) | (len(points) << 3)]
        for point in points:
            commands.append(_zigzag(point[0] - cursor[0]))
            commands.append(_zigzag(point[1] - cursor[1]))
            cursor[0], cursor[1] = point
        return _GEOM_POINT, commands
    if isinstance(geometry, LineString):
        points = _ring_points(geometry.coords, project)
        if len(points) < 2:
            return 0, []
        return _GEOM_LINESTRING, _encode_line(points, cursor, close=False)
    if isinstance(geometry, MultiLineString):
        commands = []
        for part in geometry.geoms:
            points = _ring_points(part.coords, project)
            if len(points) >= 2:
                commands.extend(_encode_line(points, cursor, close=False))
        return (_GEOM_LINESTRING, commands) if commands else (0, [])
    if isinstance(geometry, Polygon):
        commands = _encode_polygon(geometry, project, cursor)
        return (_GEOM_POLYGON, commands) if commands else (0, [])
    if isinstance(geometry, MultiPolygon):
        commands = []
        for part in geometry.geoms:
            commands.extend(_encode_polygon(part, project, cursor))
        return (_GEOM_POLYGON, commands) if commands else (0, [])
    if hasattr(geometry, "geoms"):  # GeometryCollection from a clip
        polygons = [part for part in geometry.geoms if isinstance(part, (Polygon, MultiPolygon))]
        if polygons:
            return _encode_geometry(MultiPolygon(
                [p for part in polygons
                 for p in (part.geoms if isinstance(part, MultiPolygon) else [part])]
            ), project)
    return 0, []


# =============================================================================
# Tile assembly
# =============================================================================

def encode_layer(
    name: str,
    features: Sequence[tuple[BaseGeometry, dict[str, Any], int]],
    z: int, x: int, y: int,
) -> bytes:
    """Encode one MVT layer from (geometry, properties, feature id) triples."""
    project = _projector(z, x, y)
    keys: list[str] = []
    key_index: dict[str, int] = {}
    values: list[bytes] = []
    value_index: dict[tuple[str, Any], int] = {}
    encoded_features: list[bytes] = []

    for geometry, properties, feature_id in features:
        if geometry is None or geometry.is_empty:
            continue
        geom_type, commands = _encode_geometry(geometry, project)
        if not commands:
            continue

        tags: list[int] = []
        for key, value in (properties or {}).items():
            if value is None:
                continue
            if key not in key_index:
                key_index[key] = len(keys)
                keys.append(key)
            marker = (type(value).__name__, value)
            if marker not in value_index:
                value_index[marker] = len(values)
                values.append(_encode_value(value))
            tags.append(key_index[key])
            tags.append(value_index[marker])

        body = _varint_field(1, int(feature_id))
        if tags:
            body += _packed_uint32(2, tags)
        body += _varint_field(3, geom_type)
        body += _packed_uint32(4, commands)
        encoded_features.append(_bytes_field(2, body))

    if not encoded_features:
        return b""

    payload = _string_field(1, name)
    payload += b"".join(encoded_features)
    payload += b"".join(_string_field(3, key) for key in keys)
    payload += b"".join(_bytes_field(4, value) for value in values)
    payload += _varint_field(5, EXTENT)
    payload += _varint_field(15, 2)
    return _bytes_field(3, payload)


def encode_tile(layers: Sequence[bytes]) -> bytes:
    """Concatenate already-encoded layers into a tile body."""
    return b"".join(layer for layer in layers if layer)
