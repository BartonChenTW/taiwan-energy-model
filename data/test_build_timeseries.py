"""
build_timeseries.py must stop, not drop rows, when the model folder is missing.

    python -m pytest data/test_build_timeseries.py -q
"""

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def test_stops_without_the_model_folder(tmp_path):
    table = HERE / "taiwan_timeseries.csv"
    before = table.read_bytes()
    r = subprocess.run([sys.executable, str(HERE / "build_timeseries.py")], capture_output=True, text=True,
                       env={**os.environ, "PYPSA_EARTH_DIR": str(tmp_path)})
    after = table.read_bytes()
    if after != before:
        table.write_bytes(before)
    assert after == before
    assert r.returncode == 1
    assert "GEGIS" in r.stderr and "Traceback" not in r.stderr
