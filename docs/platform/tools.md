# Tools

All tools are exploratory unless they read a published run. Each panel's "Exploratory" badge shows the
calculation's assumptions on hover. Tools are reached from the "Exploratory tools" button on the map
or from the command palette (Ctrl+K, Cmd+K on a Mac), which also finds neighbourhoods, candidate ids
and tool names. Panels can be dragged and collapsed; Esc closes the active one; on a phone one panel
is shown at a time.

## Decision and portfolio

**Decision Cockpit.** For the chosen mode (everyday or disaster use), one screen with the status quo,
the ranges of the Pareto front, a robustness summary, the dual role of candidates across the two
modes and a summary of the active portfolio. Each tile is built independently; a tile without data
says why. Exports a multi-sheet workbook.

**Decision Room.** Navigates the non-dominated solutions of a published front without creating new
ones: reference-point search with the augmented achievement scalarising function, objective bounds,
trade-off rates to the nearest neighbours in real units, up to five stakeholder profiles and their
common acceptable set, weight robustness by Dirichlet sampling, similar portfolios by Jaccard
similarity, the published MCLP / p-median / p-center rows against the front, and a hash-chained,
append-only decision log. The selected portfolio is passed to the other tools.

**3D Pareto Front.** Three of the four objectives on the axes, the fourth (or a count, or the
solutions containing a candidate) as colour, served population as point size. No point is labelled
or ranked.

**Budget–Benefit Curve.** As the relative budget grows, the best value of \(U\), \(C\), \(R\) or served
population reachable within it on the published front, as a step curve with marginal returns and a
descriptive diminishing-returns zone. Not a budget recommendation.

**Robustness Atlas.** For each candidate, its share of selection across the sensitivity scenarios'
fronts in each mode, classified as stable, conditional or rare at a chosen threshold; a matrix view
and a cross-mode (everyday versus disaster) evaluation.

**Equity Impact.** Compares a solution with a published allocation to the status quo of the same run:
change in served share and access time per neighbourhood and district, Lorenz curve, Gini, Theil T,
Atkinson and the 90/10 ratio, benefit by vulnerability quintile.

**Allocation Flows.** The model's capacity-constrained assignment from neighbourhoods to parks as
straight desire lines, before and after a portfolio, with unserved population split into capacity
and access-threshold shares. Lines are model assignments, not observed use.

**Park Capacity Pressure.** Assigned population against model capacity for each park, before and after
a portfolio. Assigned people are a model result, not visitor counts.

**Green-Space Standards.** Park area per person against planning standards, 5- and 10-minute network
coverage and 300 m Euclidean proximity, per neighbourhood and district; components without data
(tree canopy in the 3-30-300 rule) are reported as missing.

**Implementability.** For the candidates of a portfolio: audit class, ownership evidence,
implementation instrument, scenario flags and cost-proxy components, compared with all solutions of
the same front. Each candidate gets one evidence class; it is a summary, not a verdict.

**Phasing.** Splits a portfolio into 2–6 budget periods under one of four ordering rules (robustness,
access gain per relative cost, district balance, manual order), with a Gantt chart, a map animation and
cumulative access curves.

**Multi-map.** 2–8 synchronised map panels for basemaps, indicators, selection frequencies and
portfolios, with templates, a difference view between two portfolios and composite PNG export.

**Story Map.** A 3D camera tour of a portfolio's interventions, ordered by district or by phase, with
cards per stop; can be recorded as WebM video.

**Decision Dossier, Intervention Sheets, Slide Deck, Delivery Package, Offline Dashboard.** Document
outputs built from the other tools' engines: a multi-section dossier for 1–3 portfolios (PDF, DOCX,
HTML), an A4 sheet per intervention, an editable 16:9 PowerPoint deck, a ZIP bundle with a SHA-256
manifest, and a single HTML dashboard that opens without a server or internet access. None of them
ranks portfolios; a part that cannot be built states the reason in place.

**Implementation Monitoring.** Tracks an accepted portfolio: status, planned and actual dates,
responsible unit, realised cost and links per intervention, phases and a timeline. Every change is
written to an append-only, hash-chained local event log. Realised cost (money) and the model's
relative cost \(q_j\) are never added, divided or compared.

## Scenario and impact

