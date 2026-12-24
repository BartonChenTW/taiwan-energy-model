"""Save Taipower's open data month by month, before Taipower replaces it.

    python data/archive_taipower.py update --store DIR            # download, check, save what is new
    python data/archive_taipower.py add --store DIR --raw DIR     # add files that were saved earlier
    python data/archive_taipower.py check --store DIR             # compare the stored files with the list

The store is a plain folder: one gzip file per dataset and calendar month, and `files.csv`, the list of
them. This script does not know where the folder is kept; .github/workflows/archive-taipower.yml does.

- A stored file is never changed or deleted, and the list only grows. If the publisher changes a stored
  month, the new version is saved next to the old one (`2026-07_v2.csv.gz`).
- A download that is cut off, empty or strange stores nothing for that dataset. The other datasets are
  still saved, and the program ends with exit code 1.
- The 10-minute files become a table with one line per time and one column per unit. Every table is
  turned back and compared with the original before it is saved.

`update` prints progress to stderr and a report to stdout. Needs only Python (3.10 or newer), no packages.
"""
import argparse
import csv
import gzip
import hashlib
import io
import itertools
import json
import queue
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from calendar import monthrange
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from pathlib import Path
from typing import Callable

BASE = "https://service.taipower.com.tw/data/opendata/apply/file/"
CLIENT = "open-data-archive/1.0"
RUN_LIMIT = 45 * 60    # seconds for all downloads together
TRY_LIMIT = 5 * 60     # seconds for one try of one file, plus the time for its announced size at MIN_SPEED
MIN_SPEED = 200_000    # bytes per second; gives the 196 MB file 21 minutes
# From GitHub, 7 of 18 connections got no answer in the tests of 24 December 2026; the others answered within 1 s.
SILENCE = 30           # seconds without any answer
PAUSES = (10, 60, 180, 300)  # seconds before the 2nd to 5th try

LIST = "files.csv"
COLUMNS = ["dataset", "month", "version", "file", "copy_from", "url", "retrieved_utc", "published_utc",
           "source_bytes", "source_sha256", "period_from", "period_to", "values", "series", "missing",
           "bytes", "sha256", "note"]
PUBLISHER, INTERNET_ARCHIVE = "publisher", "Internet Archive"

# Python 3.13 also asks for a field (Subject Key Identifier) that a certificate of Taipower does not have.
# Only this extra format check is switched off: the certificate and the host name are still checked.
CONTEXT = ssl.create_default_context()
CONTEXT.verify_flags &= ~ssl.VERIFY_X509_STRICT


class Strange(Exception):
    """The content is not what we expect, so nothing is stored for this dataset."""


class CutOff(Exception):
    """The connection ended before the announced size had arrived."""


class TooSlow(Exception):
    """A download was stopped because its time was up."""


# ---------- download (after pipeline/fetch.py in BartonChenTW/Swiss-energy-system-data) ----------

def receive(url: str, parts: queue.Queue) -> None:
    """Request `url` and put into `parts`: the response headers, the content in pieces, then None; or the error.

    Runs in its own thread, because a timeout only limits the wait for the next bytes: a server that sends
    a few now and then could hold the program for hours. download() can leave this thread behind.
    """
    try:
        request = urllib.request.Request(url, headers={"User-Agent": CLIENT})
        with urllib.request.urlopen(request, timeout=SILENCE, context=CONTEXT) as answer:
            parts.put(answer.headers)
            while chunk := answer.read1(1 << 16):
                parts.put(chunk)
        parts.put(None)
    except BaseException as e:
        parts.put(e)


def download(url: str, end: float) -> tuple[bytes, dict]:
    """GET `url`; its content, and a record of the download. Stops when the clock reaches `end`."""
    start = time.monotonic()
    stop = min(start + TRY_LIMIT, end)
    parts = queue.Queue(maxsize=64)
    threading.Thread(target=receive, args=(url, parts), daemon=True).start()
    content = bytearray()

    def next_part():
        while (left := stop - time.monotonic()) > 0:
            try:
                part = parts.get(timeout=min(left, 1))  # not longer, so that Ctrl+C works on Windows
            except queue.Empty:
                continue
            if isinstance(part, BaseException):
                raise part
            return part
        raise TooSlow(f"too slow: {len(content) / 1e6:.1f} MB in {time.monotonic() - start:.0f} s")

    headers = next_part()
    size = int(headers.get("Content-Length") or 0)
    stop = min(stop + size / MIN_SPEED, end)
    while (chunk := next_part()) is not None:
        content += chunk
    if size and len(content) != size:
        raise CutOff(f"cut off: {len(content)} of {size} bytes arrived")
    modified = headers.get("Last-Modified")
    print(f"  {len(content) / 1e6:.3f} MB in {time.monotonic() - start:.1f} s", file=sys.stderr, flush=True)
    return bytes(content), {
        "copy_from": PUBLISHER, "url": url, "retrieved_utc": utc(datetime.now(timezone.utc)),
        "published_utc": utc(parsedate_to_datetime(modified)) if modified else "", "note": "",
        "source_bytes": len(content), "source_sha256": hashlib.sha256(content).hexdigest()}


