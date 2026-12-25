# Taipower open data, saved month by month

Taipower replaces these files, so older months disappear. This archive keeps them.

| Folder | Dataset | One file per month holds |
|---|---|---|
| `37331/` | [Output per unit, every 10 minutes](https://data.gov.tw/dataset/37331), MW net | a table: one line per time, one column per unit |
| `37326/` | [Flows between regions, every 10 minutes](https://data.gov.tw/dataset/37326), MW | a table: one line per time, one column per flow |
| `19995/` | [Daily supply and demand](https://data.gov.tw/dataset/19995) | the header and the days of the month |
| `35393/` | [Planned overhauls, this year and next](https://data.gov.tw/dataset/35393) | the whole file, under the month in which Taipower replaced it |
| `8931/` | [Unit list with capacity and present output](https://data.gov.tw/dataset/8931) | the whole file at one moment of the month |

**`files.csv` is the list of all files**: address, time of the download, date of the publisher, size and SHA-256 of
the original (`source_...`) and of the stored file, period, number of values and of units or columns (`series`), and notes.

## Read a month

```python
import pandas as pd
url = "https://raw.githubusercontent.com/BartonChenTW/taiwan-energy-model/taipower-data/37331/2026-05.csv.gz"
output = pd.read_csv(url, header=[0, 1], index_col=0, parse_dates=True)   # columns: fuel type, unit
```

The daily file needs no options: `pd.read_csv(".../19995/2026-05.csv.gz")`. A 10-minute file whose third column is
`DATETIME` has one line per value instead; this is used if a table cannot hold the original exactly.

## Good to know

- **Values are unchanged**, including the publisher's errors. Times are Taiwan time (UTC+8).
- **A day can be in a file twice**, for example 1 July 2026. `note` in the list names such days.
- **Versions:** if Taipower changes a stored month, the new version is `2026-05_v2.csv.gz` and the old one stays.
  The highest version is the latest.
- **`_internet-archive`** in a file name: a copy from the Internet Archive, not from Taipower directly. Some of these
  copies are cut off, and `missing` is then empty. In `37331/`, they hold only 4 or 5 of about 150 units.
- **Daily file, 2025 and 2026 only:** peak and reserve are in 0.1 GW, although the header says 10 MW (萬瓩), and
  from the column 氣渦輪 on, the values stand one column too far to the left.

## Licence

Data: Taiwan Power Company (台灣電力公司), Government Open Data License, version 1
(<https://data.gov.tw/license>). The files are written by `data/archive_taipower.py` on the branch `main`.
Never change or delete a file here; the check in the workflow refuses it.
