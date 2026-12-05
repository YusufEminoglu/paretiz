# HTTP API

The platform exposes an HTTP API (FastAPI, platform version 3.0.0) over published `paretiz_core` runs and
the platform's data layers. It is read-only with respect to results: **no endpoint runs an
optimisation**. Endpoints that write touch only local stores: plan notes, the decision log and
sessions, implementation monitoring and temporary imported layers.

The routes below come from the server's own `/openapi.json`; the interactive documentation is at
`/docs`. The full list of the 200 tool operations under `/api/v1/ext/*` is in Appendix A of the
[Turkish API guide](kilavuz.md).

Identifiers in the examples are placeholders: `RUN` is the full id of a published run and `S0007`,
`S0120` are solutions of that run. Take real ids from `GET /api/v1/final-runs`.

```bash
RUN="<RUN_ID>"
```

## Health, fingerprint and documents

```bash
curl -s http://127.0.0.1:8765/api/health
```

```json
{"status": "ok", "service": "paretiz", "version": "3.0.0",
 "source_fingerprint": "<16 hex>",
 "execution": "pilot_runner_available_final_results_from_paretiz_core_only",
 "final_runs": {"state": "published", "generated_at": "<ISO 8601>", "run_count": "<n>", "published_dir": "published"},
 "auth_mode": "loopback_only"}
```

`source_fingerprint` is a short hash of the source files the process serves. The web client polls it
and offers a reload when it changes; the browser test runner refuses to test a server whose
fingerprint differs from the working tree. `auth_mode` is `loopback_only` or `http_basic`. The same
content is available, with authentication, at `GET /api/v1/health`.

## Common rules

- Responses are UTF-8. JSON larger than 1 KB is gzip-compressed when the client sends
  `Accept-Encoding: gzip`. Large, stable layers carry an `ETag`; `If-None-Match` returns `304`.
  Responses without an ETag are sent with `Cache-Control: no-store`.
- `run_id` is always the full id of a published run; `solution_id` is a Pareto solution of that run
  (`S0000` is the status quo). Mode names are `gundelik` / `afet` on the run side and `daily` /
  `emergency` on the network side; each table states which one a route expects.
- Coordinates in requests and responses are WGS 84 longitude, latitude. Distances, areas and buffers
  are computed in the analysis CRS; GeoPackage exports contain both.
- A value that cannot be computed is `null`; it is never replaced by zero or an average. Treat
  `null` explicitly before averaging, summing or sorting.

## Decision and portfolio

| Method | Path | Main parameters | Returns |
|---|---|---|---|
| GET | `/api/v1/final-runs` | none | published runs, gate status, `research_result_ready` |
| GET | `/api/v1/final-runs/{run_id}` | `run_id` | run detail, objectives, solution list, provenance |
| GET | `/api/v1/final-runs/{run_id}/portfolios/{solution_id}` | `run_id`, `solution_id` | interventions, areas, allocation, constraint check |
| GET | `/api/v1/ext/cockpit/summary` | `mode`, `run_id`, `solution_id` | decision cockpit tiles |
| GET | `/api/v1/ext/decide/front-summary` | `run_id`, `points` | front summary, objective quartiles |
| POST | `/api/v1/ext/decide/navigate` | body: `run_id`, `aspirations` {U, C, R, Q}, `k` | nearest existing solution to the aspiration level, alternatives |
| GET | `/api/v1/ext/decide/tradeoffs` | `run_id`, `solution_id`, `k` | trade-off rates to neighbouring solutions |
| GET | `/api/v1/ext/budget/curve` | `run_id`, `steps`, `overlay_sensitivity` | budget–benefit curve |
| GET | `/api/v1/ext/budget/query` | `run_id`, `budget` or `share` | front solutions within a budget |
| GET | `/api/v1/ext/robust/matrix` | `mode`, `threshold` | candidate × sensitivity-scenario selection matrix |
| GET | `/api/v1/ext/robust/dual-role` | none | everyday/disaster dual-role classes |
| GET | `/api/v1/ext/equity/summary` | `run_id`, `solution_id` | equity indicators, newly served population |
| GET | `/api/v1/ext/flows/summary` | `run_id`, `solution_id` | allocation flow summary |
| GET | `/api/v1/ext/crowding/evaluate` | `run_id`, `solution_id` | capacity pressure per park, before/after |
| GET | `/api/v1/ext/standards/summary` | `run_id`, `solution_id`, `rules`, `mode` | compliance with green-space standards |
| GET | `/api/v1/ext/feasible/portfolio` | `run_id`, `solution_id` | implementability classes and risk counts |
| POST | `/api/v1/ext/phasing/plan` | body: `run_id`, `solution_id`, `n_phases`, `rule`, `budget_shares` | phase plan, access gain per phase |
| GET | `/api/v1/ext/districts/table` | `run_id`, `solution_id`, `mode` | district indicators, before/after/difference |
| GET | `/api/v1/ext/evidence/matrix` | `kind`, `include_superseded` | run × gate evidence matrix |
| GET | `/api/v1/ext/dossier/preview` | `run_id`, `solutions`, `sections`, `lang` | readiness of dossier sections |
| GET | `/api/v1/ext/sheets/resolve` | `run_id`, `solution_id`, `candidates` | candidates for intervention sheets |
| GET | `/api/v1/ext/front3d/front` | `run_id` | 3D front points |

