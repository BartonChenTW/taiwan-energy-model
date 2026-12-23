"""
Sandbox checks that need no model folder and no PyPSA: the spec format, its hashes and the base
case's settings. They run on GitHub for every pull request.

    python -m pytest sandbox/test_spec.py -q
"""

import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from levers import BASES, base_path, normalise, scenario_key, spec_hash  # noqa: E402
from paths import ROOT  # noqa: E402


# ---------- spec format ----------
def test_hash_ignores_defaults_order_and_label():
    a = spec_hash({})
    assert spec_hash({"base": "today", "levers": {"add_solar_GW": 0}}) == a
    assert spec_hash({"label": "anything", "levers": {"line_rating": 0.7}}) == a
    x = {"levers": {"add_solar_GW": 5, "demand_scale": 1.1}}
    y = {"levers": {"demand_scale": 1.1, "add_solar_GW": 5.0}}
    assert spec_hash(x) == spec_hash(y) != a


@pytest.mark.parametrize("levers", [{"add_solar_GW": -16}, {"demand_scale": 2}, {"co2_cap_frac": 0.1},
                                    {"nuclear_restart": ["lungmen"]}, {"no_such_lever": 1}])
def test_invalid_specs_are_rejected(levers):
    with pytest.raises(ValueError):
        normalise({"levers": levers})


# ---------- uncertainty variants ----------
def test_variant_hashes():
    assert spec_hash({"variant": "central"}) == spec_hash({})
    assert spec_hash({"variant": "low"}) != spec_hash({})
    assert scenario_key({"variant": "low", "levers": {"add_solar_GW": 5}}) == spec_hash({"levers": {"add_solar_GW": 5}})
    with pytest.raises(ValueError):
        normalise({"variant": "w1999"})


# ---------- energy security (blockade mode) ----------
def test_security_defaults_keep_old_hashes():
    assert spec_hash({"levers": {"blockade_days": 0, "lng_import_frac": 1.0, "damage": []}}) == spec_hash({})
    # Window-only levers mean nothing without a blockade window.
    assert spec_hash({"levers": {"lng_stock_days": 14}}) == spec_hash({})
    assert spec_hash({"levers": {"blockade_days": 30}}) != spec_hash({})
    with pytest.raises(ValueError):
        normalise({"levers": {"blockade_days": 30, "damage": ["nowhere"]}})


# ---------- base cases ----------
@pytest.mark.parametrize("base", BASES)
def test_base_case_matches_its_config_files(base):
    """The committed configs, layered in order, give the run the sandbox starts from."""
    b = BASES[base]
    assert b["configs"][0] == "config.default.yaml"  # the only one in the model folder
    run, load_shedding = None, None
    for rel in b["configs"][1:]:
        cfg = yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))
        run = cfg.get("run", {}).get("name", run)
        load_shedding = cfg.get("solving", {}).get("options", {}).get("load_shedding", load_shedding)
    assert run == b["run"]
    assert load_shedding is True
    assert b["solved"] == f"results/{run}/networks/{b['case']}.nc"


@pytest.mark.parametrize("key", ["prepared", "costs"])
def test_base_path_finds_the_base_runs_own_files(tmp_path, key):
    test2 = tmp_path / BASES["today"][key]
    own = tmp_path / test2.relative_to(tmp_path).parts[0] / BASES["today"]["run"] / test2.name
    assert base_path(tmp_path, "today", key) == test2  # neither exists: name the usual place
    own.parent.mkdir(parents=True)
    own.touch()
    assert base_path(tmp_path, "today", key) == own  # only the base case was run
    test2.parent.mkdir(parents=True)
    test2.touch()
    assert base_path(tmp_path, "today", key) == test2
