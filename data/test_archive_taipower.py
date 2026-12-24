"""Tests of archive_taipower.py. They use a small web server on this computer, not the internet:

    python -m pytest data/test_archive_taipower.py -q
"""
import csv
import gzip
import json
import shutil
import sys
import threading
from calendar import monthrange
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive_taipower as a  # noqa: E402

PUBLISHED = "Mon, 30 Nov 2026 12:00:41 GMT"
UNITS = [("燃煤", "台中#1"), ("燃煤", "台中#2"), ("抽蓄發電", "大觀二#1")]


def ten_minutes(months, catalog="UNIT_NET_P", table="NET_P", field="NET_P", units=UNITS, twice=None, change=None):
    """A file like Taipower's: unit after unit, all times of `months`; the day `twice` is in it two times."""
    times = []
    for month in months:
        for day in range(1, monthrange(int(month[:4]), int(month[5:]))[1] + 1):
            steps = [f"{month}-{day:02}T{h:02}:{m:02}:00" for h in range(24) for m in range(0, 60, 10)]
            times += steps * (2 if f"{month}-{day:02}" == twice else 1)
    rows = [{"FUEL_TYPE": fuel, "UNIT_NAME": unit, "DATETIME": t, field: f"{(n * 37 + i) % 500 - 9}.{i % 10}00"}
            for n, (fuel, unit) in enumerate(units) for i, t in enumerate(times)]
    for number, value in (change or {}).items():
        rows[number][field] = value
    records = {"CATALOG": catalog, "START_DATE": times[0], "END_DATE": times[-1], "UNIT_OF_MEASUREMENT": "MW",
               "INTERVAL": "10MIN", table: rows}
    return ("\ufeff" + json.dumps({"records": records}, ensure_ascii=False, separators=(",", ":"))).encode()


def flows(months, **options):
    return ten_minutes(months, "FLOW_P", "FLOW_P", "P", [("System", "中送北潮流"), ("System", "南送中潮流")], **options)


def daily(months, load="279.94"):
    lines = ["日期,尖峰負載(萬瓩),核三#1(萬瓩),太陽能發電(萬瓩)"]
    lines += [f"{m.replace('-', '')}{d:02},{load},94.60," for m in months
              for d in range(1, monthrange(int(m[:4]), int(m[5:]))[1] + 1)]
    return ("\ufeff" + "\r\n".join(lines) + "\r\n").encode()


def unit_list(when="2026-12-05T12:10:00", capacity="550.0", output="431.1"):
    unit = {"機組類型": "燃煤", "機組名稱": "台中#1", "裝置容量(MW)": capacity, "淨發電量(MW)": output,
            "淨發電量/裝置容量比(%)": "78%", "備註": "環保停機"}
    return ("\ufeff" + json.dumps({"DateTime": when, "aaData": [unit]}, ensure_ascii=False)).encode()


OVERHAULS = "\ufeff年度,能源別,機組名稱,開始日期,結束日期,備註\n2026,水力,立霧,20250701,20260731,取水發電修復工程\n".encode()


@pytest.fixture
def server(monkeypatch):
    """Taipower's server with five small files. `files[path]` is a content, a status number or a function."""
    files = {"d006010/001.json": ten_minutes(["2026-05", "2026-06"]), "d006009/001.json": flows(["2026-05", "2026-06"]),
             "d006005/001.csv": daily(["2026-10", "2026-11"]), "d006008/001.csv": OVERHAULS,
             "d006001/001.json": unit_list()}
    stop = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.headers["User-Agent"] == "open-data-archive/1.0"
            answer = files.get(self.path.lstrip("/"), 404)
            if callable(answer):
                return answer(self, stop)
            if isinstance(answer, int):
                return self.send_error(answer)
            self.reply(answer, len(answer))

        def reply(self, content, announced):
            self.send_response(200)
            self.send_header("Content-Length", str(announced))
            self.send_header("Last-Modified", PUBLISHED)
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, args=(0.02,), daemon=True).start()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setattr(a, "BASE", f"http://127.0.0.1:{httpd.server_port}/")
    monkeypatch.setattr(a, "PAUSES", (0.05,))
    monkeypatch.setattr(a, "TRY_LIMIT", 20)
    yield files
    stop.set()
    httpd.shutdown()
    httpd.server_close()


def contents(store):
    return {f.relative_to(store).as_posix(): f.read_bytes() for f in Path(store).rglob("*") if f.is_file()}


def original(content, month, table="NET_P"):
    records = json.loads(content.decode("utf-8-sig"))["records"][table]
    return [tuple(r.values()) for r in records if r["DATETIME"].startswith(month)]


