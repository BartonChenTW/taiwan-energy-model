# Changelog

All notable milestones of the **Taiwan Energy System Model (`taiwan-energy-model`)** are documented here.
Release tags for this repository use the `tem-vX.Y.Z` prefix (to remain distinct from inherited upstream PyPSA-Earth `v0.x.y` tags), while `model.lock` pins the companion `BartonChenTW/pypsa-earth` fork commit.

## [Unreleased]

### Added
- **Website page Data gaps (`docs/data-gaps.html`, section The model):** the gap table with 18 parts of the
  model, the three most important gaps, and five comparisons of the base case with Taipower's open data.
  `viewer/gap_page.py` writes the table and the charts from `data/model_gap_table.csv` and
  `data/model_vs_reality/`; `viewer/check_gap_page.py` compares every number on the page with these files.
- **Sources:** 10 new rows in `data/sources.csv` (now 91) and two Taipower files, generation and purchases by
  source and sales by use, 2006-2025 (`data/official/`, dataset 35392).
- **New series:** imported share of energy supply (`import_share`) in `data/taiwan_timeseries.csv`.
- **`viewer/refresh_reference_data.py`:** updates the parts of `docs/data/` that come from this repository's own
  tables, without the model folder. Model results and their date stay as they are.
- **Monthly archive of Taipower's open data:** `data/archive_taipower.py` and the workflow "Archive Taipower
  data" save five datasets month by month, before Taipower replaces them.

### Changed
- **2050 pathway, softer wording:** the results page and the 2050 page no longer say "without unmet demand"
  alone. They add that a simple check by the hour finds 2.4 to 12.9 GW missing on a calm summer evening
  (issue #1).
- **Key facts checked at the source** (`notes/log.md`, 2026-12-25): of the 17 facts marked "To verify", 13 are
  confirmed, 3 have a new value, and 1 is still open (wind speed off Changhua). Every fact has a year and a link.
  Targets for 2025 name the newer target that replaced them.
- **19 sources checked:** 13 are now `page_opened`, 6 stay `search_summary`; the note says what is confirmed.
- **Licences:** the note of 14 files in `data/official/` says what the official page states about reuse.

### Fixed
- **Homepage, imported energy:** 95.4% of energy supply was imported in 2025, not 99.0%. The old figure was the
  import share of oil: in the Energy Administration's file (dataset 8308) the column titles do not match the values.
  `data/build_timeseries.py` now picks the right column; the import dependence for 2025 is 94.6%, not 99.0%.
- **Key facts with a new value:** offshore wind target for 2035 18.3-19.9 GW (was 15.7), geothermal potential
  30-40 GW (was 35), average electricity price 3.76 NT$/kWh (was 3.75). Nuclear was 4.7% of Taipower's
  generation in 2024, not 8.2%.
- **Coal stock:** the source says 39 days (2022), not 41. The website shows both; the blockade cases still use 41.
- **`data/export_motel.py`:** no longer stops with a `NameError` at the end.
- **Contradictions between notes, data and website** (list with sources: `notes/log.md`, 2026-12-24):
  - Line into Taipei: 9,749 MW usable in the 6-region model everywhere; the note with 2,137 MW was wrong
    (this also corrects the cutset note under tem-v0.3.0). Taipower's real limit is still not found.
  - Taipower's 104 and 1,608 MW (2022) are the room still left, not total limits; they are no longer
    set beside line capacities.
  - `config/scenarios/calibrated_onwind.yaml`: factor 1.27 instead of 2.38. No published result used it.
  - The 35 kV threshold does not change Taiwan's grid; 1.42 GW of batteries is the end of 2024 (0.16 GW
    built + 1.26 GW bought); legal LNG stock is 8 days (2024) and 14 days (2027), other steps to verify.
  - Solar limits explained: 39.4 GW from the land rules, 50.3 GW in the solved base case.
  - Smaller: demand 251.4 TWh in `data/README.md`, status of the 2018 run, descriptions of datasets 37331 and
    38959, the demand behind PyPSA-Earth's default mix, 79 buses, `model.lock` commit.
- **Note on the shortage in the Taipei region:** every place that uses this result now says that the demand per
  region is being corrected. The text exists once, in `viewer/region_note.py`.

## [tem-v0.4.0] - 2026-11-30

### Changed
- **Website structure, phase 1 (`notes/WEBSITE_RESTRUCTURE_PLAN.md`):**
  - The menu has three sections: Taiwan data, The model, Results, plus Home and About. It replaces
    the 12 tabs in one row. A second row lists the pages of the current section.
  - `viewer/site_nav.py` writes the menu into every page from one definition; `stamp_assets.py` runs it.
  - Every page section is tagged: Taiwan data, Model input, Model check, Model result or Draft, in
    both languages.
  - Clearer page names: Model dashboard → Results: today's system and plans, Model data → Model
    inputs, Taiwan energy data → Energy statistics, Sector model (draft) → 2050 pathway (draft).
  - Home cards are grouped by section, with a legend of the tags.
  - Anchor jumps clear the sticky header at any width and language; on phones the header scrolls
    away.