def is_temporary(e: Exception) -> bool:
    """Whether the same request may work a little later: no answer, a lost connection, or HTTP 5xx."""
    if isinstance(e, urllib.error.HTTPError):
        return e.code >= 500
    if isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
        return False
    return isinstance(e, (OSError, HTTPException, CutOff))


def download_with_retries(url: str, end: float) -> tuple[bytes, dict]:
    """download(), tried again after each of PAUSES if the failure looks temporary."""
    for pause in (*PAUSES, None):
        try:
            return download(url, end)
        except Exception as e:
            if pause is None or not is_temporary(e) or time.monotonic() + pause >= end:
                raise
            print(f"  {explain(e)}; trying again in {pause} s", file=sys.stderr, flush=True)
            time.sleep(pause)


def explain(e: Exception) -> str:
    """The reason for a failure in plain words."""
    if isinstance(e, (Strange, CutOff, TooSlow)):
        return str(e)
    if isinstance(e, urllib.error.HTTPError):
        reasons = {403: "access refused", 404: "file not found"}
        return reasons.get(e.code, "server error" if e.code >= 500 else "request refused") + f" (HTTP {e.code})"
    if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
        return "no answer in time"
    return f"{type(e).__name__}: {e}"


def utc(when: datetime) -> str:
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- from a downloaded file to months ----------

@dataclass
class Month:
    """What one downloaded file says about one calendar month."""
    data: bytes        # what is stored, before gzip
    period_from: str
    period_to: str
    values: int        # units x times, days, or lines of a list
    series: int        # units, flows, columns, or lines of a list
    missing: int | str = ""  # values that are not in the file; empty if not known
    note: str = ""


def decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise Strange("cut off, or not UTF-8 text") from e


def parse_json(content: bytes, cut_off: bool = False):
    """The JSON in `content`; of a copy known to be cut off, all complete records before the cut."""
    try:
        if cut_off:
            text = content.decode("utf-8-sig", errors="ignore")
            return json.loads(text[:text.rindex("},{")] + "}]}}")
        return json.loads(decode(content))
    except ValueError as e:
        raise Strange(f"cut off, or not JSON ({content[:40]!r}...)") from e


def is_number(value) -> bool:
    try:
        return value == "" or float(value) is not None
    except (TypeError, ValueError):
        return False


def to_csv(rows) -> bytes:
    text = io.StringIO()
    csv.writer(text, lineterminator="\n").writerows(rows)
    return text.getvalue().encode("utf-8")


def from_csv(data: bytes) -> list[list[str]]:
    return [row for row in csv.reader(io.StringIO(data.decode("utf-8"))) if row]


def pack(records: list[tuple], field: str) -> bytes:
    """A table with one line per time and one column per unit, for records (fuel type, unit, time, value).

    If the table cannot be turned back exactly, the result has one line per record instead.
    """
    units = {}
    for fuel, unit, when, value in records:
        units.setdefault((fuel, unit), []).append((when, value))
    times = [when for when, _ in max(units.values(), key=len)]  # may contain a day twice
    columns = []
    for values in units.values():
        rest = iter(values)
        when, value = next(rest)
        column = []
        for t in times:
            column.append(value if t == when else "")
            if t == when:
                when, value = next(rest, (None, None))
        columns.append(column)
    table = to_csv([["FUEL_TYPE", *(fuel for fuel, _ in units)], ["UNIT_NAME", *(unit for _, unit in units)],
                    *zip(times, *columns)])
    if unpack(table) == records:
        return table
    return to_csv([("FUEL_TYPE", "UNIT_NAME", "DATETIME", field), *records])


def unpack(data: bytes) -> list[tuple]:
    """The records (fuel type, unit, time, value) in a stored 10-minute file, in the order of the original."""
    rows = from_csv(data)
    if rows[1][0] != "UNIT_NAME":  # one line per record
        return [tuple(row) for row in rows[1:]]
    times = [row[0] for row in rows[2:]]
    columns = zip(*(row[1:] for row in rows))
    return [(fuel, unit, when, value) for fuel, unit, *values in columns
            for when, value in zip(times, values) if value != ""]


