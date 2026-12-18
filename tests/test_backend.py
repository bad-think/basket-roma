"""Test offline Basket Roma v9.1 — eseguire: python -m pytest tests/ -q
oppure: python tests/test_backend.py (runner minimale senza pytest)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from core import State  # noqa: E402
from core.models import Match  # noqa: E402
from fetchers import REGISTRY  # noqa: E402


def test_registry_covers_config():
    cfg = json.load(open(ROOT / "config/seasons/2026-27.json"))
    for team in cfg["teams"]:
        for comp in team["active_competitions"]:
            if comp.get("enabled", True):
                assert comp["fetcher"] in REGISTRY, comp


def test_config_four_teams_cups_eurocup():
    cfg = json.load(open(ROOT / "config/seasons/2026-27.json"))
    keys = [t["key"] for t in cfg["teams"]]
    assert keys == ["virtus", "luiss", "bc_roma_spqr", "maxima_roma"]
    comps = {t["key"]: {c["id"]: c for c in t["active_competitions"]}
             for t in cfg["teams"]}
    assert comps["bc_roma_spqr"]["eurocup_2627"]["eurocup_code"] == "BCR"
    assert comps["maxima_roma"]["eurocup_2627"]["eurocup_code"] == "MRO"
    assert comps["maxima_roma"]["eurocup_2627"]["eurocup_group"] == "B"
    assert "coppa_lba_2627" in comps["bc_roma_spqr"]
    assert "coppa_lnp_2627" in comps["virtus"]
    assert cfg["lba_season_info"]["end_regular"] == "2027-05-09"
    assert cfg["lba_season_info"]["coppa_italia_final8"]["dates"] == "2027-02-18/21"


def test_state_load_dedup_and_competition_fix():
    st = State.load(ROOT / "config/seasons/2026-27.json", ROOT / "data-v9.json")
    keys = [(m.team_key, m.competition_id, m.date, m.away) for m in st.matches]
    assert len(keys) == len(set(keys)), "duplicati nello state"
    assert all(m.competition_id.endswith("2627") for m in st.matches)
    assert st.season.series_closed == []


def test_data_v9_schema_and_counts():
    d = json.load(open(ROOT / "data-v9.json"))
    assert d["$schema_version"] == "9.0" and d["season"] == "2026-27"
    from collections import Counter
    counts = Counter((m["team_key"], m["competition_id"]) for m in d["matches"])
    assert counts[("virtus", "b_naz_2627")] == 17
    assert counts[("luiss", "b_naz_2627")] == 17
    assert counts[("bc_roma_spqr", "lba_2627")] == 15
    assert counts[("maxima_roma", "lba_2627")] == 15
    assert counts[("bc_roma_spqr", "eurocup_2627")] == 7
    assert counts[("maxima_roma", "eurocup_2627")] == 7
    for team in ("virtus", "luiss", "bc_roma_spqr", "maxima_roma"):
        assert d["standings"][team]["pos"] > 0
    assert d["standings_by_competition"]["maxima_roma"]["eurocup_2627"]["pos"] > 0
    assert not [m for m in d["matches"]
                if m["date"] <= "2026-12-18" and m["sh"] is None]


def test_prune_stale_regular():
    st = State.load(ROOT / "config/seasons/2026-27.json", ROOT / "data-v9.json")
    fresh = [m for m in st.matches if m.team_key == "virtus"]
    st.matches.append(Match(id="stale", team_key="virtus",
                            competition_id="b_naz_2627", phase="regular",
                            date="2027-12-21", home="Virtus", away="X"))
    assert st.prune_stale_regular("virtus", "b_naz_2627", fresh) == 1


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t(); print(f"✅ {t.__name__}")
    print(f"{len(tests)} test OK")