def stored(store, dataset, month, version=1):
    entry = next(e for e in a.read_list(store)
                 if (e["dataset"], e["month"], e["version"]) == (dataset, month, str(version)))
    return a.read_stored(store, entry)


def test_normal_months(server, tmp_path):
    report, ok = a.update(tmp_path)
    assert ok, report
    assert "8 new, 0 changed, 0 unchanged months; 0 of 5 datasets failed" in report
    assert sorted(f for f in contents(tmp_path) if f != "files.csv") == [
        "19995/2026-10.csv.gz", "19995/2026-11.csv.gz", "35393/2026-11.csv.gz", "37326/2026-05.csv.gz",
        "37326/2026-06.csv.gz", "37331/2026-05.csv.gz", "37331/2026-06.csv.gz", "8931/2026-12.json.gz"]
    # reading back gives exactly the original values
    for month in ("2026-05", "2026-06"):
        assert a.unpack(stored(tmp_path, "37331", month)) == original(server["d006010/001.json"], month)
        assert a.unpack(stored(tmp_path, "37326", month)) == original(server["d006009/001.json"], month, "FLOW_P")
    lines = list(csv.reader(server["d006005/001.csv"].decode("utf-8-sig").splitlines()))
    assert a.from_csv(stored(tmp_path, "19995", "2026-11")) == [lines[0]] + lines[32:]
    assert stored(tmp_path, "35393", "2026-11") == OVERHAULS
    assert stored(tmp_path, "8931", "2026-12") == server["d006001/001.json"]
    # the list
    entry = next(e for e in a.read_list(tmp_path) if e["file"] == "37331/2026-05.csv.gz")
    assert entry["url"].endswith("/d006010/001.json") and entry["copy_from"] == "publisher"
    assert entry["published_utc"] == "2026-11-30T12:00:41Z" and entry["retrieved_utc"].endswith("Z")
    assert (entry["period_from"], entry["period_to"]) == ("2026-05-01T00:00:00", "2026-05-31T23:50:00")
    assert (entry["values"], entry["series"], entry["missing"]) == (str(3 * 31 * 144), "3", "0")
    assert entry["source_bytes"] == str(len(server["d006010/001.json"])) and len(entry["source_sha256"]) == 64
    assert a.check(tmp_path) == []


def test_unchanged_months_are_left_alone(server, tmp_path):
    a.update(tmp_path)
    before = contents(tmp_path)
    server["d006005/001.csv"] = server["d006005/001.csv"].replace(b"\r\n", b"\n")  # seen: both line ends occur
    server["d006001/001.json"] = unit_list(when="2026-12-20T12:10:00", output="12.0")  # same units, other output
    report, ok = a.update(tmp_path)
    assert ok and "0 new, 0 changed, 8 unchanged" in report
    assert contents(tmp_path) == before


def test_changed_month_keeps_both_versions(server, tmp_path):
    a.update(tmp_path)
    before = contents(tmp_path)
    first = server["d006010/001.json"]
    server["d006010/001.json"] = ten_minutes(["2026-05", "2026-06"], change={7: "123.4"})  # one value of May
    server["d006001/001.json"] = unit_list(capacity="600.0")
    report, ok = a.update(tmp_path)
    assert ok and "0 new, 2 changed, 6 unchanged" in report
    assert "37331: 2026-05 changed (1 of 4466 lines differ from version 1)" in report
    after = contents(tmp_path)
    assert set(after) - set(before) == {"37331/2026-05_v2.csv.gz", "8931/2026-12_v2.json.gz"}
    assert all(after[f] == before[f] for f in before if f != "files.csv")
    assert after["files.csv"].startswith(before["files.csv"])
    assert a.unpack(stored(tmp_path, "37331", "2026-05")) == original(first, "2026-05")
    assert a.unpack(stored(tmp_path, "37331", "2026-05", 2)) == original(server["d006010/001.json"], "2026-05")
    # the same file once more changes nothing; the first one again is a third version
    assert "0 changed" in a.update(tmp_path)[0]
    server["d006010/001.json"] = first
    assert "37331: 2026-05 changed" in a.update(tmp_path)[0]
    assert "37331/2026-05_v3.csv.gz" in contents(tmp_path)


def only_failure(store, server, dataset, reason):
    """One run in which only `dataset` fails: nothing is stored for it, everything for the others."""
    report, ok = a.update(store)
    assert not ok
    assert "1 of 5 datasets failed" in report
    line = next(line for line in report.splitlines() if "FAILED" in line)
    assert line.startswith(f"- {dataset}: FAILED, nothing stored: ") and reason in line, line
    assert not (store / dataset).exists()
    assert {e["dataset"] for e in a.read_list(store)} == set(a.DATASETS) - {dataset}
    assert a.check(store) == []