- **README (second pass):** prerequisites with links, what a run produces and how to look at it,
  and a note that the notebooks view results but do not run the model.
- **README:** opens with "What do you want to do?" (see results, use the Taiwan data, run the model,
  sandbox, contribute) and a short "run the model" section. GETTING_STARTED, CONTRIBUTING and
  AGENTS point to `setup.sh`.

### Added
- **Website structure, phase 4 (`notes/WEBSITE_RESTRUCTURE_PLAN.md`):** the last two mixed pages are
  split along the line between Taiwan data and the model.
  - `grid.html` keeps Taiwan's grid statistics, resilience plan and fuel supply (Taiwan data). The
    OSM-to-model network, the corridors vs official transfer margins, the 345 kV cutsets and the
    OSM explorers (now collapsed) move to `model-grid.html` (The model › Grid & regions). The
    regional LNG blockade table moves to `energy-security.html`.
  - `weather-re.html` keeps ERA5 weather and renewable potential (The model), with a new "Checks
    against Taiwan data" section. Measured capacity factors, resource surveys and county solar
    approvals move to `weather-data.html` (Taiwan data › Weather & resources). The weather and
    drought stress tests move to `results-plans.html`.
  - Old anchors (`grid.html#sec-model`, `weather-re.html#sec-taiwan-local`, ...) open the new
    page, keeping the language. The menu no longer needs links to parts of pages.
  - `grid.js` and `weather-re.js` draw only the parts present on each page, so one script serves
    several pages. Long dropdowns no longer widen the page on phones.
  - The menu tabs no longer shift when you change page (the current tab keeps its width), and
    Home and the Overview pages carry the same bilingual site name as the other pages.