```bash
curl -s "http://127.0.0.1:8765/api/v1/final-runs/$RUN/portfolios/S0007" -o s0007.json
curl -s --compressed "http://127.0.0.1:8765/api/v1/ext/districts/table?run_id=$RUN&solution_id=S0120"
```

In the district table, each indicator cell carries `before`, `after`, `delta` and two percentile
fields. Indicators of kind `ba` give before/after values, `pf` indicators are filled only when a
portfolio is selected, and `static` indicators do not depend on the portfolio.

## Scenario and impact

| Method | Path | Main parameters | Returns |
|---|---|---|---|
| GET | `/api/v1/ext/scenario/status` | `warm` | network and baseline loading state, presets |
| GET | `/api/v1/ext/scenario/runs` | none | runs and solutions usable as portfolios |
| POST | `/api/v1/ext/scenario/evaluate` | body: `mode`, `thresholds`, `portfolio`, `new_parks`, `closed_parks`, `network` | composite scenario: before/after population per threshold, sequential contributions, neighbourhood effects, map layers |
| POST | `/api/v1/ext/whatif/evaluate` | body: `mode`, `geometry` or `point` + `area_m2` or `close_park_id`, `thresholds` | quick impact of a new or closed park |
| GET | `/api/v1/ext/whatif/park-at` | `lon`, `lat`, `mode` | existing park at a point and whether it can be closed |
| POST | `/api/v1/ext/disrupt/evaluate` | body: `mode`, `closures`, `presets`, `effect`, `factor`, `buffer_m`, `thresholds`, `portfolio` | population losing access, affected edges |
| GET | `/api/v1/ext/sites/pool` | `types`, `ilce`, `audit`, `own`, `area_min`, `area_max`, `need_min`, `q`, `sort`, `limit` | candidate pool filter |
| GET | `/api/v1/ext/sites/candidates/{candidate_id}` | `run_id`, `mode` | candidate card |
| POST | `/api/v1/ext/shade/analyze` | body: `target` {`type`, `id`} or geometry, `date`, `hours` | hourly shade shares |
| POST | `/api/v1/ext/coolwalk/route` | body: `origin` [lon, lat], `destination` {`type`, `id`}, `date`, `time`, `lambda` | shortest and cool walking routes |
| GET | `/api/v1/ext/site3d/scene` | `target`, `id`, `radius`, `date` | 3D scene (buildings, park, candidate) |

In the composite scenario the blocks are added in the order a → b → c → d and
`decomposition.steps` gives each block's sequential contribution; the steps sum to
`decomposition.total`, which equals `pop_delta` on the threshold cards. The contribution depends on
the order, stated as `order_dependent: true`. At most 5 new and 5 closed parks.

