# Getting started: using the Taiwan energy system model

**English** | [繁體中文](GETTING_STARTED.zh-TW.md)

This guide shows how to run the model yourself. It uses **PyPSA-Earth**, an open energy system
model, together with the Taiwan data and settings in this repository (TEM, taiwan-energy-model).

To look at results without running anything, see the website:
https://bartonchentw.github.io/taiwan-energy-model/.

## Quick setup

`setup.sh` does sections 2 to 4 for you, and checks that a run works. Run it in Git Bash on Windows,
or in a terminal on Linux or macOS. You still need Git, conda (section 1) and, for the first run, a
Copernicus key (section 4).

```bash
git clone https://github.com/BartonChenTW/taiwan-energy-model.git
cd taiwan-energy-model
bash setup.sh              # clone ../pypsa-earth at model.lock, create the environment, dry-run Test 1
bash setup.sh --run-test   # the same, then run Test 1 (first run: downloads, one to several hours)
source .tem-env.sh         # sets $PY, $M (model folder) and $C (configs) for the commands below
```

- **Safe to run again:** every step is skipped when it is already done. An existing model checkout is
  left at the commit it is on; the script only warns if that differs from `model.lock`.
- **Options:** `bash setup.sh --help` (other model folder, environment name or prefix, latest model
  instead of `model.lock`).
- **Environment:** `setup.sh` runs Python from the environment directly and sets the GDAL/PROJ
  variables itself, so `conda activate` is not needed. With `.tem-env.sh` sourced, use `$PY` where
  this guide writes `python`.

The sections below explain each step by hand.

## 1. What you need