- **Website structure, phase 3 (`notes/WEBSITE_RESTRUCTURE_PLAN.md`):**
  - Split `docs/dashboard.html` into focused pages by layer: `results-today.html` (Results › Today's system 2013), `results-plans.html` (Results › 2030 / 2034 plans), `runs.html` (Results › All runs), `validation.html` (The model › Validation), and `run-inputs.html` (The model › Run inputs).
  - Split `docs/taiwan-data.html` into `electricity.html` (Electricity: history & plans, with "All series" collapsed), `sectors.html` (Energy use by sector), `sources.html` (shared Sources & SHA-256 reference registry), and the collapsed Key figures explorer on `data.html#facts`.
  - Added a summary box first on every new page (with headline figures from `viewer/site_figures.py`), reused `assets/app.js` and `assets/taiwan-data.js` across the split pages, and kept `dashboard.html` and `taiwan-data.html` as short index pages that redirect old `?case=` and `#anchor` links until phase 4.
- **Website structure, phase 2 (`notes/WEBSITE_RESTRUCTURE_PLAN.md`):**
  - New Home on one screen: three doors (Taiwan data, The model, Results) with two headline figures
    each. The Results door shows today's system and the 2030/2034 plans, then the 2050 pathway with
    its Draft badge and a one-line caveat. Below the doors: a sandbox button and a link to the
    challenges. The page cards moved to the landing pages.
  - Section landing pages `data.html`, `model.html` and `results.html`: 3-5 key messages taken from
    the existing pages, each linking to its details, then cards to the section's pages. In the menu,
    each section opens its landing page, listed first as "Overview".
  - `viewer/site_figures.py` writes every figure on these four pages from `docs/data/` (none is
    typed by hand) and checks the sentences that state results in words (e.g. "net zero without new
    nuclear") against the same data. `stamp_assets.py`, and so the exporter, runs it.
- **`setup.sh`:** one-command setup for a new machine. It clones the model fork next to this
  repository at the `model.lock` commit, creates the conda environment from the matching lock file,
  checks the Copernicus key and disk space, writes `.tem-env.sh` (`$PY`, `$M`, `$C`), and dry-runs
  Test 1; `--run-test` also runs it.
- **Traditional Chinese guides:** `README.zh-TW.md`, `GETTING_STARTED.zh-TW.md` and
  `CONTRIBUTING.zh-TW.md`, linked from the English versions (English stays the main version).
- **GETTING_STARTED:** a section on looking at results in Jupyter (`viewer/*.ipynb`).

### Fixed
- **`viewer/simulation_viewer.ipynb`:** finds `viewer_helper.py` in this repository and the results
  in the model folder through `paths.py`; it had stopped working after the September split.

## [tem-v0.3.0] - 2026-11-24

### Added
- **Track B1 — High-resolution grid & 345 kV cutset diagnostics (`docs/grid.html`, `config/scenarios/clusters_12.yaml`):**
  - Added 12-region spatial resolution scenario overlay (`config/scenarios/clusters_12.yaml`).
  - Exported latitudinal cutset analysis (`Taipei Basin 24.95°N`, `Central→North 24.65°N`, `South→Central 23.50°N`) comparing OSM `elec.nc` (`345 kV` vs `161/69 kV`), a 12-subregion clustering of 79-bus `elec_s.nc`, and the 6-region sandbox grid (showing how `6 nodes` collapses Taipei Basin imports to `3,053 MVA` / `2,137 MW` usable vs. `9,250 MVA` / `6,475 MW` usable at `12 nodes`).
- **Track B2 — Hydro drought, 2018 weather & calibrated onshore wind stress tests (`docs/weather-re.html`, `config/scenarios/calibrated_onwind.yaml`):**
  - Added `"drought"` (`-50%` hydro/RoR inflow) and `"tw_wind"` (`+27%` clustered onshore wind toward `28.5%` MOEA FiT benchmark) variants in `sandbox/levers.py` & `sandbox/run_scenario.py`, plus `config/scenarios/calibrated_onwind.yaml` (`correction_factor: 2.38` for unclustered ERA5 national potential with physical cap clip at `1.0`).
- **Track B3 — Sub-national LNG terminal & northbound pipeline disruption modeling (`sandbox/levers.py`, `sandbox/run_scenario.py`, `docs/grid.html`):**
  - Added `"yongan_lng"` (`-58%`), `"taichung_lng"` (`-28%`), `"guantang_lng"` (`-14%`), and `"subsea_gas_pipeline"` regional damage sites in `DAMAGE_SITES`, splitting Taiwan gas supply into South/Central/North pools connected by figure-8 trunk pipelines during blockades while preserving all existing single-pool hashes.

### Fixed
- **Track A1 (`data/check_data.py`):** Registered all 8 unregistered files in `data/official/`, linked `moeaea_household_appliances_2024` to its transcribed CSV, and added Taipower URL to `taiwan_key_facts.csv` (`68 sources checked: 0 errors, 0 warnings`).
- **Track A2 (Model fork):** Patched OSM `way/1331526157` (`690000 -> 69000` V) in `scripts/clean_osm_data.py` and clipped `correction_factor` capacity factors at `<= 1.0` in `scripts/build_renewable_profiles.py` (documented in `FORK_CHANGES.md` and `model.lock`).
- **Track A3 (Sector pathway diagnostics):** Explained why 2050 ×1 synthetic-oil import runs pin `CO2Limit` dual at `467 €/t` (`120 €/MWh ÷ 0.2571 tCO₂/MWh`) and exposed `co2_stored_price_EUR_t` and load-weighted `elec_price_EUR_MWh` across all pathways in `viewer/export_dashboard_data.py` and `docs/assets/sector-pathway.js`.

## [tem-v0.2.0] - 2026-11-22

### Added
- Detailed **Taiwan weather and renewable energy (RE) potential** dataset, exporter (`viewer/export_weather_re_data.py` -> `docs/data/weather_re_data.json`), technical note (`notes/TAIWAN_WEATHER_RE_DATA.md`), and dedicated interactive website tab (`docs/weather-re.html` + `docs/assets/weather-re.js`).
- ERA5 2013 vs. 2018 spatial weather maps (100 m wind speed, winter vs. summer monsoon shift, solar GHI & direct/diffuse split, 2 m temperature, runoff, wind roses), diurnal & seasonal solar–wind complementarity, 30-plant hydro inflow, Dunkelflaute & typhoon high-wind cut-out analysis, 5-carrier technical potential (`solar`, `onwind`, `offwind-ac`, `offwind-dc`, `offwind-float`), Copernicus/GEBCO/WDPA exclusion rules, and 22-county official solar PV approvals (2015–2025).
- Repository release tagging convention (`tem-vX.Y.Z`) and `CHANGELOG.md`.

## [tem-v0.1.0] - 2026-11-22

### Added
- Detailed **Taiwan electrical grid and energy network data** (`notes/TAIWAN_GRID_DATA.md`, `viewer/export_grid_data.py` -> `docs/data/grid_data.json`, and dedicated `docs/grid.html` + `docs/assets/grid.js` tab): Taipower 345/161/69 kV transmission & substation stats, 2005–2025 MOEA line losses & load factors, OpenStreetMap (`734` substations, `1,876` lines, `253` cables) vs. PyPSA-Earth `elec.nc`/`elec_s_6_ec.nc` analysis (including root-cause identification of Hualien `690 kV` Bus `91` from OSM `way/1331526157`), 10-Year Grid Resilience Plan (`NT$564.5B`), 345 kV trunk upgrades, storage & smart-grid KPIs, and all 7 LNG terminals + figure-8 gas pipeline corridors & fuel stockpiles.
- Unified two-row navigation header across all website pages (consistent Row 1 `Pages` tabs + Row 2 `Sections` anchors inside `.topbar`).
- Updated and cross-linked project log (`notes/log.md`) and roadmap (`notes/todo.md`) across `README.md`, `AGENTS.md`, `GETTING_STARTED.md`, and `notes/GITHUB_PAGES.md`.

### Fixed
- Resolved `.status.info` CSS class collision with the `17px` `.info` tooltip icon and aligned `.tile` child classes on `docs/grid.html`.
- Ignored low-voltage `<1,000 V` tags (e.g., `750 V` traction, `220 V`) when parsing OSM kV tiers in `viewer/export_grid_data.py`.

## [pre-split-2026-09] - 2026-09-26

- Baseline state before splitting the Taiwan study repository (`taiwan-energy-model`) from the PyPSA-Earth model fork (`BartonChenTW/pypsa-earth`, commit `82cfd1a2`).