def split_ten_minutes(content: bytes, record: dict, catalog: str, table: str, field: str) -> dict[str, Month]:
    cut_off = record["copy_from"] == INTERNET_ARCHIVE and content[-1:] != b"}"
    try:
        head = dict(parse_json(content, cut_off)["records"])
        rows, start, end = head.pop(table), head.pop("START_DATE"), head.pop("END_DATE")
    except (KeyError, TypeError, ValueError) as e:
        raise Strange("the usual fields are missing") from e
    if head != {"CATALOG": catalog, "UNIT_OF_MEASUREMENT": "MW", "INTERVAL": "10MIN"}:
        raise Strange(f"the description has changed: {head}")
    if not rows:
        raise Strange("no values in the file")
    keys = ["FUEL_TYPE", "UNIT_NAME", "DATETIME", field]
    months = {}
    for row in rows:
        if list(row) != keys or not is_number(row[field]):
            raise Strange(f"a record has changed: {row}")
        months.setdefault(row["DATETIME"][:7], []).append(tuple(row.values()))
    announced = {start[:7], end[:7]}
    if not cut_off and (announced - set(months) or min(months) < start[:7] or max(months) > end[:7]):
        raise Strange(f"announced from {start} to {end}, but it contains {', '.join(sorted(months))}")

    result = {}
    for month, records in months.items():
        year, number = int(month[:4]), int(month[5:])
        expected = {f"{month}-{day:02}T{hour:02}:{minute:02}:00" for day in range(1, monthrange(year, number)[1] + 1)
                    for hour in range(24) for minute in range(0, 60, 10)}
        times = {r[2] for r in records}
        if times - expected:
            raise Strange(f"times that are not on a 10-minute step: {sorted(times - expected)[:3]}")
        found = Counter(r[:3] for r in records)
        units = {r[:2] for r in records}
        twice = sorted({when[:10] for (_, _, when), n in found.items() if n > 1})
        result[month] = Month(pack(records, field), min(times), max(times), len(records), len(units),
                              "" if cut_off else len(units) * len(expected) - len(found),
                              f"in the file twice: {', '.join(twice)}" if twice else "")
    return result


def read_table(content: bytes, first: str) -> list[list[str]]:
    """The lines of a CSV file whose header starts with `first`; all must have the same number of columns."""
    rows = [row for row in csv.reader(io.StringIO(decode(content))) if row]
    if not rows or rows[0][0] != first:
        raise Strange(f"not the usual table ({content[:40]!r}...)")
    if len(rows) == 1:
        raise Strange("no values in the file")
    for number, row in enumerate(rows, start=1):
        if len(row) != len(rows[0]):
            raise Strange(f"line {number} has {len(row)} columns, not {len(rows[0])}")
    return rows


def split_daily(content: bytes, record: dict) -> dict[str, Month]:
    header, *rows = read_table(content, "日期")
    months = {}
    for row in rows:
        try:
            day = datetime.strptime(row[0], "%Y%m%d")
        except ValueError as e:
            raise Strange(f"not a date: {row[0]}") from e
        if not all(map(is_number, row)):
            raise Strange(f"not a number on {row[0]}")
        months.setdefault(f"{day:%Y-%m}", []).append(row)
    return {month: Month(to_csv([header, *lines]), min(r[0] for r in lines), max(r[0] for r in lines), len(lines),
                         len(header) - 1, monthrange(int(month[:4]), int(month[5:]))[1] - len({r[0] for r in lines}))
            for month, lines in months.items()}


def split_overhauls(content: bytes, record: dict) -> dict[str, Month]:
    """A list without a date of its own: stored under the month in which the publisher replaced it."""
    _, *rows = read_table(content, "年度")
    years = sorted(row[0] for row in rows)
    month = (record["published_utc"] or record["retrieved_utc"])[:7]
    return {month: Month(content, years[0], years[-1], len(rows), len(rows))}


def unit_capacities(content: bytes) -> list[tuple]:
    try:
        return sorted((r["機組類型"], r["機組名稱"], r["裝置容量(MW)"]) for r in parse_json(content)["aaData"])
    except (KeyError, TypeError) as e:
        raise Strange("the usual fields are missing") from e