def test_cut_off_connection(server, tmp_path):
    whole = server["d006010/001.json"]
    server["d006010/001.json"] = lambda handler, stop: handler.reply(whole[:50_000], len(whole))
    only_failure(tmp_path, server, "37331", f"cut off: 50000 of {len(whole)} bytes arrived")


def test_cut_off_connection_is_tried_again(server, tmp_path):
    whole, tries = server["d006009/001.json"], []

    def answer(handler, stop):
        tries.append(1)
        handler.reply(whole[:1000] if len(tries) == 1 else whole, len(whole))

    server["d006009/001.json"] = answer
    assert a.update(tmp_path)[1] and len(tries) == 2


@pytest.mark.parametrize("path, dataset, content, reason", [
    ("d006010/001.json", "37331", ten_minutes(["2026-05"])[:-5000], "cut off, or not "),
    ("d006009/001.json", "37326", b"", "cut off, or not JSON"),
    ("d006009/001.json", "37326", b"<html>maintenance</html>", "cut off, or not JSON"),
    ("d006009/001.json", "37326", ten_minutes(["2026-05"]), "the usual fields are missing"),
    ("d006009/001.json", "37326", flows(["2026-05"]).replace(b'"MW"', b'"kW"'), "the description has changed"),
    ("d006009/001.json", "37326", flows(["2026-05"], change={3: "n/a"}), "a record has changed"),
    ("d006009/001.json", "37326", flows(["2026-05"]).replace(b"2026-05-31T23:50:00\",\"UNIT_OF", b"2026-06-30T23:50:00\",\"UNIT_OF"),
     "announced from 2026-05-01T00:00:00 to 2026-06-30T23:50:00"),
    ("d006005/001.csv", "19995", daily(["2026-11"])[:-10], "columns, not 4"),
    ("d006005/001.csv", "19995", daily([]), "no values in the file"),
    ("d006005/001.csv", "19995", b"<html>maintenance</html>", "not the usual table"),
    ("d006008/001.csv", "35393", "年度,能源別\n".encode("big5"), "not UTF-8 text"),
    ("d006001/001.json", "8931", b'{"DateTime":"2026-12-05T12:10:00","aaData":[]}', "no units in the file"),
], ids=["cut JSON", "empty", "web page", "other file", "other unit of measurement", "not a number", "month missing",
        "cut CSV", "header only", "web page for CSV", "other encoding", "empty unit list"])
def test_strange_content(server, tmp_path, path, dataset, content, reason):
    server[path] = content
    only_failure(tmp_path, server, dataset, reason)


def test_one_dataset_missing(server, tmp_path):
    del server["d006005/001.csv"]
    only_failure(tmp_path, server, "19995", "file not found (HTTP 404)")


def test_access_refused_is_asked_only_once(server, tmp_path):
    tries = []
    server["d006008/001.csv"] = lambda handler, stop: (tries.append(1), handler.send_error(403))
    only_failure(tmp_path, server, "35393", "access refused (HTTP 403)")
    assert len(tries) == 1


def test_no_answer(server, tmp_path, monkeypatch):
    monkeypatch.setattr(a, "SILENCE", 0.3)
    server["d006001/001.json"] = lambda handler, stop: stop.wait(10)
    only_failure(tmp_path, server, "8931", "no answer in time")


def test_trickling_server_ends_in_time(server, tmp_path, monkeypatch):
    def trickle(handler, stop):
        handler.reply(b"", 1000)
        while not stop.wait(0.1):
            handler.wfile.write(b" ")
            handler.wfile.flush()

    monkeypatch.setattr(a, "TRY_LIMIT", 1.5)
    server["d006001/001.json"] = trickle
    only_failure(tmp_path, server, "8931", "too slow")


def test_whole_run_ends_in_time(server, tmp_path, monkeypatch):
    for path in server:
        server[path] = lambda handler, stop: stop.wait(10)
    monkeypatch.setattr(a, "RUN_LIMIT", 1)
    report, ok = a.update(tmp_path)
    assert not ok and "5 of 5 datasets failed" in report
    assert contents(tmp_path) == {}


def test_file_that_looks_wrong_must_be_accepted_by_hand(server, tmp_path):
    a.update(tmp_path)
    before = contents(tmp_path)
    server["d006010/001.json"] = ten_minutes(["2026-06", "2026-07"], units=UNITS[:1])  # one unit instead of three
    server["d006009/001.json"] = flows(["2026-04", "2026-05"])                         # an older file
    server["d006005/001.csv"] = daily(["2026-10", "2026-11"]).replace(b"\r\n202611", b"\r\n\r\n", 20)
    report, ok = a.update(tmp_path)
    assert not ok and "3 of 5 datasets failed" in report
    assert "only 1 units or columns, after 3 in 2026-06" in report
    assert "the file ends with 2026-05, but 2026-06 is already stored" in report
    assert contents(tmp_path) == before
    report, ok = a.update(tmp_path, accept=("37331", "37326", "19995"))
    assert not ok and "- 37326: 2026-04 new" in report  # 19995 is really broken; accepting does not help
    assert "- 37331: 2026-06 changed" in report and "2026-07 new" in report


