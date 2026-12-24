# GitHub Pages Setup

This repo now has a simple static GitHub Pages site in:

```text
docs/
```

The site entry point is `docs/index.html`, the landing page. The pages, by menu section
(see "Navigation and layer tags" below):

| Section | Page | File | Script |
| --- | --- | --- | --- |
| | Home: three doors with headline figures | `docs/index.html` | `assets/pages.js` |
| Taiwan data | Overview: key messages, cards, searchable key figures | `docs/data.html` | `assets/taiwan-data.js` |
| Taiwan data | Electricity: history & plans | `docs/electricity.html` | `assets/taiwan-data.js` |
| Taiwan data | Energy use by sector | `docs/sectors.html` | `assets/taiwan-data.js` |
| Taiwan data | Grid & fuel supply (Taiwan electrical grid, substations, resilience plan, LNG & fuel supply) | `docs/grid.html` | `assets/grid.js` |
| Taiwan data | Taiwan's energy challenges | `docs/challenges.html` | `assets/pages.js` |
| Taiwan data | Weather & resources (measured capacity factors, resource surveys, county solar approvals) | `docs/weather-data.html` | `assets/weather-re.js` |
| Taiwan data | Sources & SHA-256 reference registry | `docs/sources.html` | `assets/taiwan-data.js` |
| The model | Overview: key messages, cards | `docs/model.html` | `assets/pages.js` |
| The model | Model inputs (grid, plants, renewable potential, costs) | `docs/model-data.html` | `assets/model-data.js` |
| The model | Run inputs (per-run hourly demand, weather availability, technology data) | `docs/run-inputs.html` | `assets/app.js` |
| The model | Grid & regions (OSM → 6 regions, corridors vs transfer margins, 345 kV cutsets, OSM explorers) | `docs/model-grid.html` | `assets/grid.js` |
| The model | Weather & RE potential (ERA5 2013/2018, wind roses, Dunkelflaute, 5-carrier potential, checks against Taiwan data) | `docs/weather-re.html` | `assets/weather-re.js` |
| The model | Validation (PyPSA-Earth default vs Taiwan data & actual mix) | `docs/validation.html` | `assets/app.js` |
| The model | Data gaps (gap table, five comparisons of the base case with real data; charts and table written by `viewer/gap_page.py`, checked by `viewer/check_gap_page.py`) | `docs/data-gaps.html` | `assets/pages.js` |
| Results | Overview: key messages, cards | `docs/results.html` | `assets/pages.js` |
| Results | Today's system (2013) (old `index.html?case=...` and `dashboard.html?case=...` redirect here) | `docs/results-today.html` | `assets/app.js` |
| Results | 2030 / 2034 plans (weather years, official MOEA scenarios, weather stress tests) | `docs/results-plans.html` | `assets/app.js`, `assets/weather-re.js` |
| Results | 2050 pathway (draft) | `docs/sector-draft.html` | `assets/sector-draft.js`, `assets/sector-pathway.js` |
| Results | Energy security (incl. regional LNG blockade) | `docs/energy-security.html` | `assets/security.js`, `assets/grid.js` |
| Results | Sandbox | `docs/sandbox.html` | `assets/sandbox.js` |
| Results | All runs (run inventory & mix across runs) | `docs/runs.html` | `assets/app.js` |
| Results | Request a run | `docs/request.html` | `assets/request.js` |
| | About | `docs/about.html` | `assets/pages.js` |
| *(legacy)* | Index & anchor redirects for old dashboard / statistics links | `docs/dashboard.html`, `docs/taiwan-data.html` | `assets/pages.js` |

The text pages hold both languages in the HTML (`.t-en` / `.t-zh`), and `pages.js` switches them. The language and theme choices are shared across all pages.

## Enable GitHub Pages

1. Push this branch to GitHub.
2. Open the repository on GitHub.
3. Go to `Settings`.
4. In the left sidebar, open `Pages`.
5. Under `Build and deployment`, set `Source` to `Deploy from a branch`.
6. Select the branch that contains this `docs/` folder.
7. Select the folder `/docs`.
8. Click `Save`.

GitHub's official Pages documentation says branch publishing can use either the repository root `/` or `/docs` folder as the publishing source.

The live site is https://bartonchentw.github.io/taiwan-energy-model/ (built from `/docs` on `main` of BartonChenTW/taiwan-energy-model; the old address https://bartonchentw.github.io/pypsa-earth/ redirects here).

## Refresh the data after new runs

The page reads JSON files generated from the solved networks, so nothing is typed in by hand:

```powershell
python viewer/export_dashboard_data.py
```

This reads every `results/<run>/networks/*.nc` (skipping `results/_archive`) and writes:

- `docs/data/index.json`: one summary per case, including automatic sanity warnings
- `docs/data/cases/<run>__<case>.json`: input time series, technology data and results for one case

The console prints each case with its warnings, so it doubles as a quick check of the runs. The warnings cover disconnected subnetworks, load shedding, implausible renewable capacity factors, renewable availability stuck at 1.0 (a weather-data gap), and extendable generators or lines.

Results are exported as aggregated numbers. The model data page also publishes model inputs in full detail (substations, lines, each power plant, renewable potential per weather cell, cost rows); all of them come from public data (OpenStreetMap, Taipower open data, powerplantmatching, ERA5, technology-data). The repository is public, so everything in `docs/data/` is public too.

## Grid pages

`docs/grid.html` and `docs/model-grid.html` (and the regional LNG blockade table on `docs/energy-security.html`) read `docs/data/grid_data.json`, written by `viewer/export_grid_data.py` (run on its own or through `export_dashboard_data.py`). It documents Taiwan's electrical grid (Taipower stats, 2005–2025 line losses & load factors, OpenStreetMap 734 substations and 2,129 lines/cables, PyPSA-Earth `elec.nc`/`elec_s_6_ec.nc` topology, 10-Year Grid Resilience Plan) and LNG/fuel supply networks.

## Model inputs page

`docs/model-data.html` reads `docs/data/model_data.json`, written by `viewer/export_model_data.py` (run on its own or through `export_dashboard_data.py`). It covers:

- **Grid:** the base network of the Test 2 run (`networks/<run>/elec.nc`) and its 6 regions (`elec_s_6_ec.nc`, region shapes from `resources/<run>/bus_regions/`). Regions are named after the two most populous county seats inside them.
- **Plants:** `resources/<run>/powerplants.csv` of today's fleet and the 2030 and 2034 plans. Plants are placed in the base run's regions by location, because each run clusters its own grid.
- **Renewable potential:** `resources/<run>/renewable_profiles/profile_*.nc` (floating wind from the pathway D run) and the land-eligibility settings from the merged config.
- **Costs:** `resources/tw_path2050_D_w2013_6b/costs_{2030,2040,2050}{,_sec}.csv`, plus the fork's derived options (gas with capture, hydrogen and ammonia turbines).
- **PyPSA vs Taiwan costs:** `data/taiwan_cost_benchmarks.csv` (feed-in tariff parameters of 2026 and, for offshore wind, 2023; Taipower's actual cost by source), compared with the PyPSA rows of cost year 2030.
- **Sources:** every section lists its sources from `data/sources.csv` (ids in `SECTION_SOURCES`), and each plant carries its own sources for capacity, location and year (Taipower unit list, OpenStreetMap object, powerplantmatching, news reports, the MOEA plan).

## Taiwan data pages (statistics, sectors, key figures & sources)

`docs/electricity.html`, `docs/sectors.html`, `docs/data.html#facts`, and `docs/sources.html` (split from the former `docs/taiwan-data.html`) present official time series, sectoral energy use, key figures, and data sources for Taiwan's energy system. The exporter builds them into `docs/data/taiwan_catalog.json` and `docs/data/taiwan_timeseries.json` from:

- `data/taiwan_key_facts.csv`: figures with value, unit, year, scope, source, link and evidence. Evidence is `downloaded`, `page_opened`, `search_summary` (still to verify) or `model_output`.
- `data/taiwan_energy_catalog.csv`: data sources with provider, content, format, update frequency, licence, link and model use (`used`, `candidate`, `reference`).
- `data/official/link_check_<date>.csv`: HTTP status of every link at the last check.

To add a figure or a source, add a row to the CSV and rerun the exporter.

## Preview locally

The page loads its data with `fetch`, which browsers block for files opened directly from disk. Serve the folder instead, bound to localhost:

```powershell
python -m http.server 8765 --bind 127.0.0.1 -d docs
```

Then open http://127.0.0.1:8765/. Add `?lang=zh` for Traditional Chinese; `results-today.html?case=<id>` opens a specific case.

## Sandbox page

`docs/sandbox.html` (with `docs/assets/sandbox.js`) lets visitors explore what-if scenarios. In Phase 1 every scenario is pre-computed:

1. Solve the grid: `python sandbox/batch.py`, or one scenario with `python sandbox/run_scenario.py --levers '{...}'`. See `AGENTS.md`.
2. Rerun the exporter. It writes `docs/data/sandbox/index.json` (scenarios, lever ranges, metrics and deltas against the base case) and `docs/data/sandbox/cases/<hash>.json` (the usual case format plus the spec). That is about 0.3 MB per scenario, about 10 MB for the grid.

**How the page works:**
- It maps the levers to the nearest computed scenario (each lever normalised by its range) and says when it is not an exact match.
- It puts the levers in the query string, e.g. `sandbox.html?add_offwind_GW=10&co2_cap_frac=0.5&nuclear_restart=maanshan`, so a link reproduces the view.

**Metrics shown:**
- System cost = model operating cost + annualised investment in the added capacity (technology-data 2030). Added capacity is fixed, so its cost is not in the model's objective; restarts of closed nuclear plants are not costed.
- CO2, renewable share, curtailment, unserved demand, capacity added, and peak line loading.

## Energy security page

`docs/energy-security.html` (with `docs/assets/security.js`) shows the blockade cases from the sandbox's blockade mode.

1. Solve them with `python sandbox/batch.py --security`: 28 cases, about 2 minutes. After a model change, add `--force`.
2. Rerun the exporter. `export_security` writes:
   - `docs/data/security/index.json`: cases, metrics, and each case's no-blockade reference in the same window;
   - `docs/data/security/cases/<hash>.json`: daily supply by source, stock levels and unmet demand.

The controls select fuel imports, length, start and one option. The page shows the nearest computed case, and the match box turns red when that case is not an exact match. The query string (`?type=full&days=30&season=summer&option=nuclear`) reproduces the view.

## Request form

`request.html` sends a request in the background to a form service, which emails it to the author. Visitors need no account and stay on the site.

**To switch it on:** create a free form and fill in `FORM` at the top of `docs/assets/request.js`:
- **Formspree:** `{provider: "formspree", endpoint: "https://formspree.io/f/<id>"}`.
- **Web3Forms:** `{provider: "web3forms", accessKey: "<key>"}`.

Both identifiers are designed to be public. Until `FORM` is set, the page says online requests are not open yet.

**How a request flows:**
- The sandbox links to the request page with the current levers, so a request carries the exact spec (`scenario`, JSON) and a sandbox link.
- To answer one, solve it with `sandbox/run_scenario.py --levers '...'`, export, push, and reply with the sandbox link.

## Navigation and layer tags

The menu is not edited by hand. `viewer/site_nav.py` holds one definition (`NAV`) and writes it
into every page between `<!-- site-nav -->` markers; `stamp_assets.py` (and so the exporter) runs
it. To add or move a page, change `NAV` and run `python viewer/site_nav.py`.

The site has three sections: Taiwan data, The model, Results. Page sections carry a tag through a
`data-layer` attribute (`data`, `model`, `check`, `result`, `draft`); the labels and colours are
in `assets/site.css`. Give every new section one. The plan behind this is in
`notes/WEBSITE_RESTRUCTURE_PLAN.md`.

The figures on Home and the three landing pages (`data.html`, `model.html`, `results.html`) are
not typed either. Each sits in a `<span data-fig="key">`, and `viewer/site_figures.py` writes its
value from `docs/data/`; `stamp_assets.py` runs it, so an export refreshes them. To add a figure,
add a key to `FIGURES` there. If you change the wording of a sentence that states a result
("net zero without new nuclear"), update its check in `CLAIMS`. `python viewer/site_figures.py
--list` prints every figure with its source.

## Cache busting

GitHub Pages lets browsers cache files for 10 minutes or longer, so visitors could keep an old script after a change. `viewer/stamp_assets.py` gives each CSS/JS link in `docs/*.html` a content hash (`assets/sandbox.js?v=d1d94db0`), so a changed file gets a new URL.

The exporter runs it at the end. After editing only a page's JS or CSS, run it by hand:

```powershell
python viewer/stamp_assets.py
```

## Publish

```powershell
git add docs data
git commit -m "Refresh Taiwan dashboard data"
git push origin main
```

GitHub Pages rebuilds within a minute or two of the push.

## Notes

- Plotly is loaded from a CDN, so the browser needs internet access.
- The network map uses Plotly `scattergeo`, which needs no map tiles or WebGL.
- Chart colours follow a palette validated for colour-vision deficiency in light and dark mode. Every chart has a table view.
- For deeper analysis, use `viewer/simulation_viewer.ipynb` and `viewer/raw_input_viewer.ipynb`.