def split_units(content: bytes, record: dict) -> dict[str, Month]:
    """The output of this very moment. One copy per month is kept, and another if units or capacities change."""
    units = unit_capacities(content)
    if not units:
        raise Strange("no units in the file")
    when = str(parse_json(content).get("DateTime"))
    try:
        month = f"{datetime.fromisoformat(when):%Y-%m}"
    except ValueError as e:
        raise Strange(f"not a time: {when}") from e
    return {month: Month(content, when, when, len(units), len(units))}


@dataclass
class Dataset:
    path: str
    split: Callable[[bytes, dict], dict[str, Month]]
    ending: str = ".csv"
    content: Callable[[bytes], object] = bytes  # two versions of a month with the same content count as unchanged


# The largest file comes last, so that the others are safe if the time runs out.
DATASETS = {
    "35393": Dataset("d006008/001.csv", split_overhauls),
    "8931": Dataset("d006001/001.json", split_units, ".json", unit_capacities),
    "19995": Dataset("d006005/001.csv", split_daily),
    "37326": Dataset("d006009/001.json", lambda c, r: split_ten_minutes(c, r, "FLOW_P", "FLOW_P", "P")),
    "37331": Dataset("d006010/001.json", lambda c, r: split_ten_minutes(c, r, "UNIT_NET_P", "NET_P", "NET_P")),
}


# ---------- the store ----------