```bash
curl -s -X POST "http://127.0.0.1:8765/api/v1/ext/scenario/evaluate" \
  -H "Content-Type: application/json" \
  -d '{"mode":"daily","thresholds":[300,600,900],
       "portfolio":{"run_id":"<RUN_ID>","solution_id":"S0007"},
       "network":{"presets":["<PRESET>"],"effect":"remove"}}' -o scenario.json
```

Windows PowerShell 5.1 sends request bodies in the ANSI code page; convert bodies with non-ASCII
characters to UTF-8 bytes (`[Text.Encoding]::UTF8.GetBytes($body)`).

## Spatial analysis

| Method | Path | Main parameters | Returns |
|---|---|---|---|
| GET | `/api/v1/ext/spatial/catalog` | none | indicators and scales of the toolbox |
| GET | `/api/v1/ext/spatial/hotspot` | `scale` (mahalle/h3), `metric`, `weights` (queen/knn), `k`, `permutations`, `seed` | Getis-Ord Gi*, local Moran's I, global I |
| GET | `/api/v1/ext/spatial/gaps` | `scale` | park gaps by network and straight-line distance |
| POST | `/api/v1/ext/spatial/zonal` | body: `geometry`, `radius_m` | zonal summary |
| GET | `/api/v1/ext/radial/meta` | none | radial analytics indicators |
| GET | `/api/v1/ext/radial/districts` | `metric` | district rose data |
| GET | `/api/v1/ext/atlas/index` | `ilce` | neighbourhoods of a district and their `unit_id` |
| GET | `/api/v1/ext/atlas/card` | `unit_id`, `run_id`, `solution_id`, `geometry` | neighbourhood card data |
| GET | `/api/v1/mahalle/{unit_id}` | `unit_id` | neighbourhood profile |
| GET | `/api/v1/intelligence/units` | `scale`, `metric`, `bbox`, `limit` | neighbourhood or H3 indicator table |

A neighbourhood id has the form `DISTRICT|NEIGHBOURHOOD`; in a URL the bar is written `%7C`:

```bash
curl -s "http://127.0.0.1:8765/api/v1/ext/atlas/card?unit_id=DISTRICT%7CNEIGHBOURHOOD&run_id=$RUN&solution_id=S0007"
curl -s "http://127.0.0.1:8765/api/v1/ext/spatial/hotspot?scale=mahalle&metric=ag_2sfca&weights=queen&permutations=199&seed=42"
```

## GIS tools

| Method | Path | Main parameters | Returns |
|---|---|---|---|
| GET | `/api/v1/map/layers` | none | map layer catalogue |
| GET | `/api/v1/ext/catalog/items` | `q`, `kind`, `group`, `sort`, `desc`, `limit`, `offset` | data catalogue |
| GET | `/api/v1/ext/catalog/item/{item_id}/schema` | `item_id` | field names, types, source and attribution |
| GET | `/api/v1/ext/mapux/datasets` | none | datasets for the attribute table and query builder |
| GET | `/api/v1/ext/mapux/transform` | `x`, `y`, `src` (4326 or 5253) | coordinate transformation |
| GET | `/api/v1/ext/importer/layers` | none | imported temporary layers |
| POST | `/api/v1/ext/importer/upload` | multipart `file` (.geojson, .json, .csv, zipped Shapefile, .gpkg) | new layer id, feature count, schema |
| GET | `/api/v1/ext/notes/notes` | `category`, `status`, `bbox`, `mahalle`, `candidate`, `run_id`, `solution_id`, `q` | plan notes |
| POST | `/api/v1/ext/notes/notes` | body: `text`, `geometry`, optional category, author, context | new note (`201`) |
| GET | `/api/v1/ext/webgis/status` | none | state of the web GIS shell |

## OGC API – Features

Part of the layers is also served as OGC API – Features Part 1 (Core + GeoJSON) at
`/api/v1/ext/ogc/` with collections at `/api/v1/ext/ogc/collections`. Responses are CRS84; missing values
are `null`. Items are paged (`limit` default 1 000, at most 10 000, clamped; `offset`; `bbox` in CRS84)
in `f=json`, `f=geojson` or `f=csv`. A whole collection downloads from
`/api/v1/ext/ogc/export/{cid}.gpkg|.geojson|.csv`; the GeoPackage holds the layer twice, as
`{cid}_epsg5253` and `{cid}_epsg4326`.