def test_day_twice_gaps_and_other_orders_survive():
    twice = original(ten_minutes(["2026-07"], twice="2026-07-01"), "2026-07")
    gap = twice[:200] + twice[230:5000] + twice[5003:]
    by_time = sorted(twice, key=lambda r: r[2])
    empty = [(*r[:3], "") if n == 9 else r for n, r in enumerate(twice)]
    for records in (twice, gap, by_time, empty):
        assert a.unpack(a.pack(records, "NET_P")) == records
    assert a.pack(gap, "NET_P").startswith("FUEL_TYPE,燃煤".encode())          # still a table
    assert a.pack(by_time, "NET_P").startswith(b"FUEL_TYPE,UNIT_NAME,DATETIME")  # one line per value


def raw_folder(folder, dataset, content, copy_from, note=""):
    (folder / "x").mkdir(parents=True)
    (folder / "x/001").write_bytes(content)
    with open(folder / "raw_files.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow("dataset,file,copy_from,url,retrieved_utc,last_modified,bytes,sha256,note".split(","))
        w.writerow([dataset, "x/001", copy_from, "https://example.org/x", "2026-12-24", "", len(content),
                    a.hashlib.sha256(content).hexdigest(), note])
    return folder


def test_cut_off_copy_from_the_internet_archive(server, tmp_path):
    whole = flows(["2026-05", "2026-06"], twice="2026-05-01")
    raw = raw_folder(tmp_path / "raw", "37326", whole[:-3000], "Internet Archive", "Cut off at 5 MiB")
    store = tmp_path / "store"
    a.add(store, raw)
    a.add(store, raw)  # a second time adds nothing
    entries = a.read_list(store)
    assert [e["file"] for e in entries] == ["37326/2026-05_internet-archive.csv.gz", "37326/2026-06_internet-archive.csv.gz"]
    assert entries[0]["note"] == "Cut off at 5 MiB; in the file twice: 2026-05-01"
    assert {(e["copy_from"], e["missing"], e["published_utc"]) for e in entries} == {("Internet Archive", "", "")}
    june, saved = original(whole, "2026-06", "FLOW_P"), a.unpack(stored(store, "37326", "2026-06"))
    assert 0 < len(june) - len(saved) < 50 and saved == june[:len(saved)]
    # the publisher's own file is a second version, not a replacement
    server["d006009/001.json"] = whole
    a.update(store)
    assert "37326/2026-06_v2.csv.gz" in contents(store)


def test_cut_off_file_from_the_publisher_is_refused(tmp_path):
    raw = raw_folder(tmp_path / "raw", "37326", flows(["2026-05"])[:-3000], "publisher", "Cut off at 5 MiB")
    with pytest.raises(a.Strange):
        a.add(tmp_path / "store", raw)


def test_damaged_or_unlisted_files_are_reported(server, tmp_path):
    a.update(tmp_path)
    good = shutil.copytree(tmp_path, tmp_path.parent / f"{tmp_path.name}_good")
    path = tmp_path / "37331/2026-05.csv.gz"
    damaged = gzip.compress(b"something else")
    path.write_bytes(damaged)
    (tmp_path / "37331/2026-04.csv.gz").write_bytes(b"")
    assert a.check(tmp_path) == ["stored file is damaged: 37331/2026-05.csv.gz", "not in the list: 37331/2026-04.csv.gz"]
    report, ok = a.update(tmp_path)
    assert not ok and "37331: FAILED, nothing stored: OSError: stored file is damaged" in report
    assert path.read_bytes() == damaged  # reported, not repaired silently
    # a problem with one month leaves no file of another month behind
    server["d006010/001.json"] = ten_minutes(["2026-05", "2026-06"], change={7: "1.0", 9000: "1.0"})
    shutil.copy(good / "37331/2026-05.csv.gz", path)
    (tmp_path / "37331/2026-06.csv.gz").write_bytes(damaged)
    assert "37331: FAILED, nothing stored" in a.update(tmp_path)[0]
    assert not list(tmp_path.glob("37331/*_v2*"))
    # a file that is there but not in the list is never overwritten
    (good / "files.csv").write_text("", encoding="utf-8")
    before = contents(good)
    assert "5 of 5 datasets failed" in a.update(good)[0]
    assert contents(good) == before
