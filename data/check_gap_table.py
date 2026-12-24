"""Check data/model_gap_table.csv: complete, both languages in step, a source for every number.

Run in this folder: python data/check_gap_table.py  (exit code 1 on errors; standard library only)

Each line of the `evidence` column is "value | source | text in the source". Sources:
  path:line          the text must be on that line
  path.json#a.b.0    the text must be the value at that JSON path ("sum" adds up a list)
  path.csv#column?key=value&key=value   the text must be the value in that column of the one matching row
  derived            the text is a calculation that must give the value
  *.pdf p.N, https   listed, but not opened by this script (check by hand)
Line numbers move when a source file changes; the error then names the entry to update.
"""

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "data" / "model_gap_table.csv"
STATUS = {"Closed": "已補上", "Partly closed": "部分補上", "Open": "未補上"}
EFFECT = {"high": "高", "medium": "中", "low": "低"}
MAY_BE_EMPTY = {"next_step_en", "next_step_zh"}
TEXT = ["pypsa_default", "open_data", "setup_base", "setup_draft2050", "gap", "effect_reason", "next_step"]
NUMBER = re.compile(r"(?<![A-Za-z_\d.])\d+(?:,\d{3})*(?:\.\d+)?(?![A-Za-z_\d])")


def number(text):
    return float(text.replace(",", ""))


def numbers(text):
    """Numbers in a cell, without setting names in backticks, dates and plain years."""
    text = re.sub(r"`[^`]*`|\d{4}-\d\d-\d\d|\bv\d+(\.\d+)*", " ", text)
    return [n for n in NUMBER.findall(text.replace("NT$", " "))
            if not re.fullmatch(r"(19[89]|20[0-5])\d", n)]


def same(value, source):
    """True if `source`, in any unit step of 100 or 1000, rounds to `value`."""
    decimals = len(value.partition(".")[2])
    return any(abs(source * f - number(value)) <= 0.5 * 10**-decimals + 1e-9
               for f in (1, 1e-3, 1e3, 100, 1e-2, 1e-6))


def check_entry(value, source, text):
    """Return (kind, problem) for one evidence entry."""
    if source == "derived":
        if not re.fullmatch(r"[\d.+\-*/() ]+", text):
            return "derived", "not a plain calculation"
        result = eval(text)  # digits and + - * / ( ) only, checked above
        decimals = len(value.partition(".")[2])
        ok = abs(result - number(value)) <= 0.5 * 10**-decimals + 1e-9
        return "derived", None if ok else f"gives {result:.4f}"
    if source.startswith("https://") or re.search(r"\.pdf p\.\d+$", source):
        if not source.startswith("https://") and not (ROOT / source.rsplit(" p.", 1)[0]).exists():
            return "manual", "file not found"
        return "manual", None
    if ".csv#" in source:
        name, _, path = source.partition("#")
        column, _, keys = path.partition("?")
        keys = dict(k.split("=", 1) for k in keys.split("&"))
        with (ROOT / name).open(encoding="utf-8-sig", newline="") as fh:
            hits = [r for r in csv.DictReader(fh) if all(r.get(k) == v for k, v in keys.items())]
        if len(hits) != 1 or column not in hits[0]:
            return "file", f"{len(hits)} rows match"
        if hits[0][column] != text:
            return "file", f"file has {hits[0][column]}"
    elif "#" in source:
        name, path = source.split("#")
        found = json.loads((ROOT / name).read_text(encoding="utf-8"))
        try:
            for key in path.split("."):
                if key == "sum":
                    found = float(sum(found))
                else:
                    found = found[int(key)] if isinstance(found, list) else found[key]
        except (KeyError, IndexError, ValueError):
            return "file", "JSON path not found"
        if str(found) != text:
            return "file", f"file has {found}"
    else:
        name, _, line = source.rpartition(":")
        lines = (ROOT / name).read_text(encoding="utf-8-sig").splitlines()
        if not line.isdigit() or int(line) > len(lines) or text not in lines[int(line) - 1]:
            return "file", "text not on that line"
    if value != "text" and re.fullmatch(r"-?[\d,.]+%?", text) and not same(value, abs(number(text.rstrip("%")))):
        return "file", "value and source differ"
    return "file", None


def main():
    errors, kinds = [], Counter()
    with TABLE.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        errors.append("duplicate id")
    for r in rows:
        rid = r["id"]
        for col, cell in r.items():
            if not (cell or "").strip() and col not in MAY_BE_EMPTY:
                errors.append(f"{rid}: {col} is empty")
        if STATUS.get(r["status_en"]) != r["status_zh"]:
            errors.append(f"{rid}: status {r['status_en']} / {r['status_zh']}")
        if EFFECT.get(r["effect_en"]) != r["effect_zh"]:
            errors.append(f"{rid}: effect {r['effect_en']} / {r['effect_zh']}")
        if not re.search(r"OGDL|licen[cs]e|none found", r["open_data_en"], re.I):
            errors.append(f"{rid}: no licence in open_data_en")
        entries = [[p.strip() for p in line.split(" | ")] for line in r["evidence"].splitlines()]
        covered = {number(e[0]) for e in entries if e[0] != "text"}
        for col in TEXT:
            en, zh = numbers(r[col + "_en"]), numbers(r[col + "_zh"])
            if Counter(map(number, en)) != Counter(map(number, zh)):
                errors.append(f"{rid}: {col} numbers differ: en {en} / zh {zh}")
            errors += [f"{rid}: {col} {n} has no evidence" for n in en if number(n) not in covered]
        for e in entries:
            if len(e) != 3:
                errors.append(f"{rid}: evidence entry not in three parts: {e}")
                continue
            kind, problem = check_entry(*e)
            kinds[kind] += 1
            if problem:
                errors.append(f"{rid}: evidence {' | '.join(e)}: {problem}")
    for e in errors:
        print("ERROR", e)
    print(f"{len(rows)} rows, {sum(kinds.values())} evidence entries: {kinds['file']} found in project files, "
          f"{kinds['derived']} recalculated, {kinds['manual']} to check by hand (PDF, web); {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