| Collection | Content |
|---|---|
| `mahalle` | neighbourhood decision indicators |
| `h3` | H3 r9 grid (2SFCA) |
| `candidates-protect`, `candidates-upgrade`, `candidates-connect`, `candidates-create` | candidate interventions |
| `parks`, `diri-parks` | public open-space inventory, municipal parks layer |
| `final-frequency-<RUN_ID>` | selection frequency of candidates in a published run |
| `robust_gundelik`, `robust_afet` | robustness atlas, selection shares |
| `equity_gundelik_status_quo`, `equity_afet_status_quo` | equity indicators, status quo |
| `standards_mahalle` | green-space standards per neighbourhood |
| `notes` | plan notes (read-only) |

```bash
ogrinfo "OAPIF:http://127.0.0.1:8765/api/v1/ext/ogc"
ogr2ogr -f GPKG standards.gpkg "OAPIF:http://127.0.0.1:8765/api/v1/ext/ogc" standards_mahalle -t_srs EPSG:5253
```

In QGIS (3.28 or later): Layer → Add Layer → Add WFS / OGC API – Features Layer, new connection with URL
`http://127.0.0.1:8765/api/v1/ext/ogc`; with authentication add a Basic configuration. In ArcGIS Pro:
Insert → Connections → Server → New OGC API Server.

## Provenance and status

