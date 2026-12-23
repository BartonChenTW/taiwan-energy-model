# 貢獻指南：台灣能源系統模型（TEM）

[English](CONTRIBUTING.md) | **繁體中文**

> 英文版為主要版本；兩者若有出入，以英文版為準。

歡迎貢獻：台灣資料與來源、查核現有數字、模型設定、程式碼，以及修正網站內容或其中文翻譯。

## 貢獻方式

| 你想要 | 請這樣做 |
| --- | --- |
| 提供來源、指出錯誤或缺少的數字 | 開一個 [issue](https://github.com/BartonChenTW/taiwan-energy-model/issues/new/choose)。「Data source」表單會列出需要的所有資訊。 |
| 查證標示「待查證」的數字 | 在官方文件中找到該數字，將其證據等級改為 `downloaded` 或 `page_opened`，並註明頁碼或表號（第 3.5 節） |
| 新增資料或修正資料表 | 送出 pull request（第 2 節） |
| 改變模型的運作方式 | 設定：本儲存庫的 `config/`。模型程式碼：分支 [BartonChenTW/pypsa-earth](https://github.com/BartonChenTW/pypsa-earth) 的 `taiwan` 分支（第 4 節） |
| 改善網站或其翻譯 | `docs/`（第 5 節） |

## 1. 共通規則

- **可追溯**：每個數字都必須能追溯到來源，也就是一個連結，加上數字所在的頁碼、表號或欄位。
- **不含機密或個人資料**：不可包含密碼、API 金鑰或權杖（token），也不可包含個人資訊。儲存庫與
  網站都是公開的。
- **只放可再散布的檔案**：只有在授權允許再散布時，才提交下載的檔案。政府資料開放授權條款第 1
  版與 CC BY 允許；許多期刊 PDF 與付費報告則不允許。不確定時，只登記連結，不放檔案。
- **不放模型輸出**：`resources/`、`networks/` 與 `results/` 留在模型資料夾中。
- **檔案大小**：資料檔請小於 20 MB；`data/check_data.py` 會拒絕超過 50 MB 的檔案。

## 2. 工作流程

1. **Fork 並建立分支**：在 GitHub 上 fork 本儲存庫，建立以修改內容命名的分支，例如
   `data/moeaea-generation-2025`。
2. **進行修改**：以小的 commit 提交，每則訊息說明改了什麼、為什麼改。
3. **執行檢查**：
   ```bash
   python data/check_data.py        # 只需要 Python 與 pandas
   ```
   - 若修改的是由建置腳本產生的資料表，也請執行該腳本。`data/build_timeseries.py` 需要模型
     資料夾放在本資料夾旁；找不到時會停止執行。
   - 若修改了網站，請在本機開啟檢查（`cd docs && python -m http.server`）。
4. **開啟 pull request**：範本中有簡短的檢查清單，每個 pull request 都會自動執行資料檢查，以及
   不需要模型資料夾的建置腳本與測試。
5. **審查**：維護者會查核來源，並將數字與所引用的文件比對。

## 3. 貢獻資料

### 3.1 資料存放位置

| `data/` 中的檔案 | 內容 | 編輯方式 |
| --- | --- | --- |
| `sources.csv` | **來源登記表。**每份文件、資料集或網頁一列。其他檔案都以 `source_id` 引用它。 | 手動 |
| `official/` | 下載的官方檔案，逐位元組保留原樣（SHA-256 記錄在 `sources.csv`） | 手動（下載） |
| `taiwan_key_facts.csv` | 網站「能源統計」頁上的關鍵數字 | 手動 |
| `taiwan_energy_catalog.csv` | 台灣資料來源目錄（提供者、內容、格式、授權） | 手動 |
| `taiwan_timeseries.csv` | 逐年的歷史、預測與目標 | 由 `build_timeseries.py` **產生**；請勿手動編輯 |
| `taipower_plant_mapping.csv` | 台電機組名稱 → 電廠、燃料、技術、座標及其來源 | 手動 |
| `supplementary_units.csv` | 台電清單中缺少的機組（例如試運轉中），附新聞或官方來源 | 手動 |
| `plant_names_zh.csv` | 每座電廠的中文名稱及其依據 | 手動 |
| `taiwan_cost_benchmarks.csv` | 台灣成本數字（躉購費率參數、台電成本）與 PyPSA 數值的比較 | 手動 |
| `fleet/` | 模型讀取的電廠檔案 | 由 `build_custom_powerplants.py` 與 `build_future_powerplants.py` **產生** |

### 3.2 先登記來源

在 `data/sources.csv` 新增一列：

| 欄位 | 填寫內容 |
| --- | --- |
| `source_id` | 簡短、唯一、小寫並以 `_` 連接：發布單位、內容與年份，例如 `moeaea_generation_annual` |
| `short_cite` | 網站上引用此來源的方式，例如 `Energy Administration, annual generation by source` |
| `title`、`title_en` | 原始標題（中文來源寫中文）與英文翻譯 |
| `publisher` | 中英文名稱，例如 `經濟部能源署 Energy Administration` |
| `edition`、`published` | 版次或版本（例如 `114年度`、`snapshot 2026-09-24`）與發布日期 |
| `landing_url`、`file_url` | 說明此來源的頁面，以及檔案的直接連結（data.gov.tw 的頁面很適合當作 landing URL） |
| `local_file`、`sha256` | 若有提交檔案：其在 `data/` 下的路徑（例如 `official/...`）與 SHA-256（`sha256sum file`，或 `python -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" file`） |
| `accessed` | 開啟或下載的日期，格式 `YYYY-MM-DD` |
| `license` | 例如 `Government Open Data License v1`、`CC BY 4.0` |
| `origin` | `taiwan`（台灣來源）、`fork`（本專案加入的其他來源）或 `pypsa-earth`（PyPSA-Earth 自帶的資料） |
| `evidence` | 數字查核的程度（見 3.3） |
| `note` | 此來源的用途，附頁碼、表號或欄位 |

### 3.3 證據等級

| `evidence` | 意義 | 網站標籤 |
| --- | --- | --- |
| `downloaded` | 已下載官方檔案，數字由檔案中讀取 | 已下載 |
| `page_opened` | 已開啟來源頁面，數字由頁面中讀取 | 已查頁面 |
| `search_summary` | 取自搜尋結果或二手摘要；**仍待查證** | 待查證 |
| `derived` | 本專案由其他來源計算而得（在 `note` 中說明算法） | 推算 |
| `model_input`、`model_output` | 模型直接使用的資料集，或模型結果 | 模型輸入／模型輸出 |

除非你親自在來源中看到該數字，否則絕不可標示為 `downloaded` 或 `page_opened`。

### 3.4 新增資料

- **官方檔案**：存到 `data/official/`。以發布單位、內容與日期命名，小寫並以 `_` 連接，例如
  `moeaea_generation_by_source_annual.csv` 或 `taipower_units_20260924.json`。下載後不要修改；
  轉換或清理請在建置腳本中進行。在 `sources.csv` 中登記，並附上 SHA-256。
- **關鍵數字**：在 `taiwan_key_facts.csv` 新增一列，包含英文與中文指標名稱、數值、單位、年份、
  範圍、來源與證據等級。
  - 範圍很重要：請說明數字涵蓋全國，或只涵蓋台電系統。
- **時間序列**：擴充 `data/build_timeseries.py`。讀取官方檔案，再以
  `row(series, en, zh, kind, year, value, unit, scope, source_id, locator=...)` 產生資料列。
  - `kind` 為 `history`、`projection` 或 `target`。
  - `locator` 說明數值在來源中的位置（工作表、表格、欄位或頁碼）。
  - 然後重新執行該腳本。
- **電廠**：修正 `taipower_plant_mapping.csv` 或 `supplementary_units.csv`，然後重新執行
  `build_custom_powerplants.py`。
  - 座標：優先使用 OpenStreetMap 物件，寫成 `OSM w123456`、`OSM r…` 或 `OSM n…`。
  - 新電廠請在 `plant_names_zh.csv` 中加上中文名稱。
- **單位**：使用 SI 單位或來源的單位（MW、GWh、TWh、NT$/kWh、kt），並在 `unit` 欄位註明；
  同一序列內不要混用單位。

### 3.5 查證標示「待查證」的數字

1. **找到數字**：在 `data/sources.csv` 與 `taiwan_key_facts.csv` 中搜尋 `search_summary`。
2. **查核**：開啟原始文件（以官方文件為佳），找到該數字。
3. **若相符**：修改 `evidence`，在 `note`（或 `locator`）中加上頁碼或表號，並填寫 `accessed`。
   若授權允許，將檔案連同 SHA-256 提交到 `data/official/`。
4. **若不同**：修正數值，並在 pull request 中說明舊值為何、新值出自何處。

## 4. 模型設定與程式碼

- **設定**：情境與模型設定是 `config/scenarios/` 中的 YAML 疊加檔，套用在
  `config/config_tw_test2_highs.yaml` 之上。
  - 新的疊加檔請給自己的 `run.name` 或 `run.sector_name`，以免輸出覆蓋其他結果。
  - 每項設定都以註解說明，並附上來源。
- **模型程式碼**：對 PyPSA-Earth 本身的修改，請以獨立的 pull request 送到分支
  [BartonChenTW/pypsa-earth](https://github.com/BartonChenTW/pypsa-earth) 的 `taiwan` 分支。
  - 以 `Taiwan fork` 註解標記修改處，並記錄在該處的 `FORK_CHANGES.md`。
  - 對所有 PyPSA-Earth 使用者都有幫助的修正，應送到上游
    [pypsa-meets-earth/pypsa-earth](https://github.com/pypsa-meets-earth/pypsa-earth)。
- **研究程式碼**：情境沙盒（`sandbox/`）、匯出程式（`viewer/`）與資料建置腳本（`data/*.py`）
  都在本儲存庫。請確保 `python -m pytest sandbox` 通過。若沒有模型資料夾，請執行
  `python -m pytest sandbox/test_spec.py data/test_build_timeseries.py`。
- **準備執行模型**：`bash setup.sh`（見 [GETTING_STARTED.zh-TW.md](GETTING_STARTED.zh-TW.md)）。
  若修改了資料夾配置、設定檔中的相對路徑或 `model.lock`，請確認 `setup.sh` 仍可正常運作。

## 5. 網站

- **頁面**：`docs/` 是網站，由 GitHub Pages 從 `main` 分支發布。頁面文字為雙語：每個英文段落
  （`t-en`）都有對應的繁體中文段落（`t-zh`），請保持同步。
- **資料檔**：`docs/data/` 由 `viewer/export_dashboard_data.py` 產生。請勿手動編輯，改修匯出程式
  或資料本身。
- **公開**：`docs/` 中的所有內容都是公開的。

## 6. 雙語文件

`README.md`、`GETTING_STARTED.md` 與 `CONTRIBUTING.md` 各有一份繁體中文版（`*.zh-TW.md`）。
英文版為主要版本。修改其中一份時，請在同一個 pull request 中一併修改另一份，或在 pull request
中註明翻譯尚待更新。

## 問題

請開 issue（中英文皆可），或寫信到 barton.chen.energy@gmail.com。
