# 入門指南：使用台灣能源系統模型

[English](GETTING_STARTED.md) | **繁體中文**

> 英文版為主要版本；兩者若有出入，以英文版為準。

本指南說明如何自行執行模型。模型使用開源能源系統模型 **PyPSA-Earth**，搭配本儲存庫（TEM，
taiwan-energy-model）中的台灣資料與設定。

不想執行、只想看結果，請看網站：https://bartonchentw.github.io/taiwan-energy-model/。

## 快速安裝

`setup.sh` 會替你完成第 2 至 4 節，並確認模型可以執行。Windows 請在 Git Bash 中執行；Linux 與
macOS 請在終端機中執行。你仍需先安裝 Git 與 conda（第 1 節），第一次執行時還需要 Copernicus
金鑰（第 4 節）。

```bash
git clone https://github.com/BartonChenTW/taiwan-energy-model.git
cd taiwan-energy-model
bash setup.sh              # 依 model.lock 下載 ../pypsa-earth、建立環境、試跑（dry run）測試 1
bash setup.sh --run-test   # 同上，並執行測試 1（第一次執行需下載資料，約一到數小時）
source .tem-env.sh         # 設定 $PY、$M（模型資料夾）與 $C（設定檔資料夾），供以下指令使用
```

- **可重複執行**：已完成的步驟會自動略過。已存在的模型資料夾不會被更動版本；若其版本與
  `model.lock` 不同，腳本只會提出警告。
- **選項**：`bash setup.sh --help`（其他模型資料夾、環境名稱或路徑、改用最新模型版本而非
  `model.lock`）。
- **環境**：`setup.sh` 直接使用環境中的 Python，並自行設定 GDAL/PROJ 變數，因此不需要
  `conda activate`。載入 `.tem-env.sh` 後，本指南中的 `python` 請改用 `$PY`。

以下各節說明如何手動完成每個步驟。

## 1. 需要準備什麼