Every computed response carries a `provenance` block with `method`, `engine`, `inputs`, `references`,
`assumptions`, `pending_data`, `status`, `status_label`, `thesis_result` (always `false` for the
platform's own calculations), `computed_at`, `run_id` and `code_revision`.

| `status` | When |
|---|---|
| `final_run` | a value read from a published `paretiz_core` run; it counts as a research result only if that run's contract has `research_result_ready: true` |
| `exploratory` | interactive calculations of the tools (scenarios, impact, spatial analysis, OGC copies) |
| `pilot_not_final` | the platform's bounded single-neighbourhood pilot |
| `prototype_not_final` | catalogue of earlier prototype outputs |

## Error codes

Error bodies follow FastAPI (`{"detail": "..."}`); the access layer uses `{"code": "...", "message": "..."}`.
Detail texts are in Turkish.

| Code | Meaning | Typical case |
|---|---|---|
| 304 | not modified | `If-None-Match` still valid |
| 400 | invalid OGC parameter | `bbox` not four numbers, `bbox-crs` not CRS84, negative `offset` |
| 401 | authentication required or wrong | Basic mode without header or with a wrong password (`AUTH_REQUIRED`) |
| 403 | local access only | request from another machine in loopback mode (`LOCAL_ONLY`) |
| 404 | not found | unpublished `run_id`, unknown `solution_id`, job or collection |
| 409 | resource not ready or conflict | file of an unfinished job requested; session limit reached; allocation file not verifiable |
| 413 | size limit | upload over 25 MB, import store over 30 layers / 500 MB, too large shade or 3D area, offline dashboard over 15 MB |
| 415 | unsupported file type | unsupported import extension |
| 422 | invalid parameter or body | text where a number is expected, solution count outside 1–3, start point far from the network |
| 429 | too many concurrent jobs | more than two bundle or sheet jobs; `Retry-After` header |
| 502 | invalid run contract | a published contract does not match the schema |
| 503 | temporarily unavailable | data file unreadable, network not loaded, published store unreadable, `PARETIZ_AUTH_FILE` missing (`AUTH_MISCONFIGURED`) |

Repeating a `503` request after a few seconds is usually enough; the tools' `.../status?warm=true`
endpoints start loading in advance.

## File outputs

| Format | Route | Note |
|---|---|---|
| PDF | `GET /api/v1/final-runs/{run_id}/portfolios/{solution_id}/scorecard.pdf?lang=` | portfolio scorecard (A4) |
| PDF / DOCX / HTML | `GET /api/v1/ext/dossier/dossier.pdf|.docx|.html?run_id=&solutions=&sections=&lang=` | decision dossier, up to 3 solutions |
| PPTX | `GET /api/v1/ext/deck/deck.pptx?run_id=&solutions=&lang=` | slide deck; `X-Deck-Slides` gives the slide count |
| XLSX | `GET /api/v1/ext/cockpit/summary.xlsx?mode=&run_id=&solution_id=&lang=` | decision cockpit workbook |
| XLSX / CSV | `GET /api/v1/ext/districts/table.xlsx`, `table.csv`; `/api/v1/ext/feasible/risk.xlsx`, `risk.csv` | district comparison, implementability risks |
| CSV | `equity/mahalle.csv`, `crowding/facilities.csv`, `flows/lines.csv`, `robust/matrix.csv`, `standards/evaluate.csv`, `budget/curve.csv`, `evidence/matrix.csv`, `catalog/catalog.csv`, `decide/log.csv`, `decide/sessions.csv`, `notes/export.csv` | tool tables |
| GeoJSON | `notes/export.geojson`, `importer/layer/{layer_id}.geojson`, `ogc/export/{cid}.geojson` | vector layers |
| GPKG | `GET /api/v1/ext/ogc/export/{cid}.gpkg` | the same layer in two CRSs |
| PDF | `POST /api/v1/ext/scenario/report.pdf`, `whatif/report.pdf`, `disrupt/report.pdf` | scenario reports; body as for `evaluate` |
| PDF | `GET /api/v1/ext/atlas/card.pdf?unit_id=&lang=`; atlas jobs under `/api/v1/ext/atlas/jobs` | neighbourhood card, district atlas |
| PDF | jobs under `/api/v1/ext/sheets/jobs` | intervention sheets |
| ZIP | jobs under `/api/v1/ext/bundle/jobs` | delivery package with `MANIFEST.json` |
| HTML | `GET /api/v1/ext/offline/dashboard.html?run_id=&solutions=&lang=` | offline dashboard, 1–3 portfolios |

Long outputs run as jobs: `POST .../jobs` returns a `job_id` with `status: running`; the status route
reports `queued`, `running`, `done`, `error` or `cancelled`; requesting the file before `done`
returns `409`.

```bash
JOB=$(curl -s -X POST http://127.0.0.1:8765/api/v1/ext/bundle/jobs -H "Content-Type: application/json" \
      -d '{"run_id":"<RUN_ID>","solution_id":"S0007","lang":"en"}' | python -c "import sys,json;print(json.load(sys.stdin)['job_id'])")
curl -s http://127.0.0.1:8765/api/v1/ext/bundle/jobs/$JOB
curl -s http://127.0.0.1:8765/api/v1/ext/bundle/jobs/$JOB/download -o bundle_S0007.zip
```

## Limits

| Subject | Limit |
|---|---|
| Delivery bundle jobs | at most 2 at a time; the last 3 finished bundles are kept; 300 MB per bundle |
| Sheet jobs | at most 2 at a time; up to 60 hand-entered candidates, 400 interventions per portfolio |
| Dossier, deck, offline dashboard | at most 3 solutions; offline dashboard 15 MB |
| Import | 25 MB per file, 125 MB and 500 entries unzipped, 50 000 features per layer; 30 layers and 500 MB in the store |
| Decision sessions | 64 KB per session, at most 100 |
| Notes | text 2 000, author 80 characters; 20 categories; 2 000 vertices |
| Composite scenario | 5 new and 5 closed parks; 1 800 s access cut-off |
| Network disruption | 30 drawn closures, closure perimeter up to 200 km |
| Shade and sun | drawn area 1 km², target 2 km², shadow box 2.5 km², 40 000 cells, 2 000 vertices |
| Cool walk | start at most 300 m from the network, end points at most 4 km apart |
| OGC items | `limit` at most 10 000 (clamped) |
| Data catalogue | `limit` 1–5 000 |
| Budget curve | at most 400 steps |
| Allocation flows | `top` at most 20 000 lines |

The server is designed for a single-user local session; job limits are deliberately low.