**Composite Scenario.** Combines a published portfolio's new parks, drawn new parks (up to 5), closed
parks (up to 5) and closed streets or hazard layers on the same pedestrian network, in everyday or
disaster mode. Reports reached, newly reached and lost population at 5/10/15-minute thresholds, a
sequential contribution table (order-dependent, stated in the response) and affected
neighbourhoods. With no blocks the result equals the published baseline; this check is shown in
every response.

**Rapid Impact: New Park.** Draw a park, give a point and an area, or close an existing park; a
multi-source Dijkstra on the pedestrian network gives the change in access at the thresholds.
Capacity, allocation and \(U/C/R/Q\) are not recomputed.

**Network Disruption.** Closed street lines, debris polygons or prepared hazard layers remove or slow
network edges; reports the population that loses access (cut-off 1 800 s) and how a portfolio's new
parks soften the loss.

**Candidate Site Explorer.** Filters create, upgrade, protect and connect candidates by type,
district, audit class, ownership, area and need; candidate cards; a sketch of up to 12 hand-picked
candidates evaluated with the published OD matrix, compared side by side with a published portfolio.

**Shade and Sun.** Hourly building shadows over a park, candidate site or drawn polygon from
solar position (NOAA/Meeus equations) and flat-roofed building prisms; sun-hours grid and cool-hour
summary.

**Cool Walk.** Shortest and shade-aware walking routes from a start point to a park, with cost
time × (1 + λ · sunlit share).

**3D Site View.** Buildings with heights, roads and parks around a candidate or park in 3D, with
shadows for a chosen date and time.

## Spatial analysis

**District Comparison.** The districts side by side, before and after a portfolio, with values read
from the other tools; listed alphabetically and never rated. Radar view in percentiles, choropleth
map, CSV/XLSX export.

**Spatial Analysis Toolbox.** Zonal summary for a drawn polygon, a point and radius or a
neighbourhood (dasymetric population, park area, buildings, candidates, access); hot spots with
Getis-Ord Gi* and local Moran's I (queen or k-nearest neighbours, conditional permutations with a fixed
seed); park gaps by network and straight-line distance; nested 5/10/15-minute service bands.

**Radial Analytics.** Sunburst hierarchy of districts and neighbourhoods, neighbourhood radar profiles
in percentiles, district rose charts and a Pareto radar of up to three solutions.

**Neighbourhood Card and Atlas.** A one-page card per neighbourhood and multi-page district atlases
(PDF), with indicator percentiles, nearby parks and candidates' selection frequencies.

**Evidence Explorer.** For every published run: the gate matrix as written in its contract, the
contract's own verdict and the platform's effective verdict, the provenance chain from inputs to
assembled runs and the tools that read them, and an integrity check of the published files against
their manifest hashes. Nothing is recomputed.

## GIS tools

**Map tools.** Attribute table with search and paging, query builder (field, operator, value with
AND/OR and spatial selection), thematic maps (quantiles, equal intervals, Jenks), swipe comparison,
bookmarks, go-to-coordinate in WGS 84 or the analysis CRS, print layout to PNG, permanent links and QR
codes, presentation mode.

**OGC API – Features.** Read-only collections (neighbourhood indicators, H3 grid, candidates by type,
parks, selection frequencies of published runs, robustness, equity, standards, notes) for QGIS, ArcGIS
Pro and GDAL, with GeoPackage (analysis and web CRS), GeoJSON and CSV export.

**Measure and Draw.** Geodesic distance, area, circles and buffers in the browser; GeoJSON export.

**Import Data.** GeoJSON, CSV, zipped Shapefile or GeoPackage as temporary session layers, reprojected
for analysis and display and deleted after 24 hours; attribute preview, zonal summaries and nearest
park distances.

**Plan Notes and Participation.** Point, line and polygon notes with categories, status, replies and
votes, optionally linked to a portfolio, neighbourhood or candidate; hash-chained local event log,
density maps and GeoJSON/CSV export. Notes are participants' views, not analysis results.

**Data Catalogue.** Every dataset the platform uses in one searchable list: title, type, geometry,
record count, CRS, source and attribution, size, modification time and the SHA-256 against its
manifest; schema with null shares; which modules read it; preview and export.

**Map Sheet.** Vector PDF map sheets at true scale in the analysis grid (A4–A2, 1:1 000 to 1:50 000 or
fit), with grid frame, legend, scale bars, north arrow and title block; large extents become an index
sheet plus up to 30 sheets.

**Help and Method Cards.** Search across all tools, usage steps and assumptions, and method cards with
formulas rendered by the bundled KaTeX.
