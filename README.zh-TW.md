# 台灣能源系統模型（TEM）

[English](README.md) | **繁體中文**

> 英文版為主要版本；兩者若有出入，以英文版為準。

一個開放的台灣能源系統模型，包含台灣能源資料與來源、情境模擬及網站。模型以
[PyPSA-Earth](https://github.com/pypsa-meets-earth/pypsa-earth) 為基礎，透過分支（fork）
[BartonChenTW/pypsa-earth](https://github.com/BartonChenTW/pypsa-earth)（`taiwan` 分支）建置。

## 你想做什麼？

| 我想… | 從這裡開始 | 需要安裝嗎？ |
| --- | --- | --- |
| **看結果**（情境、電網、氣象、2050 路徑） | 網站：https://bartonchentw.github.io/taiwan-energy-model/ | 不需要 |
| **使用台灣資料**於自己的研究或工作 | [`data/sources.csv`](data/sources.csv)（所有來源，含連結與檢查碼）、[`data/`](data/) 中的資料表，以及 [`data/official/`](data/official/) 中的原始檔；也可在網站的[台灣資料](https://bartonchentw.github.io/taiwan-energy-model/data.html)、[資料來源](https://bartonchentw.github.io/taiwan-energy-model/sources.html)與[模型輸入](https://bartonchentw.github.io/taiwan-energy-model/model-data.html)頁面瀏覽 | 不需要，皆為 CSV／JSON／PDF |
| **自己執行模型** | 下方的[執行模型](#執行模型)，再看 [GETTING_STARTED.zh-TW.md](GETTING_STARTED.zh-TW.md) | 需要 |
| **用 Jupyter 檢視結果** | [`viewer/simulation_viewer.ipynb`](viewer/simulation_viewer.ipynb)（已求解的結果）、[`viewer/raw_input_viewer.ipynb`](viewer/raw_input_viewer.ipynb)（輸入資料）；見入門指南第 5 節 | 需要，且須先完成一次執行 |
| **快速試算「如果…會怎樣」情境** | 情境沙盒 [`sandbox/`](sandbox/)，見入門指南第 6 節（須先完成全年執行） | 需要 |
| **貢獻**資料或程式 | [CONTRIBUTING.zh-TW.md](CONTRIBUTING.zh-TW.md)。最有幫助的是台灣資料與經查證的來源。 | 視情況 |

## 執行模型

### 開始之前

| 需要 | 取得方式 |
| --- | --- |
| Git（Windows 請裝 Git for Windows，內含 Git Bash 終端機） | https://git-scm.com/downloads |
| conda，建議使用 Miniforge | https://github.com/conda-forge/miniforge |
| 免費的 Copernicus CDS 帳號與 API 金鑰，用於下載 2013 年氣象資料（只需一次） | https://cds.climate.copernicus.eu；金鑰的存放方式見入門指南第 4 節 |
| 約 30 GB 可用磁碟空間；測試 1 用筆電即可 | |

### 安裝並執行測試 1

模型由兩個並排的資料夾組成：**本儲存庫**（台灣設定檔、資料、網站）與**模型分支**（PyPSA-Earth
程式碼、Python 環境、下載資料、輸出結果）。`setup.sh` 會把兩者準備好。Windows 使用者請在
Git Bash 中輸入以下指令。

```bash
git clone https://github.com/BartonChenTW/taiwan-energy-model.git
cd taiwan-energy-model
bash setup.sh              # 依 model.lock 的版本下載 ../pypsa-earth、建立 conda 環境（10-30 分鐘）、
                           # 檢查 Copernicus 金鑰，並試跑（dry run）測試 1
bash setup.sh --run-test   # 執行測試 1：2013 年的一週、6 個區域；第一次執行需下載數 GB 資料，
                           # 約需一到數小時，之後每次只需數分鐘
```

### 會得到什麼、接下來做什麼

- **結果**存放在 `../pypsa-earth/results/<執行名稱>/`，為 PyPSA 網路檔（`.nc`）。
- **檢視結果**：在 Jupyter 中開啟 `viewer/simulation_viewer.ipynb`（入門指南第 5 節）。
- **其他執行**：`source .tem-env.sh` 會設定 `$PY`、`$M`（模型資料夾）與 `$C`（設定檔資料夾）。
  之後 2013 全年、2030／2034 年規劃、其他氣象年及 2050 路徑都只需一行指令，見入門指南第 5 節。

Notebook 用來檢視結果，不會執行模型。模型須如上透過 Snakemake 執行，因為一次執行是約 20
個步驟串成的流程（下載、建立電網、氣象出力曲線、求解）。

## 本儲存庫內容

| 資料夾 | 內容 | 使用者 |
| --- | --- | --- |
| `config/` | PyPSA-Earth 的台灣設定檔與情境疊加檔（overlay） | 模型執行 |
| `data/` | 台灣資料：來源登記表（`sources.csv`）、官方原始檔（`official/`）、整理後的資料表、電廠清單（`fleet/`）、建置腳本、檢查程式（`check_data.py`） | 模型執行、資料使用者、網站 |
| `sandbox/` | 情境沙盒：以現況系統試算「如果…會怎樣」情境，數秒內求解 | 模型使用者 |
| `viewer/` | 檢視輸入與結果的 Jupyter notebook，以及把模型結果匯出為網站資料的程式 | 模型使用者、網站維護者 |
| `docs/` | 網站（GitHub Pages）；`docs/data/` 由 `viewer/` 產生 | 所有人 |
| `notes/` | [專案紀錄](notes/log.md)、[待辦清單](notes/todo.md)、[電網與天然氣管網資料](notes/TAIWAN_GRID_DATA.md)、[氣象與再生能源潛力](notes/TAIWAN_WEATHER_RE_DATA.md)、2050 路徑、[資料來源說明](notes/DATA_PROVENANCE.md)、規劃文件（皆為英文） | 想深入了解的讀者 |
| `setup.sh`、`paths.py`、`model.lock` | 安裝腳本；模型資料夾位置（`PYPSA_EARTH_DIR`，預設 `../pypsa-earth`）；產生已發布結果所用的模型版本 | 模型執行 |

模型本身在本資料夾旁的 PyPSA-Earth 資料夾中執行。分支對 PyPSA-Earth 的修改見
[FORK_CHANGES.md](https://github.com/BartonChenTW/pypsa-earth/blob/taiwan/FORK_CHANGES.md)（英文）。

## 更多

- **版本發布**：[CHANGELOG.md](CHANGELOG.md)（英文），版本標籤為 `tem-vX.Y.Z`。
- **每項輸入的來源**：[notes/DATA_PROVENANCE.md](notes/DATA_PROVENANCE.md)（英文）。
- **問題與回報**：請開 [issue](https://github.com/BartonChenTW/taiwan-energy-model/issues)，中英文皆可。

聯絡：barton.chen.energy@gmail.com