| Item | Notes |
| --- | --- |
| Computer | Windows, Linux or macOS. The one-week test runs on a laptop; the full-year and sector-coupled runs were made on a workstation (memory needs not measured). About 30 GB of free disk space (data bundle, weather, outputs). |
| Git and conda | [Miniforge](https://github.com/conda-forge/miniforge) (conda + mamba) is recommended. |
| Copernicus CDS account | Free. Needed once, to download 2013 weather (ERA5): https://cds.climate.copernicus.eu |
| Solver | HiGHS is installed with the environment and runs all electricity cases. The sector-coupled pathway was run with Gurobi (a licence is needed); HiGHS works but is slower (not benchmarked). |

## 2. Get the two repositories, side by side

```bash
mkdir tem && cd tem
git clone https://github.com/BartonChenTW/taiwan-energy-model.git
git clone --branch taiwan https://github.com/BartonChenTW/pypsa-earth.git
```

The folders must sit next to each other:

```
tem/
  taiwan-energy-model/   Taiwan configs, data, sandbox, exporter, website (this repository)
  pypsa-earth/           the model: PyPSA-Earth with the Taiwan options (branch taiwan)
```

- **Model version:** `taiwan-energy-model/model.lock` names the model commit the published results
  were made with. To use exactly that version, run `git checkout <commit>` in `pypsa-earth/`.
- **Another layout:** set `PYPSA_EARTH_DIR` if the model folder is elsewhere. The configs themselves
  assume the side-by-side layout, e.g. `../taiwan-energy-model/data/fleet/...`.

## 3. Create the Python environment

```bash
cd pypsa-earth
mamba env create -f envs/environment.yaml      # or a lock file for your system, e.g. envs/win-64.lock.yaml
conda activate pypsa-earth
```

The environment includes PyPSA, Snakemake, atlite and HiGHS.

## 4. Download data and build the weather file (once)

1. **Copernicus key:** save your CDS API key in `~/.cdsapirc` (on Windows `C:\Users\<you>\.cdsapirc`):
   ```
   url: https://cds.climate.copernicus.eu/api
   key: <your key>
   ```
2. **First run:** run the short Test 1 once, adding the one-off overlay that builds the cutout (run
   these commands in `pypsa-earth/`):
   ```bash
   C=../taiwan-energy-model/config
   python -m snakemake -j 1 solve_all_networks --configfile $C/config_tw_test1_highs.yaml $C/scenarios/build_cutout.yaml
   ```
   - **Downloads:** this run fetches PyPSA-Earth's data bundle (several GB), OpenStreetMap data for
     Taiwan, the cost data, and ERA5 weather for 2013. The weather is written to
     `cutouts/cutout-2013-era5-tw.nc`.
   - **Time:** the first run takes from about an hour to several hours, depending on the download
     speed. Later runs reuse all of this.
   - **Parallel jobs:** `-j 1` runs one job at a time; raise it if your machine has the memory.

## 5. Run the model

All Snakemake commands run in `pypsa-earth/`, with configs from `taiwan-energy-model/config/`:

```bash
C=../taiwan-energy-model/config
python -m snakemake -j 1 solve_all_networks --configfile $C/config_tw_test1_highs.yaml -n   # dry run: what would run
python -m snakemake -j 1 solve_all_networks --configfile $C/config_tw_test1_highs.yaml      # one week of 2013, minutes
python -m snakemake -j 1 solve_all_networks --configfile $C/config_tw_test2_highs.yaml $C/scenarios/base_case.yaml   # full year 2013
```

| Config (in `config/`) | What it models |
| --- | --- |
| `config_tw_test1_highs.yaml` | Today's system, 1-8 March 2013, 4-hour steps, 6 regions (quick check) |
| `config_tw_test2_highs.yaml` | Today's system, full year 2013. Infeasible on its own; always add an overlay below |
| `+ scenarios/base_case.yaml` | **The base case of the website:** Test 2 with load shedding allowed |
| `+ scenarios/future_2030.yaml`, `future_2034.yaml` | The MOEA plans for 2030 and 2034 |
| `+ scenarios/weather_2011.yaml`, `weather_2018.yaml` | Other weather years (each needs its own cutout) |
| `+ scenarios/sector_path_2050*.yaml` | Sector-coupled pathway 2030 → 2050 (see `notes/TAIWAN_2050_PATHWAY.md`) |

Scenario overlays go after the base config: `--configfile $C/config_tw_test2_highs.yaml $C/scenarios/future_2030.yaml`.

- **Why the base case needs an overlay:** with 6 regions, the single line into the Taipei region cannot
  carry the summer peak, so Test 2 alone has no solution. `base_case.yaml` allows load shedding, and the
  shortfall shows up as unserved energy.
- **Results:** they are written to `pypsa-earth/results/<run name>/`. The networks are PyPSA files
  (`.nc`); open them with `pypsa.Network(path)` in Python.
- **Settings:** to see or change a setting, read the config files in `config/`. Every change that
  the Taiwan configs make to PyPSA-Earth's defaults is written there.

### Check your base case

Print the three main figures of your run, in `taiwan-energy-model/`:

```bash
python - <<'EOF'
import sys; sys.path.insert(0, "sandbox")
import pypsa
from levers import BASES
from run_scenario import REPO, emissions_t
n = pypsa.Network(str(REPO / BASES["today"]["solved"]))
shed = n.generators_t.p[n.generators.index[n.generators.carrier == "load shedding"]].sum(axis=1)
print(f"objective {n.objective:.4e}")
print(f"unserved {(shed * n.snapshot_weightings.generators).sum() / 1e3:.1f} GWh, CO2 {emissions_t(n) / 1e6:.1f} Mt")
EOF
```

- **Published run** (`docs/data/index.json`): objective 9.4119e+09, 834.9 GWh unserved, 134.1 Mt CO2.
- **Your figures may differ:** a new setup downloads today's OpenStreetMap grid and uses the model
  commit in `model.lock`. The published run used grid data of 2026-07-17 and an earlier commit.

### Look at the results in Jupyter

Two notebooks in `viewer/` read the model folder's outputs. They look at runs; they do not start
them. Start JupyterLab from the environment, in `taiwan-energy-model/`:

```bash
source .tem-env.sh                 # or: conda activate pypsa-earth (then use python instead of $PY)
$PY -m jupyter lab viewer/simulation_viewer.ipynb
```

| Notebook | Shows |
| --- | --- |
| `simulation_viewer.ipynb` | Solved runs in `results/`: objective, capacities, generation, dispatch, curtailment, transmission, side by side for the runs you pick |
| `raw_input_viewer.ipynb` | The inputs of one run (`RUN = ...` in the first code cell): OpenStreetMap grid tables, the networks through the workflow (buses, lines, generators, loads, storage), renewable profiles, clustering maps |

## 6. What-if scenarios without Snakemake (the sandbox)

The sandbox changes today's system in memory and re-solves it with HiGHS in about 20 seconds. It
needs the base case (section 5) to have run first. Run these commands in `taiwan-energy-model/`:

```bash
python sandbox/run_scenario.py --levers '{"add_offwind_GW": 10, "co2_cap_frac": 0.5}'
python sandbox/batch.py --list      # the predefined grid of scenarios
python -m pytest sandbox -q         # solves missing scenarios, about 30 s each
```

The levers are listed in `sandbox/levers.py`.

## 7. Refresh the website data (optional)

```bash
python viewer/export_dashboard_data.py      # reads the model's results, writes docs/data/
cd docs && python -m http.server 8000       # then open http://localhost:8000
```

## Where to read more

| Topic | File |
| --- | --- |
| Which inputs come from PyPSA-Earth and which from Taiwan sources | `notes/DATA_PROVENANCE.md` |
| Taiwan electrical grid, OSM vs. PyPSA topology & LNG networks | `notes/TAIWAN_GRID_DATA.md` |
| Taiwan ERA5 weather (2013/2018) & renewable energy technical potential | `notes/TAIWAN_WEATHER_RE_DATA.md` |
| Project log, open tasks (roadmap) and release changelog | `notes/log.md`, `notes/todo.md` and `CHANGELOG.md` (`tem-vX.Y.Z` tags) |
| What the model fork changes in PyPSA-Earth | [FORK_CHANGES.md](https://github.com/BartonChenTW/pypsa-earth/blob/taiwan/FORK_CHANGES.md) |
| The 2050 net-zero pathway | `notes/TAIWAN_2050_PATHWAY.md` |
| Every data source, with links and checksums | `data/sources.csv`, and the Model inputs page of the website |
| Contributing data or code | `CONTRIBUTING.md` |

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `build_renewable_profiles` fails to read GEBCO (HDF5 plugin) | Activate the environment with `conda activate` or `source .tem-env.sh`; both set `GDAL_DATA`, `GDAL_DRIVER_PATH` and `PROJ_DATA`. |
| `add_electricity` fails while reading IRENA statistics | Delete the cached `IRENASTAT_capacities_2000-2023.csv` in powerplantmatching's data folder and run again. The fork downloads it from Zenodo. |
| `prepare_ports` fails with a certificate error | Save the World Port Index CSV to `pypsa-earth/data/ports/UpdatedPub150.csv`; the fork then uses the local copy. |
| A profile does not cover the snapshots | The cutout is missing or covers another period. Build it with `scenarios/build_cutout.yaml`. |
| Anything else | Open an issue at https://github.com/BartonChenTW/taiwan-energy-model/issues and include the Snakemake log. |
