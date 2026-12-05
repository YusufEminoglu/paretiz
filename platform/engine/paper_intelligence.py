"""PARETİZ mahalle/grid karar zekâsı ve mekânsal eşitsizlik motoru.

Makale 01'in kopyalanmış, salt-okunur analiz türevlerini tek bir Türkçe API
sözleşmesinde birleştirir. Mekânsal Gini ayrıştırması kullanıcının
``planx_geostats`` eklentisindeki Rey-Smith yaklaşımına uyarlanmıştır; QGIS
bağımlılığı içermez ve büyük grid kümeleri için eşdeğer O(n log n) toplam-pair
hesabı kullanır.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from typing import Any

import numpy as np


FUR_ILCELERI = {
    "BALCOVA", "BAYRAKLI", "BORNOVA", "BUCA", "CIGLI", "GAZIEMIR",
    "GUZELBAHCE", "KARABAGLAR", "KARSIYAKA", "KONAK", "NARLIDERE",
}
H3_COZUNURLUK = 9

MUDHALE_TURLERI = {
    "protect": "Koru",
    "upgrade": "İyileştir",
    "connect": "Bağla",
    "create": "Oluştur",
    "plan-check": "Plan kontrolü",
}

TETIKLEYICI_TR = {
    "currently_carries_assigned_demand": "Hâlihazırda atanmış talep taşıyan stratejik açık alan",
    "planned_UIP_park_not_yet_realized": "Uygulama imar planında park olup henüz gerçekleşmemiş alan",
    "debris_threatened_in_capacity_short_neighbourhood": "Kapasite açığı bulunan mahallede enkaz tehdidine açık bağlantı",
}

METRIKLER: dict[str, dict[str, dict[str, str]]] = {
    "mahalle": {
        "nufus": {"alan": "pop_total", "etiket": "2024 nüfusu", "birim": "kişi"},
        "nufus_yogunlugu": {"alan": "pop_density_per_km2", "etiket": "Nüfus yoğunluğu", "birim": "kişi/km²"},
        "yasli_orani": {"alan": "elderly_65_plus_share", "etiket": "65+ nüfus oranı", "birim": "oran"},
        "bagimlilik_orani": {"alan": "dependent_share", "etiket": "Yaş bağımlılığı oranı", "birim": "oran"},
        "bina_yogunlugu": {"alan": "building_density_per_km2", "etiket": "Bina yoğunluğu", "birim": "bina/km²"},
        "ortalama_yol_egimi": {"alan": "road_slope_pct_mean", "etiket": "Ortalama yol eğimi", "birim": "%"},
        "ag_2sfca": {"alan": "gaussian_2sfca_m2_per_person", "etiket": "Gaussian ağ 2SFCA", "birim": "m²/kişi"},
        "acil_yetersizlik": {"alan": "insufficiency_rate", "etiket": "Acil durum yetersizlik oranı", "birim": "oran"},
        "kirilganlik": {"alan": "vulnerability_index", "etiket": "Kırılganlık endeksi", "birim": "0–1"},
        "kirilgan_karsilanmayan": {"alan": "vulnerable_unserved_population", "etiket": "Kırılgan karşılanmayan nüfus", "birim": "kişi"},
        "kapasite_baskisi": {"alan": "capacity_pressure", "etiket": "Acil açık alan kapasite baskısı", "birim": "oran"},
        "ortalama_erisim_suresi": {"alan": "mean_cost_s", "etiket": "Ortalama acil erişim süresi", "birim": "saniye"},
    },
    "grid": {
        "nufus": {"alan": "population_2024_dasymetric", "etiket": "Dasimetrik nüfus", "birim": "kişi"},
        "ag_2sfca_400": {"alan": "green_2sfca_400m_access_m2_per_person", "etiket": "400 m ağ 2SFCA", "birim": "m²/kişi"},
        "ag_2sfca_800": {"alan": "green_2sfca_800m_access_m2_per_person", "etiket": "800 m ağ 2SFCA", "birim": "m²/kişi"},
        "ag_2sfca_1200": {"alan": "green_2sfca_1200m_access_m2_per_person", "etiket": "1200 m ağ 2SFCA", "birim": "m²/kişi"},
        "park_sayisi_800": {"alan": "green_2sfca_800m_accessible_supply_count", "etiket": "800 m içinde erişilen park", "birim": "adet"},
        "park_alani_800": {"alan": "green_2sfca_800m_accessible_supply_area_m2", "etiket": "800 m içinde erişilen park alanı", "birim": "m²"},
        "aga_baglanti": {"alan": "green_2sfca_network_snap_distance_m", "etiket": "Yaya ağına bağlantı mesafesi", "birim": "m"},
    },
    "h3": {
        "nufus": {"alan": "population_2024_dasymetric", "etiket": "H3 dasimetrik nüfus", "birim": "kişi"},
        "ag_2sfca_400": {"alan": "green_2sfca_400m_access_m2_per_person", "etiket": "H3 · 400 m ağ 2SFCA", "birim": "m²/kişi"},
        "ag_2sfca_800": {"alan": "green_2sfca_800m_access_m2_per_person", "etiket": "H3 · 800 m ağ 2SFCA", "birim": "m²/kişi"},
        "ag_2sfca_1200": {"alan": "green_2sfca_1200m_access_m2_per_person", "etiket": "H3 · 1200 m ağ 2SFCA", "birim": "m²/kişi"},
        "park_sayisi_800": {"alan": "green_2sfca_800m_accessible_supply_count", "etiket": "H3 · 800 m erişilen park", "birim": "adet"},
        "park_alani_800": {"alan": "green_2sfca_800m_accessible_supply_area_m2", "etiket": "H3 · 800 m erişilen park alanı", "birim": "m²"},
        "aga_baglanti": {"alan": "green_2sfca_network_snap_distance_m", "etiket": "H3 · yaya ağına bağlantı mesafesi", "birim": "m"},
    },
}


def _temiz_deger(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    return str(value)


def _bbox_dogrula(bbox: list[float] | tuple[float, ...] | None) -> tuple[float, float, float, float] | None:
    if bbox is None:
        return None
    if len(bbox) != 4:
        raise ValueError("bbox dört WGS84 değeri içermelidir.")
    values = tuple(float(value) for value in bbox)
    if not all(math.isfinite(value) for value in values) or values[0] >= values[2] or values[1] >= values[3]:
        raise ValueError("bbox sırası [min_lon, min_lat, max_lon, max_lat] olmalıdır.")
    return values


def mekansal_gini_hesapla(
    values: np.ndarray,
    coordinates: np.ndarray,
    *,
    k_neighbors: int = 8,
    permutations: int = 99,
    seed: int = 42,
) -> tuple[dict[str, Any], np.ndarray]:
    """PlanX GeoStats Lab ile eşdeğer Gini/mekânsal Gini ayrıştırması.

    Bütün gözlem çiftlerini belleğe yazmak yerine toplam mutlak farkı sıralı
    değerlerin kapalı formundan hesaplar. Komşu bileşeni simetrik KNN çiftleri
    üzerinden hesaplanır; komşu olmayan bileşen toplamdan çıkarılır.
    """
    from scipy.spatial import cKDTree

    y = np.asarray(values, dtype=float)
    xy = np.asarray(coordinates, dtype=float)
    finite = np.isfinite(y) & np.isfinite(xy).all(axis=1)
    y, xy = y[finite], xy[finite]
    if len(y) < 3:
        raise ValueError("Mekânsal Gini için en az üç geçerli gözlem gerekir.")
    if np.any(y < 0):
        raise ValueError("Gini analizi negatif değer kabul etmez.")
    k = min(max(1, int(k_neighbors)), len(y) - 1)
    tree = cKDTree(xy)
    _, nearest = tree.query(xy, k=k + 1)
    pairs = {
        (min(i, int(j)), max(i, int(j)))
        for i, row in enumerate(np.atleast_2d(nearest))
        for j in row[1:]
        if int(j) != i
    }
    pair_array = np.asarray(sorted(pairs), dtype=int)
    if not len(pair_array):
        raise ValueError("Seçilen komşuluk tanımı geçerli çift üretmedi.")

    ordered = np.sort(y)
    coefficients = 2.0 * np.arange(len(y)) - len(y) + 1.0
    pair_sum = float(np.dot(coefficients, ordered))
    neighbor_diffs = np.abs(y[pair_array[:, 0]] - y[pair_array[:, 1]])
    neighbor_sum = float(neighbor_diffs.sum())
    non_neighbor_sum = max(0.0, pair_sum - neighbor_sum)
    total_pairs = len(y) * (len(y) - 1) // 2
    neighbor_pairs = len(pair_array)
    non_neighbor_pairs = total_pairs - neighbor_pairs
    denominator = float(len(y) ** 2 * np.mean(y))
    gini = pair_sum / denominator if denominator > 0 else 0.0
    neighbor_component = neighbor_sum / denominator if denominator > 0 else 0.0
    non_neighbor_component = non_neighbor_sum / denominator if denominator > 0 else 0.0
    spatial_share = non_neighbor_sum / pair_sum if pair_sum > 0 else 0.0
    neighbor_avg = neighbor_sum / neighbor_pairs if neighbor_pairs else None
    non_neighbor_avg = non_neighbor_sum / non_neighbor_pairs if non_neighbor_pairs else None
    polarization = (
        non_neighbor_avg / neighbor_avg
        if neighbor_avg is not None and non_neighbor_avg is not None and neighbor_avg > 0
        else None
    )

    local_sum = np.zeros(len(y), dtype=float)
    local_count = np.zeros(len(y), dtype=int)
    np.add.at(local_sum, pair_array[:, 0], neighbor_diffs)
    np.add.at(local_sum, pair_array[:, 1], neighbor_diffs)
    np.add.at(local_count, pair_array[:, 0], 1)
    np.add.at(local_count, pair_array[:, 1], 1)
    local_contrast = np.divide(local_sum, local_count, out=np.zeros_like(local_sum), where=local_count > 0)

    expected = std = z_score = p_sim = None
    permutations = max(0, min(int(permutations), 9999))
    if permutations and pair_sum > 0 and non_neighbor_pairs > 0:
        rng = np.random.default_rng(int(seed))
        simulated = np.empty(permutations, dtype=float)
        for index in range(permutations):
            permuted = rng.permutation(y)
            perm_neighbor = float(np.abs(permuted[pair_array[:, 0]] - permuted[pair_array[:, 1]]).sum())
            simulated[index] = max(0.0, pair_sum - perm_neighbor) / denominator if denominator > 0 else 0.0
        expected = float(simulated.mean())
        std = float(simulated.std())
        z_score = float((non_neighbor_component - expected) / std) if std > 0 else 0.0
        p_sim = float((int(np.sum(simulated >= non_neighbor_component)) + 1) / (permutations + 1))

    result = {
        "gini": round(gini, 8),
        "komsu_bileseni": round(neighbor_component, 8),
        "komsu_olmayan_bilesen": round(non_neighbor_component, 8),
        "mekansal_gini_payi": round(spatial_share, 8),
        "mekansal_kutuplasma": round(polarization, 8) if polarization is not None else None,
        "gozlem_sayisi": len(y),
        "k_komsu": k,
        "komsu_cifti": neighbor_pairs,
        "komsu_olmayan_cift": non_neighbor_pairs,
        "permutasyon": permutations,
        "beklenen_komsu_olmayan_bilesen": round(expected, 8) if expected is not None else None,
        "standart_sapma": round(std, 8) if std is not None else None,
        "z_skoru": round(z_score, 6) if z_score is not None else None,
        "p_sim": round(p_sim, 6) if p_sim is not None else None,
    }
    return result, local_contrast


class PaperIntelligenceData:
    """Kopyalanmış Makale 01 türevleri için salt-okunur veri adaptörü."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._cache: dict[str, Any] = {}
        self.manifest_path = self.root / "manifest.json"

    def _require(self, name: str) -> Path:
        path = self.root / name
        if not path.is_file():
            raise RuntimeError(f"PARETİZ karar zekâsı kaynağı bulunamadı: {name}")
        return path

    def _mahalle(self):
        if "mahalle" in self._cache:
            return self._cache["mahalle"]
        import geopandas as gpd
        import pandas as pd

        frame = gpd.read_parquet(self._require("a01_fur_mahalle.parquet"))
        assignment = pd.read_csv(self._require("a09_table4_assignment_adequacy_by_mahalle.csv"))
        sfca = pd.read_csv(self._require("a09c_everyday_2sfca_main.csv"))
        roster = pd.read_csv(self._require("a13_intervention_typology_full_roster.csv"), low_memory=False)
        frame = frame.merge(assignment, on="unit_id", how="left", suffixes=("", "_tahsis"))
        frame = frame.merge(sfca, on="unit_id", how="left", suffixes=("", "_2sfca"))
        counts = roster.groupby(["unit_id", "final_class"]).size().unstack(fill_value=0)
        counts = counts.rename(columns={key: f"aday_{key.replace('-', '_')}" for key in counts.columns})
        frame = frame.merge(counts, left_on="unit_id", right_index=True, how="left")
        for kind in MUDHALE_TURLERI:
            column = f"aday_{kind.replace('-', '_')}"
            if column not in frame:
                frame[column] = 0
            frame[column] = frame[column].fillna(0).astype(int)
        self._cache["mahalle"] = frame
        return frame

    def _grid_source(self):
        if "grid_source" in self._cache:
            return self._cache["grid_source"]
        import geopandas as gpd

        frame = gpd.read_file(self._require("grid_green_space_2sfca.gpkg"), layer="grid_250m_green_space_2sfca")
        self._cache["grid_source"] = frame
        return frame

    def _grid(self):
        if "grid" in self._cache:
            return self._cache["grid"]
        frame = self._grid_source().copy()
        district = frame["population_mahalle_key"].fillna("").astype(str).str.split("|").str[0]
        frame = frame.loc[district.isin(FUR_ILCELERI)].copy()
        frame["unit_id"] = frame["grid_id"].astype(str)
        frame["mahalle_unit_id"] = frame["population_mahalle_key"].fillna("").astype(str)
        self._cache["grid"] = frame
        return frame

    def _h3(self):
        """Build a complete, true H3 r9 cover for all 11 FUR districts.

        H3 cells are never clipped: boundary cells remain genuine hexagons.
        ``overlap`` containment guarantees that the district union is covered.
        Metrics are transferred from the audited 250 m source grid by centroid;
        missing metric support remains NULL rather than becoming zero.
        """
        if "h3" in self._cache:
            return self._cache["h3"]
        import geopandas as gpd
        import h3
        import pandas as pd
        from shapely.geometry import Polygon, mapping

        fur_native = self._mahalle().geometry.union_all()
        fur_web = gpd.GeoSeries([fur_native], crs=5253).to_crs(4326).iloc[0]
        h3_shape = h3.geo_to_h3shape(mapping(fur_web))
        cells = sorted(h3.h3shape_to_cells_experimental(
            h3_shape, H3_COZUNURLUK, contain="overlap"
        ))
        polygons = [
            Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(cell)])
            for cell in cells
        ]
        frame = gpd.GeoDataFrame(
            {
                "h3_index": cells,
                "unit_id": cells,
                "h3_resolution": H3_COZUNURLUK,
                "index_system": "H3",
            },
            geometry=polygons,
            crs=4326,
        ).to_crs(5253)
        cell_area = frame.geometry.area
        frame["fur_overlap_share"] = (
            frame.geometry.intersection(fur_native).area / cell_area.replace(0, np.nan)
        ).clip(0, 1)

        source = self._grid_source().copy()
        source_centroids = source.geometry.centroid
        inside = source_centroids.within(fur_native)
        source = source.loc[inside].copy()
        centroid_web = gpd.GeoSeries(source_centroids.loc[inside], crs=source.crs).to_crs(4326)
        source["h3_index"] = [
            h3.latlng_to_cell(point.y, point.x, H3_COZUNURLUK)
            for point in centroid_web
        ]
        source = source.loc[source["h3_index"].isin(set(cells))].copy()
        grouped = source.groupby("h3_index", sort=False)
        aggregate = pd.DataFrame(index=pd.Index(cells, name="h3_index"))
        aggregate["source_250m_cell_count"] = grouped.size().reindex(cells)
        population_field = "population_2024_dasymetric"
        population = pd.to_numeric(source[population_field], errors="coerce")
        aggregate[population_field] = population.groupby(source["h3_index"]).sum(min_count=1).reindex(cells)

        access_fields = [
            "green_2sfca_400m_access_m2_per_person",
            "green_2sfca_800m_access_m2_per_person",
            "green_2sfca_1200m_access_m2_per_person",
        ]
        for field in access_fields:
            metric = pd.to_numeric(source[field], errors="coerce")
            valid = metric.notna() & population.notna() & (population > 0)
            numerator = (metric.loc[valid] * population.loc[valid]).groupby(source.loc[valid, "h3_index"]).sum()
            denominator = population.loc[valid].groupby(source.loc[valid, "h3_index"]).sum()
            aggregate[field] = (numerator / denominator.replace(0, np.nan)).reindex(cells)

        mean_fields = [
            "green_2sfca_800m_accessible_supply_count",
            "green_2sfca_800m_accessible_supply_area_m2",
            "green_2sfca_network_snap_distance_m",
        ]
        for field in mean_fields:
            values = pd.to_numeric(source[field], errors="coerce")
            aggregate[field] = values.groupby(source["h3_index"]).mean().reindex(cells)
        network_field = "green_2sfca_network_available_flag"
        network_values = pd.to_numeric(source[network_field], errors="coerce")
        aggregate[network_field] = network_values.groupby(source["h3_index"]).max().reindex(cells)

        frame = frame.merge(aggregate.reset_index(), on="h3_index", how="left")
        frame["unit_id"] = frame["h3_index"]
        self._cache["h3_boundary_wgs84"] = mapping(fur_web)
        self._cache["h3"] = frame
        return frame

    def _frame(self, scale: str):
        if scale == "mahalle":
            return self._mahalle()
        if scale == "grid":
            return self._grid()
        if scale == "h3":
            return self._h3()
        raise ValueError("Ölçek 'mahalle', 'h3' veya geriye uyumlu 'grid' olmalıdır.")

    def catalog(self) -> dict[str, Any]:
        manifest = json.loads(self._require("manifest.json").read_text(encoding="utf-8"))
        roster_counts = Counter()
        for kind in ("protect", "upgrade", "connect", "create"):
            roster_counts[kind] = len(self._intervention(kind))
        return {
            "durum": "hazır",
            "mahalle_sayisi": len(self._mahalle()),
            "grid_sayisi": len(self._grid()),
            "nufuslu_grid_sayisi": int((self._grid()["population_2024_dasymetric"] > 0).sum()),
            "h3_grid_sayisi": len(self._h3()),
            "h3_cozunurluk": H3_COZUNURLUK,
            "h3_index_sistemi": "H3",
            "metrikler": METRIKLER,
            "mudahale_turleri": [
                {"kod": key, "etiket": label, "adet": roster_counts[key], "optimizasyon_uygun": key != "connect"}
                for key, label in MUDHALE_TURLERI.items() if key != "plan-check"
            ],
            "manifest": {
                "surum": manifest["manifest_version"],
                "kopyalama_zamani": manifest["copied_at"],
                "dosya_sayisi": len(manifest["files"]),
            },
            "yontem": "Makale 01 kapasite-tahsis + gerçek H3 r9 kapsama + Gaussian ağ 2SFCA + PlanX GeoStats Lab mekânsal Gini",
            "bilimsel_sinir": "Connect/Bağla adayları ağ maliyetini yeniden hesaplamadan ana optimizasyona alınmaz.",
        }

    def units(
        self,
        scale: str,
        metric: str,
        *,
        bbox: list[float] | None = None,
        limit: int = 20000,
    ) -> dict[str, Any]:
        if metric not in METRIKLER.get(scale, {}):
            raise ValueError(f"'{metric}' metriği {scale} ölçeğinde tanımlı değil.")
        frame = self._frame(scale)
        values = _bbox_dogrula(bbox)
        web = frame.to_crs(4326)
        if scale == "grid":
            web = web.loc[web["population_2024_dasymetric"].fillna(0) > 0].copy()
        if values:
            web = web.cx[values[0]:values[2], values[1]:values[3]]
        total = len(web)
        limit = max(1, min(int(limit), 25000))
        web = web.head(limit)
        field = METRIKLER[scale][metric]["alan"]
        if scale == "mahalle":
            extra = ["unit_id", "ilce_key", "mahalle_key", "pop_total", "insufficiency_rate", "vulnerability_index",
                     "gaussian_2sfca_m2_per_person", "capacity_pressure", "aday_protect", "aday_upgrade", "aday_connect",
                     "aday_create", "aday_plan_check"]
        elif scale == "h3":
            extra = ["unit_id", "h3_index", "h3_resolution", "index_system", "fur_overlap_share",
                     "source_250m_cell_count", "population_2024_dasymetric",
                     "green_2sfca_network_available_flag", "green_2sfca_network_snap_distance_m",
                     "green_2sfca_400m_access_m2_per_person", "green_2sfca_800m_access_m2_per_person",
                     "green_2sfca_1200m_access_m2_per_person"]
        else:
            extra = ["unit_id", "mahalle_unit_id", "population_2024_dasymetric",
                     "green_2sfca_network_available_flag", "green_2sfca_network_snap_distance_m",
                     "green_2sfca_400m_access_m2_per_person", "green_2sfca_800m_access_m2_per_person",
                     "green_2sfca_1200m_access_m2_per_person"]
        features = []
        from shapely.geometry import mapping
        for _, row in web.iterrows():
            properties = {name: _temiz_deger(row.get(name)) for name in extra if name in row.index}
            properties.update({
                "olcek": scale,
                "metrik": metric,
                "metrik_etiketi": METRIKLER[scale][metric]["etiket"],
                "deger": _temiz_deger(row.get(field)),
                "birim": METRIKLER[scale][metric]["birim"],
            })
            features.append({"type": "Feature", "geometry": mapping(row.geometry), "properties": properties})
        numeric = np.asarray([feature["properties"]["deger"] for feature in features if feature["properties"]["deger"] is not None], dtype=float)
        return {
            "type": "FeatureCollection",
            "features": features,
            "properties": {
                "analiz": "paretiz_mahalle_grid_karar_zekasi",
                "olcek": scale,
                "metrik": metric,
                "metrik_etiketi": METRIKLER[scale][metric]["etiket"],
                "birim": METRIKLER[scale][metric]["birim"],
                "toplam_kayit": total,
                "donen_kayit": len(features),
                "gecerli_deger_sayisi": len(numeric),
                "null_hucre_sayisi": len(features) - len(numeric) if scale == "h3" else 0,
                "kesildi": len(features) < total,
                "minimum": round(float(numeric.min()), 6) if len(numeric) else None,
                "ortalama": round(float(numeric.mean()), 6) if len(numeric) else None,
                "medyan": round(float(np.median(numeric)), 6) if len(numeric) else None,
                "yuzde5": round(float(np.quantile(numeric, 0.05)), 6) if len(numeric) else None,
                "yuzde95": round(float(np.quantile(numeric, 0.95)), 6) if len(numeric) else None,
                "maksimum": round(float(numeric.max()), 6) if len(numeric) else None,
                "evren": (
                    f"11 İzmir FUR ilçesini kesişim kuralıyla eksiksiz örten gerçek H3 r{H3_COZUNURLUK} hücreleri"
                    if scale == "h3"
                    else "Pozitif dasimetrik nüfuslu FUR 250 m kaynak hücreleri" if scale == "grid"
                    else "İzmir FUR mahalleleri"
                ),
                "index_system": "H3" if scale == "h3" else None,
                "h3_resolution": H3_COZUNURLUK if scale == "h3" else None,
                "coverage_rule": "district_union_overlap; edge cells remain full H3 hexagons" if scale == "h3" else None,
                "fur_boundary": self._cache.get("h3_boundary_wgs84") if scale == "h3" else None,
                "analitik_crs": "EPSG:5253",
                "sunum_crs": "EPSG:4326",
            },
        }

    def inequality(
        self,
        scale: str,
        metric: str,
        *,
        k_neighbors: int = 8,
        permutations: int = 99,
        seed: int = 42,
    ) -> dict[str, Any]:
        if metric not in METRIKLER.get(scale, {}):
            raise ValueError(f"'{metric}' metriği {scale} ölçeğinde tanımlı değil.")
        frame = self._frame(scale)
        field = METRIKLER[scale][metric]["alan"]
        valid = frame[field].notna()
        if scale == "grid":
            valid &= frame["population_2024_dasymetric"].fillna(0) > 0
        subset = frame.loc[valid].copy()
        numeric = subset[field].astype(float).to_numpy()
        nonnegative = np.isfinite(numeric) & (numeric >= 0)
        subset, numeric = subset.loc[nonnegative], numeric[nonnegative]
        centroids = subset.geometry.centroid
        coordinates = np.column_stack([centroids.x.to_numpy(), centroids.y.to_numpy()])
        result, contrast = mekansal_gini_hesapla(
            numeric,
            coordinates,
            k_neighbors=k_neighbors,
            permutations=permutations,
            seed=seed,
        )
        identifiers = subset["unit_id"].astype(str).to_numpy()
        top_indices = np.argsort(contrast)[-10:][::-1]
        result.update({
            "analiz": "mekansal_esitsizlik_gini",
            "olcek": scale,
            "metrik": metric,
            "metrik_etiketi": METRIKLER[scale][metric]["etiket"],
            "birim": METRIKLER[scale][metric]["birim"],
            "kaynak_yontem": "PlanX GeoStats Lab Spatial Inequality (Gini and Spatial Gini)",
            "komsuluk": "Simetrik K-en yakın komşu",
            "grid_evreni": (
                "Gerçek H3 r9 hücreleri; seçili metriği NULL olan hücreler eşitsizlik hesabına alınmaz"
                if scale == "h3"
                else "Yalnız pozitif dasimetrik nüfuslu FUR 250 m hücreleri" if scale == "grid"
                else None
            ),
            "en_yuksek_yerel_karsitlik": [
                {"birim_id": identifiers[index], "yerel_ortalama_mutlak_fark": round(float(contrast[index]), 6)}
                for index in top_indices
            ],
            "yorum": (
                "Eşitsizliğin büyük bölümü komşu olmayan birimler arasındadır; bölgesel gradyan baskındır."
                if result["mekansal_gini_payi"] > 0.5
                else "Eşitsizlikte komşu birimler arasındaki yerel karşıtlık daha belirgindir."
            ),
            "uyari": "Sonuç K değerine duyarlıdır; farklı K değerleriyle sağlamlık kontrolü yapılmalıdır.",
        })
        return result

    def _intervention(self, kind: str):
        if kind not in {"protect", "upgrade", "connect", "create"}:
            raise ValueError("Müdahale türü protect, upgrade, connect veya create olmalıdır.")
        key = f"intervention_{kind}"
        if key in self._cache:
            return self._cache[key]
        import geopandas as gpd
        import pandas as pd

        frame = gpd.read_parquet(self._require(f"a10_candidates_{kind}.parquet"))
        roster = pd.read_csv(self._require("a13_intervention_typology_full_roster.csv"), low_memory=False)
        evidence_columns = ["candidate_id", "final_class", "hazard_soft_share", "evidence_tier",
                            "in_compromise_portfolio", "seeds_selected_in", "solutions_selected_in"]
        frame = frame.merge(roster[evidence_columns], on="candidate_id", how="left")
        self._cache[key] = frame
        return frame

    def interventions(
        self,
        kind: str,
        *,
        bbox: list[float] | None = None,
        limit: int = 3000,
    ) -> dict[str, Any]:
        frame = self._intervention(kind).to_crs(4326)
        values = _bbox_dogrula(bbox)
        if values:
            frame = frame.cx[values[0]:values[2], values[1]:values[3]]
        total = len(frame)
        frame = frame.sort_values("priority_rank").head(max(1, min(int(limit), 10000)))
        from shapely.geometry import mapping
        features = []
        fields = ["candidate_id", "candidate_type", "trigger", "priority_rank", "unit_id", "ilce_key",
                  "insufficiency_rate", "vulnerability_index", "vulnerability_tier", "insufficiency_tier",
                  "plan_verified", "area_m2", "length_m", "served_pop", "vulnerable_served_pop",
                  "final_class", "hazard_soft_share", "evidence_tier", "in_compromise_portfolio",
                  "seeds_selected_in", "solutions_selected_in"]
        for _, row in frame.iterrows():
            props = {name: _temiz_deger(row.get(name)) for name in fields if name in row.index}
            final_class = props.get("final_class") or kind
            props.update({
                "mudahale_turu_tr": MUDHALE_TURLERI[kind],
                "nihai_sinif_tr": MUDHALE_TURLERI.get(str(final_class), str(final_class)),
                "tetikleyici_tr": TETIKLEYICI_TR.get(str(props.get("trigger")), str(props.get("trigger") or "—")),
                "ana_optimizasyona_uygun": kind != "connect",
            })
            features.append({"type": "Feature", "geometry": mapping(row.geometry), "properties": props})
        return {
            "type": "FeatureCollection",
            "features": features,
            "properties": {
                "analiz": "makale01_mudahale_tipolojisi",
                "mudahale_turu": kind,
                "mudahale_turu_tr": MUDHALE_TURLERI[kind],
                "toplam_kayit": total,
                "donen_kayit": len(features),
                "kesildi": len(features) < total,
                "analitik_crs": "EPSG:5253",
                "sunum_crs": "EPSG:4326",
                "bilimsel_sinir": (
                    "Bağla adayları yalnız tanısal/uygulama senaryosudur; ağ maliyetini yeniden hesaplamadan ana optimizasyona alınmaz."
                    if kind == "connect" else "Makale 01 kanıt türevi; planlama kararı değil karar desteğidir."
                ),
            },
        }
