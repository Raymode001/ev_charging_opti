"""Integrity checks across the committed data layers: raw API pages -> sessions CSV -> clean CSV.

These run on the real files in data/ and skip if they are absent. They check that the
layers agree with each other (nothing lost, duplicated, or altered between them), that
the raw cache covers every month without gaps, and that the three sites combine cleanly.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from acn import clean, fetch

DATA = Path(__file__).resolve().parents[1] / "data"
SITES = ("caltech", "jpl", "office001")
# Server totals at download time (2026-11-21), from each site's _meta.total.
SERVER_TOTALS = {"caltech": 31424, "jpl": 33638, "office001": 1683}


def have(site: str) -> bool:
    return (DATA / "raw" / site).is_dir() and (DATA / f"{site}_sessions.csv").exists() \
        and (DATA / f"{site}_clean.csv").exists()


pytestmark = pytest.mark.skipif(not all(have(s) for s in SITES), reason="data/ not present")


@pytest.fixture(scope="module", params=SITES)
def layers(request):
    site = request.param
    raw = fetch.load_raw_items(site)
    sessions = pd.read_csv(DATA / f"{site}_sessions.csv", dtype={"sessionID": str, "siteID": str})
    cleaned = clean.load_clean(site)
    return site, raw, sessions, cleaned


def test_row_counts_match_across_layers_and_server(layers):
    site, raw, sessions, cleaned = layers
    assert len(raw) == len(sessions) == len(cleaned) == SERVER_TOTALS[site]


def test_session_ids_identical_and_unique(layers):
    _, raw, sessions, cleaned = layers
    raw_ids = [r["sessionID"] for r in raw]
    assert len(set(raw_ids)) == len(raw_ids), "duplicate sessionID in raw cache"
    assert raw_ids == sessions["sessionID"].tolist() == cleaned["sessionID"].tolist()


def test_energy_identical_across_layers(layers):
    _, raw, sessions, cleaned = layers
    raw_kwh = np.array([r["kWhDelivered"] for r in raw], float)
    np.testing.assert_allclose(sessions["kWhDelivered"].to_numpy(), raw_kwh, rtol=0, atol=1e-9)
    np.testing.assert_allclose(cleaned["kWhDelivered"].to_numpy(), raw_kwh, rtol=0, atol=1e-9)


def test_times_identical_across_layers(layers):
    _, raw, sessions, cleaned = layers
    for col in ["connectionTime", "disconnectTime"]:
        r = pd.to_datetime(pd.Series([x[col] for x in raw]), format=fetch.API_TIME_FMT, utc=True)
        s = pd.to_datetime(sessions[col], utc=True)
        c = cleaned[col].dt.tz_convert("UTC")
        assert (r.to_numpy() == s.to_numpy()).all()
        assert (r.to_numpy() == c.to_numpy()).all(), f"{col}: clean CSV differs after tz round trip"


def test_rebuild_from_raw_reproduces_committed_csv(layers, tmp_path, monkeypatch):
    site, *_ = layers
    monkeypatch.setattr(fetch, "DATA", tmp_path)
    (tmp_path / "raw").symlink_to(DATA / "raw")
    monkeypatch.setattr(fetch, "ROOT", tmp_path)
    rebuilt = fetch.rebuild_from_raw(site)
    assert rebuilt.read_bytes() == (DATA / f"{site}_sessions.csv").read_bytes()


def test_clean_reproduces_committed_clean_csv(layers):
    site, _, _, cleaned = layers
    fresh = clean.clean(DATA / f"{site}_sessions.csv")
    flags = [c for c in fresh if c.startswith("flag_")] + ["ok"]
    pd.testing.assert_frame_equal(fresh[flags].reset_index(drop=True),
                                  cleaned[flags].reset_index(drop=True), check_dtype=False)
    np.testing.assert_allclose(fresh["dwell_h"], cleaned["dwell_h"], atol=1e-9)


def test_raw_cache_covers_every_month(layers):
    site, *_ = layers
    months = sorted(f.stem[:7] for f in (DATA / "raw" / site).glob("*.json"))
    expected = pd.period_range(months[0], months[-1], freq="M").strftime("%Y-%m").tolist()
    assert months == expected, f"missing months: {sorted(set(expected) - set(months))}"


def test_raw_files_are_valid_lists(layers):
    site, *_ = layers
    for f in (DATA / "raw" / site).glob("*.json"):
        assert isinstance(json.loads(f.read_text()), list), f.name


def test_each_file_holds_one_site(layers):
    """Raw/sessions keep the API's values (Caltech Oct 2018 has '2' for '0002');
    the clean layer normalizes them to one ID per site."""
    _, _, sessions, cleaned = layers
    assert sessions["siteID"].str.zfill(4).nunique() == 1
    assert cleaned["siteID"].nunique() == 1


def test_sites_combine_without_collisions():
    """Combining all three sites: no shared sessionIDs and no shared siteIDs."""
    frames = {s: clean.load_clean(s)[["sessionID", "siteID"]] for s in SITES}
    combined = pd.concat(frames.values(), ignore_index=True)
    assert combined["sessionID"].is_unique
    site_ids = {s: set(f["siteID"]) for s, f in frames.items()}
    assert sum(len(v) for v in site_ids.values()) == len(set().union(*site_ids.values()))
    assert len(combined) == sum(SERVER_TOTALS.values())
