# Plan: restructure the website into Taiwan data → The model → Results

Status: phases 1 and 2 merged into `main` (2026-11-29); phase 3 built on branch `web/phase3-split`
(2026-11-29), waiting for review; phase 4 to do.

## Why

Feedback on 2026-11-28: the site shows too much at the start, and readers cannot tell which
content is Taiwan's data, which is the model, and which is a simulation result.

- **Flat menu:** the old menu had 12 tabs in one row.
- **Mixed topic pages:** most pages are built around a topic (grid, weather, dashboard) and mix
  all three layers:

| Page | Taiwan data | Model (inputs, checks) | Results |
| --- | --- | --- | --- |
| Taiwan energy data | all | | |
| Energy networks (`grid.html`) | official grid, losses, LNG, pipelines, resilience plan | OSM → PyPSA network, 6 regions, cutsets | regional LNG blockade |
| Weather & RE (`weather-re.html`) | measured data, county solar, official targets | ERA5, exclusions, technical potential | weather stress tests |
| Model data | | all | |
| Model dashboard | | inputs, PyPSA-Earth vs Taiwan data | results, scenarios, all runs, findings |
| Sandbox, Energy security | | | all |
| Sector model (draft) | | what was changed | pathway (draft) |

- **Confusable names:** "Model data", "Taiwan energy data" and "Model dashboard" sound alike, and
  "Model dashboard" was mostly results.

**Audience:** energy experts and students. Depth stays available; it moves behind a summary.

## Target

The plan combines three options from the discussion:
- **A, three sections:** Taiwan data → The model → Results.
- **B, layer tags:** a tag on every page section.
- **D, summary first:** a short start, detail on demand.

| Depth | What the reader sees |
| --- | --- |
| 1. Home | One screen, "three doors": Taiwan data / The model / Results, two headline numbers each, a sandbox button, challenges as a link |
| 2. Section landing pages (`data.html`, `model.html`, `results.html`) | 3-5 key messages, cards to the pages |
| 3. Pages | A summary box first, then charts; big tables and explorers collapsed or on appendix pages |

| Section | Pages |
| --- | --- |
| Taiwan data | Overview & key figures · Electricity: history & plans · Energy use by sector · Grid & fuel supply · Weather & resources · Sources |
| The model | Overview (PyPSA-Earth + what this project changed) · Grid & regions · Power plants · Weather → renewable potential · Costs · Validation |
| Results | **Today's system (2013)** · **2030 / 2034 plans** · **2050 pathway** (Draft) · Energy security · Sandbox · All runs · Request a run |

**Decisions (2026-11-28):**
- **Home:** the "three doors" layout.
- **Headline results:** today's system (2013), the 2030/2034 plans and the 2050 pathway. Energy
  security stays under Results but is not a headline.
- **2050 pathway:** listed under Results with a Draft badge. On Home it carries the badge and a
  one-line caveat.
- **Heaviest pages:** Model dashboard and Taiwan energy data get the strongest summary-first
  treatment.

## How it works

- **Navigation:** written by `viewer/site_nav.py` from one definition (`NAV`) into every page,
  between `<!-- site-nav -->` markers.
  - `viewer/stamp_assets.py` runs it, so every export keeps it.
  - Row 1: Home | Taiwan data | The model | Results | About. Each section opens its landing page.
  - Row 2: the section's tag, its landing page ("Overview"), then its pages. Parts of pages that
    belong to another section until they are split (e.g. `grid.html#sec-model`) are listed there
    as dotted links.
- **Layer tags:** a `data-layer` attribute on a section or panel; CSS writes the label in the page
  language.

| `data-layer` | Label (EN / 中文) | Colour |
| --- | --- | --- |
| `data` | Taiwan data / 台灣資料 | green (`--k-3`, as the Taiwan "data origin" tag) |
| `model` | Model input / 模型輸入 | blue (`--k-1`) |
| `check` | Model check: model vs data / 模型檢驗 | blue |
| `result` | Model result / 模擬結果 | orange (`--k-2`) |
| `draft` | Draft result, not reviewed / 草稿結果，尚未審查 | amber (`--k-4`), dashed |

- **Figures on Home and the landing pages:** written by `viewer/site_figures.py` from
  `docs/data/` into `<span data-fig="key">` elements; `stamp_assets.py` runs it. The page needs no
  fetch. Sentences that state a result in words ("net zero without new nuclear", "with lines at
  full rating, no demand goes unserved") are checked against the same data (`CLAIMS`), and the
  script warns when the data no longer supports them. `python viewer/site_figures.py --list` shows
  every figure with its value and source.
- **Header height:** a small script in the navigation block measures the sticky header (`--topbar-h`),
  so anchor jumps clear it at any width and language. On phones (≤ 760 px) the header is not sticky.

## Phases

Each phase gets its own branch and a local preview (`cd docs && python -m http.server`). It is
merged only after review, and stays bilingual.

| Phase | Work | Effort | Status |
| --- | --- | --- | --- |
| 1 | Navigation generator; two-row menu; layer tags; clearer names (Model dashboard → Results: today's system and plans, Model data → Model inputs, Taiwan energy data → Energy statistics, Sector model → 2050 pathway); Home cards grouped by section. No URL changes. | ~½ day | done |
| 2 | New Home (three doors, headline numbers read from `docs/data/`), section landing pages `data.html`, `model.html`, `results.html` | ½-1 day | done |
| 3 | Split the Model dashboard (results / plans / validation / inputs / all runs) and Taiwan energy data (overview / electricity / sectors / sources) | ~1 day | built, in review |
| 4 | Split Energy networks and Weather & RE at the data/model line; collapse explorers; redirect pages for old URLs and anchors | ~1 day | |

### Phase 3 detail: where the heavy pages go

| Model dashboard section | New place |
| --- | --- |
| Results (mix, capacity, dispatch, price, network) | Results › Today's system (2013) |
| Scenarios: weather years and future years | Results › 2030 / 2034 plans |
| Inputs (demand, potential, technology data) | The model (with Model inputs) |
| PyPSA-Earth data vs Taiwan data | The model › Validation |
| All runs | Results › All runs |
| Findings | Key messages on the Results landing page |

| Taiwan energy data section | New place |
| --- | --- |
| Key figures | Taiwan data overview, with key messages |
| History and projections | Electricity: history & plans ("All series" collapsed) |
| Energy use in all sectors | Energy use by sector |
| Data sources | Sources (shared by the data pages) |

## Known issues to handle later

- **Narrow screens:** the toolbar and some tables are wider than the screen. This was already the
  case before phase 1. Desktop Chrome cannot render narrower than about 500 px, so check it on a
  phone or in device emulation.
- **Toolbar on phones:** at about 390 px the language button wraps ("繁/中") and the toolbar
  crowds the title. The new pages themselves have no horizontal scroll at 390 px (checked in
  an iframe, since desktop Chrome cannot render narrower than about 500 px).
- **Unused language strings:** `nav_*` keys in `assets/app.js`, `sandbox.js` and `taiwan-data.js`
  still hold old page names. They are left over from older menus; nothing uses them now.
