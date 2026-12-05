# The platform

PARETİZ's planning-support platform is a FastAPI service (`platform/api`, `platform/engine`) with a
MapLibre web client (`platform/static`). It reads published `paretiz_core` runs and the study's map
layers and lets planners explore, compare and document Pareto portfolios. Version 3.0.0 ships
with this release.

## What it does and does not do

- It **reads** published runs through an explicit, hash-checked publish step; it never computes a
  final optimisation result.
- It **never picks a single winner**. Tools describe, compare and filter non-dominated solutions; the
  choice stays with the user.
- Interactive calculations (scenarios, quick impact, spatial statistics) are labelled
  **exploratory**; they do not recompute the capacity-constrained allocation or the objectives
  \(U, C, R, Q\) unless a tool says so.
- Every computed response carries a **provenance** block (method, engine module, inputs, assumptions,
  status). Missing values are returned as `null` and shown as "no data", never as zeros.
- Metric operations (distance, area, buffers) run in the analysis CRS; the map uses WGS 84 for display
  only.
- The interface is in Turkish and English.

## Tool groups

The "Exploratory tools" menu orders the tools along the decision flow:

| Group | Tools |
|---|---|
| Decision and portfolio | Decision Cockpit, Decision Room, 3D Pareto Front, Budget–Benefit Curve, Robustness Atlas, Equity Impact, Allocation Flows, Park Capacity Pressure, Green-Space Standards, Implementability, Phasing, Multi-map, Story Map, Decision Dossier, Intervention Sheets, Slide Deck, Delivery Package, Offline Dashboard, Implementation Monitoring |
| Scenario and impact | Composite Scenario, Rapid Impact: New Park, Network Disruption, Candidate Site Explorer, Shade and Sun, Cool Walk, 3D Site View |
| Spatial analysis | District Comparison, Spatial Analysis Toolbox, Radial Analytics, Neighbourhood Card and Atlas, Evidence Explorer |
| GIS tools | Measure and Draw, Import Data, Plan Notes and Participation, Data Catalogue, Map Sheet, Help and Method Cards; map tools (attribute table, query builder, thematic map, swipe, bookmarks, print layout) and the OGC API – Features service |

Each tool is described on the [Tools](tools.md) page; the Turkish user guide is on
[Araçlar](araclar.md). The method cards inside the application (`/yontem.html`) show the model's
formulas with the function that computes each one.

## Architecture

Each tool has two parts, `static/ext/<name>.js` and `api/extensions/<name>.py` (with its engine in
`engine/ext_<name>.py`). The Python module defines `register(app, ctx)` and is loaded by `create_app`
before the `/api/*` 404 handler; a module that fails to load does not stop the others. The front-end
module registers itself with `PARETIZ.ext.register({...})`; shared panels, charts (bundled ECharts),
drawing, downloads and string tables are in `static/ext/ext-core.js`.

All third-party JavaScript and fonts are bundled under `static/vendor/` (see
[Licence and notices](../about/license.md)), so the client works without internet access except for
optional basemap tiles and OpenStreetMap layers.
