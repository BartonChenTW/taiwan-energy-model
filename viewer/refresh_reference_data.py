"""Refresh the parts of docs/data/ that do not depend on model results.

Use this after changing figures, sources or notes in data/, on a computer without the model folder:

    python viewer/refresh_reference_data.py

It calls the exporters' own functions and constants and replaces only the blocks made from them
(key figures, time series, source records, reported mix, grid statistics, resource surveys).
Everything computed from model results stays as it is, and so does its "generated" date. The full
export (viewer/export_dashboard_data.py, in reach of the model folder) writes the same blocks.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import export_dashboard_data as dash  # noqa: E402
import export_grid_data as grid  # noqa: E402
import export_model_data as model  # noqa: E402
import export_weather_re_data as weather  # noqa: E402
from paths import MODEL_DIR, ROOT  # noqa: E402

OUT = ROOT / "docs" / "data"
INDENTED = {"indent": 1}
COMPACT = {"ensure_ascii": False, "separators": (",", ":")}


def refresh(name, style, blocks):
    """Replace blocks of docs/data/<name>; blocks is a function of the present content."""
    path = OUT / name
    old = path.read_text(encoding="utf-8")
    data = json.loads(old)
    assert json.dumps(data, **style) == old, f"{name}: written in another style than its exporter uses"
    new_blocks = blocks(data)
    unknown = set(new_blocks) - set(data)
    assert not unknown, f"{name}: blocks {unknown} are not in the file"
    changed = [k for k, v in new_blocks.items() if json.dumps(v, **style) != json.dumps(data[k], **style)]
    data.update(new_blocks)
    if changed:
        path.write_text(json.dumps(data, **style), encoding="utf-8")
    print(f"{name}: {', '.join(changed) if changed else 'unchanged'}")


def main():
    dash.export_catalog(MODEL_DIR, OUT)
    refresh("comparison.json", INDENTED, lambda d: {"actual_mix": dash.build_actual_mix()})
    refresh("sector_pathway.json", INDENTED, lambda d: {"sources": dash.pathway_sources()})
    refresh("model_data.json", COMPACT, lambda d: {"sources": model.export_sources(MODEL_DIR)})
    refresh("grid_data.json", COMPACT, lambda d: {
        "official_grid": grid.OFFICIAL_GRID_STATS, "resilience_plan": grid.RESILIENCE_PLAN,
        "fuel_ports_and_stocks": grid.FUEL_PORTS_AND_STOCKS, "sources": grid.load_grid_sources()})
    refresh("weather_re_data.json", COMPACT, lambda d: {
        "taiwan_local": weather.build_taiwan_local_benchmarks(d["potential"]), "sources": weather.load_weather_re_sources()})


if __name__ == "__main__":
    main()