def read_list(store: Path) -> list[dict]:
    if not (store / LIST).exists():
        return []
    with open(store / LIST, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read_stored(store: Path, entry: dict) -> bytes:
    """The content of a stored file, after checking it against the list."""
    packed = (store / entry["file"]).read_bytes()
    if hashlib.sha256(packed).hexdigest() != entry["sha256"]:
        raise OSError(f"stored file is damaged: {entry['file']}")
    return gzip.decompress(packed)


def implausible(dataset: str, months: dict[str, Month], stored: list[dict]) -> str:
    """Why a complete file still looks wrong, or "". The user can accept such a file by hand (`--accept`)."""
    for month, m in months.items():
        if dataset in ("37331", "37326") and m.missing > 0.05 * (m.values + m.missing):
            return f"{m.missing} values of {month} are missing"
    stored = [e for e in stored if e["dataset"] == dataset and e["copy_from"] == PUBLISHER]
    if not stored:
        return ""
    latest = {e["month"]: e for e in stored}  # the list is in the order of saving
    newest = max(latest)
    if max(months) < newest:
        return f"the file ends with {max(months)}, but {newest} is already stored"
    if months[max(months)].series < 0.5 * int(latest[newest]["series"]):
        return f"only {months[max(months)].series} units or columns, after {latest[newest]['series']} in {newest}"
    for month in set(months) & set(latest):
        if months[month].values < 0.9 * int(latest[month]["values"]):
            return f"only {months[month].values} values for {month}, after {latest[month]['values']}"
    return ""


def save(store: Path, dataset: str, months: dict[str, Month], record: dict) -> list[tuple[str, str, str]]:
    """Store what is new. Returns (month, "new" | "changed" | "unchanged", explanation) for each month."""
    result, new = [], []
    stored = read_list(store)
    same = DATASETS[dataset].content
    for month, m in sorted(months.items()):
        versions = [e for e in stored if e["dataset"] == dataset and e["month"] == month]
        if versions:
            old = read_stored(store, versions[-1])
            if same(old) == same(m.data):
                result.append((month, "unchanged", ""))
                continue
            pairs = list(itertools.zip_longest(old.splitlines(), m.data.splitlines()))
            changes = f"{sum(a != b for a, b in pairs)} of {len(pairs)} lines differ from version {len(versions)}"
        version = len(versions) + 1
        name = (f"{dataset}/{month}" + (f"_v{version}" if versions else "")
                + ("_internet-archive" if record["copy_from"] == INTERNET_ARCHIVE else "")
                + DATASETS[dataset].ending + ".gz")
        packed = gzip.compress(m.data, 9, mtime=0)
        if gzip.decompress(packed) != m.data or (store / name).exists():
            raise OSError(f"{name} cannot be read back, or is there without being in the list")
        entry = {**record, "dataset": dataset, "month": month, "version": version, "file": name,
                 "period_from": m.period_from, "period_to": m.period_to, "values": m.values, "series": m.series,
                 "missing": m.missing, "bytes": len(packed), "sha256": hashlib.sha256(packed).hexdigest(),
                 "note": "; ".join(filter(None, [record["note"], m.note, changes if versions else ""]))}
        new.append((entry, packed))
        result.append((month, "changed", changes) if versions else (month, "new", ""))
    if new:  # written only now, so that a problem with one month leaves nothing behind
        (store / dataset).mkdir(parents=True, exist_ok=True)
        for entry, packed in new:
            with open(store / entry["file"], "xb") as f:  # x: never overwrites
                f.write(packed)
        is_new = not (store / LIST).exists()
        with open(store / LIST, "a", encoding="utf-8", newline="") as f:  # a: earlier lines stay as they are
            writer = csv.DictWriter(f, COLUMNS, lineterminator="\n")
            if is_new:
                writer.writeheader()
            writer.writerows(entry for entry, _ in new)
    return result


# ---------- commands ----------

def update(store: Path, accept: tuple = ()) -> tuple[str, bool]:
    """Download all datasets and store what is new. Returns the report, and whether everything worked."""
    end = time.monotonic() + RUN_LIMIT
    lines, count = [], Counter()
    for dataset, d in DATASETS.items():
        print(f"[{dataset}] {BASE + d.path}", file=sys.stderr, flush=True)
        try:
            content, record = download_with_retries(BASE + d.path, end)
            months = d.split(content, record)
            if dataset not in accept and (reason := implausible(dataset, months, read_list(store))):
                raise Strange(f"looks wrong: {reason}. If it is right, start the run by hand and accept {dataset}")
            result = save(store, dataset, months, record)
        except Exception as e:  # whatever it is, the other datasets are still saved
            count["failed"] += 1
            lines.append(f"- {dataset}: FAILED, nothing stored: {explain(e)}")
            continue
        count.update(status for _, status, _ in result)
        news = [f"{month} {status}" + (f" ({text})" if text else "") for month, status, text in result
                if status != "unchanged"]
        lines.append(f"- {dataset}: " + (", ".join(news) or "nothing new"))
    title = (f"Taipower archive {datetime.now(timezone.utc):%Y-%m-%d}: {count['new']} new, {count['changed']} changed, "
             f"{count['unchanged']} unchanged months; {count['failed']} of {len(DATASETS)} datasets failed")
    return "\n".join([title, "", *lines]), not count["failed"]


def add(store: Path, raw: Path) -> None:
    """Store files that were saved earlier and are described in `raw`/raw_files.csv."""
    with open(raw / "raw_files.csv", encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["dataset"] in DATASETS]
    for r in rows:
        if any(e["source_sha256"] == r["sha256"] for e in read_list(store)):
            print(f"{r['file']}: already stored")
            continue
        content = (raw / r["file"]).read_bytes()
        if hashlib.sha256(content).hexdigest() != r["sha256"]:
            sys.exit(f"{r['file']} does not match its SHA-256 in raw_files.csv")
        modified = r["last_modified"]
        record = {"copy_from": r["copy_from"], "url": r["url"], "retrieved_utc": r["retrieved_utc"],
                  "published_utc": utc(parsedate_to_datetime(modified)) if modified else "",
                  "source_bytes": len(content), "source_sha256": r["sha256"],
                  "note": r["note"] if r["note"].startswith("Cut off") else ""}
        result = save(store, r["dataset"], DATASETS[r["dataset"]].split(content, record), record)
        print(f"{r['file']}: " + ", ".join(f"{month} {status}" for month, status, _ in result))


def check(store: Path) -> list[str]:
    """Every difference between the stored files and the list."""
    errors = []
    entries = read_list(store)
    for e in entries:
        try:
            read_stored(store, e)
        except (OSError, EOFError) as error:
            errors.append(str(error))
    listed = {e["file"] for e in entries}
    files = {f.relative_to(store).as_posix() for f in store.glob("*/*.gz")}
    return errors + [f"not in the list: {name}" for name in sorted(files - listed)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["update", "add", "check"])
    parser.add_argument("--store", type=Path, required=True, help="the folder with the stored months")
    parser.add_argument("--raw", type=Path, help="add: the folder with raw_files.csv and the files it names")
    parser.add_argument("--accept", default="", help="update: datasets to store although they look wrong, e.g. 37331")
    args = parser.parse_args()
    if args.command == "update":
        report, ok = update(args.store, tuple(args.accept.replace(",", " ").split()))
        print(report)
        sys.exit(0 if ok else 1)
    if args.command == "add":
        if not args.raw:
            parser.error("add needs --raw")
        add(args.store, args.raw)
    if errors := check(args.store):
        sys.exit("\n".join(errors))
    print(f"{len(read_list(args.store))} stored files match the list")


if __name__ == "__main__":
    main()