| 項目 | 說明 |
| --- | --- |
| 電腦 | Windows、Linux 或 macOS。一週的測試可在筆電上執行；全年與部門耦合（sector-coupled）的執行是在工作站上完成（記憶體需求未量測）。約需 30 GB 可用磁碟空間（資料包、氣象資料、輸出結果）。 |
| Git 與 conda | 建議使用 [Miniforge](https://github.com/conda-forge/miniforge)（含 conda 與 mamba）。 |
| Copernicus CDS 帳號 | 免費。只需使用一次，用來下載 2013 年氣象資料（ERA5）：https://cds.climate.copernicus.eu |
| 求解器 | 環境中已安裝 HiGHS，可執行所有電力部門的案例。部門耦合路徑是以 Gurobi（需授權）求解；HiGHS 也可以，但較慢（未做效能比較）。 |

## 2. 取得兩個儲存庫，並排放置

```bash
mkdir tem && cd tem
git clone https://github.com/BartonChenTW/taiwan-energy-model.git
git clone --branch taiwan https://github.com/BartonChenTW/pypsa-earth.git
```

兩個資料夾必須放在同一層：

```
tem/
  taiwan-energy-model/   台灣設定檔、資料、情境沙盒、匯出程式、網站（本儲存庫）
  pypsa-earth/           模型：加入台灣選項的 PyPSA-Earth（taiwan 分支）
```

- **模型版本**：`taiwan-energy-model/model.lock` 記錄產生已發布結果所用的模型版本（commit）。
  若要使用完全相同的版本，請在 `pypsa-earth/` 中執行 `git checkout <commit>`。
- **其他配置**：若模型資料夾放在別處，請設定 `PYPSA_EARTH_DIR`。但設定檔本身假設兩者並排，
  例如 `../taiwan-energy-model/data/fleet/...`。

## 3. 建立 Python 環境

```bash
cd pypsa-earth
mamba env create -f envs/environment.yaml      # 或使用對應作業系統的鎖定檔，例如 envs/win-64.lock.yaml
conda activate pypsa-earth
```

環境中包含 PyPSA、Snakemake、atlite 與 HiGHS。

## 4. 下載資料並建立氣象檔（只需一次）

1. **Copernicus 金鑰**：將 CDS API 金鑰存成 `~/.cdsapirc`（Windows 為 `C:\Users\<你的帳號>\.cdsapirc`）：
   ```
   url: https://cds.climate.copernicus.eu/api
   key: <你的金鑰>
   ```
2. **第一次執行**：執行一次較短的測試 1，並加上只用一次、用來建立氣象資料（cutout）的疊加檔
   （以下指令在 `pypsa-earth/` 中執行）：
   ```bash
   C=../taiwan-energy-model/config
   python -m snakemake -j 1 solve_all_networks --configfile $C/config_tw_test1_highs.yaml $C/scenarios/build_cutout.yaml
   ```
   - **下載內容**：這次執行會下載 PyPSA-Earth 的資料包（數 GB）、台灣的 OpenStreetMap 資料、
     成本資料，以及 2013 年的 ERA5 氣象資料。氣象資料寫入 `cutouts/cutout-2013-era5-tw.nc`。
   - **時間**：視下載速度，第一次執行約需一到數小時。之後的執行會沿用這些資料。
   - **平行工作數**：`-j 1` 表示一次執行一個工作；若電腦記憶體足夠，可以調高。

## 5. 執行模型

所有 Snakemake 指令都在 `pypsa-earth/` 中執行，設定檔則來自 `taiwan-energy-model/config/`：

```bash
C=../taiwan-energy-model/config
python -m snakemake -j 1 solve_all_networks --configfile $C/config_tw_test1_highs.yaml -n   # 試跑：列出將執行的步驟
python -m snakemake -j 1 solve_all_networks --configfile $C/config_tw_test1_highs.yaml      # 2013 年的一週，數分鐘
python -m snakemake -j 1 solve_all_networks --configfile $C/config_tw_test2_highs.yaml $C/scenarios/base_case.yaml   # 2013 全年
```

| 設定檔（在 `config/` 中） | 模擬內容 |
| --- | --- |
| `config_tw_test1_highs.yaml` | 現況系統，2013 年 3 月 1-8 日，4 小時時間步長，6 個區域（快速檢查） |
| `config_tw_test2_highs.yaml` | 現況系統，2013 全年。單獨執行無可行解，務必加上下列疊加檔之一 |
| `+ scenarios/base_case.yaml` | **網站的基準案例**：測試 2，並允許缺電（load shedding） |
| `+ scenarios/future_2030.yaml`、`future_2034.yaml` | 經濟部 2030 與 2034 年規劃 |
| `+ scenarios/weather_2011.yaml`、`weather_2018.yaml` | 其他氣象年（各需自己的氣象資料檔） |
| `+ scenarios/sector_path_2050*.yaml` | 部門耦合路徑 2030 → 2050（見 `notes/TAIWAN_2050_PATHWAY.md`，英文） |

情境疊加檔放在基準設定檔之後：`--configfile $C/config_tw_test2_highs.yaml $C/scenarios/future_2030.yaml`。

- **基準案例為何需要疊加檔**：在 6 個區域的模型中，通往臺北區域的單一線路無法承載夏季尖峰，因此
  單獨執行測試 2 無解。`base_case.yaml` 允許缺電，不足的部分會以未供應電量呈現。
- **結果**：寫入 `pypsa-earth/results/<執行名稱>/`。網路檔為 PyPSA 格式（`.nc`），可在 Python 中
  以 `pypsa.Network(path)` 開啟。
- **設定**：要查看或修改設定，請讀 `config/` 中的設定檔。台灣設定檔對 PyPSA-Earth 預設值所做的
  每一項修改都寫在其中。

### 核對您的基準案例

在 `taiwan-energy-model/` 中執行下列指令，顯示您的執行結果的三項主要數字：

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

- **已發布的結果**（`docs/data/index.json`）：目標函數值 9.4119e+09、未供應電量 834.9 GWh、CO2 排放
  134.1 Mt。
- **您的數字可能不同**：新環境會下載當下的 OpenStreetMap 電網資料，並使用 `model.lock` 中的模型
  commit；已發布的結果則使用 2026-07-17 的電網資料與較早的 commit。

### 用 Jupyter 檢視結果

`viewer/` 中的兩個 notebook 會讀取模型資料夾的輸出。它們用來檢視執行結果，不會啟動執行。
請在 `taiwan-energy-model/` 中，從模型環境啟動 JupyterLab：

```bash
source .tem-env.sh                 # 或：conda activate pypsa-earth（之後用 python 取代 $PY）
$PY -m jupyter lab viewer/simulation_viewer.ipynb
```

| Notebook | 顯示內容 |
| --- | --- |
| `simulation_viewer.ipynb` | `results/` 中已求解的結果：目標函數值、裝置容量、發電量、逐時調度、棄電、輸電，可並排比較所選的多個執行 |
| `raw_input_viewer.ipynb` | 單一執行的輸入（第一個程式碼儲存格中的 `RUN = ...`）：OpenStreetMap 電網資料表、流程中各階段的網路（匯流排、線路、發電機、負載、儲能）、再生能源出力曲線、分群地圖 |

## 6. 不用 Snakemake 的「如果…會怎樣」情境（情境沙盒）

情境沙盒在記憶體中修改現況系統，並以 HiGHS 在約 20 秒內重新求解。須先完成基準案例（第 5 節）。以下指令在
`taiwan-energy-model/` 中執行：

```bash
python sandbox/run_scenario.py --levers '{"add_offwind_GW": 10, "co2_cap_frac": 0.5}'
python sandbox/batch.py --list      # 預先定義的情境組合
python -m pytest sandbox -q         # 尚未求解的情境會當場求解，每個約 30 秒
```

可調整的參數（lever）列在 `sandbox/levers.py`。

## 7. 更新網站資料（選用）

```bash
python viewer/export_dashboard_data.py      # 讀取模型結果，寫入 docs/data/
cd docs && python -m http.server 8000       # 然後開啟 http://localhost:8000
```

## 延伸閱讀

以下文件皆為英文。

| 主題 | 檔案 |
| --- | --- |
| 哪些輸入來自 PyPSA-Earth、哪些來自台灣來源 | `notes/DATA_PROVENANCE.md` |
| 台灣電網、OSM 與 PyPSA 拓樸比較、液化天然氣網路 | `notes/TAIWAN_GRID_DATA.md` |
| 台灣 ERA5 氣象（2013／2018）與再生能源技術潛力 | `notes/TAIWAN_WEATHER_RE_DATA.md` |
| 專案紀錄、待辦事項（路線圖）與版本紀錄 | `notes/log.md`、`notes/todo.md` 與 `CHANGELOG.md`（`tem-vX.Y.Z` 標籤） |
| 模型分支對 PyPSA-Earth 的修改 | [FORK_CHANGES.md](https://github.com/BartonChenTW/pypsa-earth/blob/taiwan/FORK_CHANGES.md) |
| 2050 淨零路徑 | `notes/TAIWAN_2050_PATHWAY.md` |
| 所有資料來源，含連結與檢查碼 | `data/sources.csv`，以及網站的「模型輸入」頁 |
| 貢獻資料或程式 | `CONTRIBUTING.zh-TW.md`（中文） |

## 疑難排解

| 問題 | 解決方式 |
| --- | --- |
| `build_renewable_profiles` 無法讀取 GEBCO（HDF5 外掛） | 以 `conda activate` 或 `source .tem-env.sh` 啟用環境；兩者都會設定 `GDAL_DATA`、`GDAL_DRIVER_PATH` 與 `PROJ_DATA`。 |
| `add_electricity` 讀取 IRENA 統計資料時失敗 | 刪除 powerplantmatching 資料夾中快取的 `IRENASTAT_capacities_2000-2023.csv` 後重新執行。分支會改從 Zenodo 下載。 |
| `prepare_ports` 出現憑證錯誤 | 將 World Port Index 的 CSV 存到 `pypsa-earth/data/ports/UpdatedPub150.csv`，分支就會使用本機檔案。 |
| 出力曲線未涵蓋模擬時段 | 氣象資料檔不存在或涵蓋其他時段。請用 `scenarios/build_cutout.yaml` 建立。 |
| 其他問題 | 請到 https://github.com/BartonChenTW/taiwan-energy-model/issues 開 issue（中英文皆可），並附上 Snakemake 的 log。 |
