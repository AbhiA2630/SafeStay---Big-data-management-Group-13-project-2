"""Tests for tasks/t4_hotels.py with FAKE Xotelo responses (no network).
Run from the repo root:  python -m pytest tests/test_t4_hotels.py -q
The fake response shapes are our assumption about Xotelo - compare with one real cached response.
"""
from datetime import date, timedelta

import pandas as pd
import pytest

from common.cache import ServiceUnavailable
from tasks import t4_hotels as t4

FUTURE = date.today() + timedelta(days=60)


def hotel(key, lat=40.75, lon=-73.99, name=None):
    return {"key": key, "name": name or key, "geo": {"latitude": lat, "longitude": lon}}


def meta(from_cache=True, age=1.5, extra=None):
    m = {"from_cache": from_cache, "received_at": "2026-11-27T12:00:00+00:00", "age_hours": age}
    m.update(extra or {})
    return m


@pytest.fixture
def fake(monkeypatch):
    """Install a fake cached_get. state['list'] = list of hotels, state['rates'] = {key: [rate dicts]}."""
    state = {"list": [], "rates": {}, "calls": [], "list_error": None, "rate_meta": meta(), "rate_error": set(),
             "metas": {}, "live_fail": set(), "timeouts": []}

    def cached_get(service, url, params=None, refresh=False, **kw):
        state["calls"].append((url, dict(params or {}), refresh))
        if url == t4.XOTELO_LIST_URL:
            if state["list_error"]:
                raise ServiceUnavailable(state["list_error"])
            off, lim = params["offset"], params["limit"]
            return {"result": {"list": state["list"][off:off + lim], "total_count": len(state["list"])}}, meta()
        key = params["hotel_key"]
        state["timeouts"].append(kw.get("timeout"))
        if key in state["rate_error"]:
            raise ServiceUnavailable("down")
        m = state["metas"].get(key, state["rate_meta"])
        if refresh and key in state["live_fail"]:     # only a forced live call can fail this way
            m = meta(extra={"live_error": "timeout"})
        return {"result": {"rates": state["rates"].get(key, [])}}, m

    monkeypatch.setattr(t4, "cached_get", cached_get)
    # precinct rule for tests: lon > -73 means "outside the city"
    monkeypatch.setattr(t4, "precinct_of", lambda lon, lat: None if lon > -73 else 14)
    return state


def r(name, rate, tax=0):
    return {"name": name, "code": name.lower(), "rate": rate, "tax": tax}


def test_list_pages_and_skips_bad_hotels(fake):
    fake["list"] = ([hotel(f"h{i}") for i in range(70)])
    fake["list"][3] = hotel("nocoords", lat=None, lon=None)
    fake["list"][4] = hotel("outside", lon=-72.0)
    fake["list"][5] = fake["list"][6]  # duplicate key
    df = t4.list_hotels(limit=50)
    assert len(df) == 50                      # keeps paging until 50 VALID hotels
    assert "nocoords" not in set(df.hotel_key) and "outside" not in set(df.hotel_key)
    assert df.hotel_key.is_unique
    assert df.attrs["outside_city"] == 1
    assert sum(1 for c in fake["calls"] if c[0] == t4.XOTELO_LIST_URL) >= 2


def test_list_stops_when_exhausted(fake):
    fake["list"] = [hotel(f"h{i}") for i in range(7)]
    assert len(t4.list_hotels(limit=50)) == 7


def test_rates_params_and_tax(fake, monkeypatch):
    fake["rates"]["a"] = [r("Booking.com", 120, tax=20), r("Agoda", 0), {"name": "x", "rate": None}]
    prices, _ = t4.rates("a", FUTURE, 3, guests=4)
    assert prices == {"Booking.com": 120.0}          # zero / missing rates dropped, tax excluded by default
    sent = fake["calls"][-1][1]
    assert "adults" not in sent and "rooms" not in sent        # guest count does not change Xotelo prices
    assert sent["chk_out"] == (FUTURE + timedelta(days=3)).isoformat() and sent["currency"] == "USD"
    monkeypatch.setattr(t4, "INCLUDE_TAX", True)
    assert t4.rates("a", FUTURE, 3)[0] == {"Booking.com": 140.0}


def test_search_builds_contract_row(fake):
    fake["list"] = [hotel("a", name="Alpha"), hotel("b", name="Beta"), hotel("c", name="Gamma")]
    fake["rates"] = {"a": [r("Booking.com", 150), r("Agoda", 130)],
                     "b": [r("Booking.com", 90)],
                     "c": []}                       # no prices at all -> row omitted
    df, m = t4.search_hotels(FUTURE, 2, 2, 140)
    assert list(df.name) == ["Alpha", "Beta"]
    a = df.iloc[0]
    assert a.cheapest_site == "Agoda" and a.cheapest_price == 130 and a.total == 260
    assert a["price_Booking.com"] == 150 and a["price_Agoda"] == 130
    assert bool(a.within_budget) and bool(df.iloc[1].within_budget)
    for col in ["hotel_key", "name", "lat", "lon", "precinct", "cheapest_site", "cheapest_price",
                "nights", "total", "retrieved_at"]:
        assert col in df.columns
    assert m["source"] == "cached" and m["age_hours"] == 1.5 and m["warning"] is None


def test_live_flag_and_source_label(fake):
    fake["list"] = [hotel("a")]
    fake["rates"] = {"a": [r("Booking.com", 100)]}
    fake["rate_meta"] = meta(from_cache=False, age=0.0)
    _, m = t4.search_hotels(FUTURE, 1, 2, 200, live=True)
    assert m["source"] == "live"
    assert fake["calls"][-1][2] is True              # refresh=True reached cached_get


def test_live_failure_falls_back_to_cache_with_warning(fake):
    fake["list"] = [hotel("a")]
    fake["rates"] = {"a": [r("Booking.com", 100)]}
    fake["rate_meta"] = meta(age=30.0, extra={"live_error": "timeout"})
    df, m = t4.search_hotels(FUTURE, 1, 2, 200, live=True)
    assert len(df) == 1 and m["source"] == "cached" and m["age_hours"] == 30.0
    assert "cached" in m["warning"]


def test_service_down_no_cache(fake):
    fake["list_error"] = "boom"
    df, m = t4.search_hotels(FUTURE, 1, 2, 200)
    assert df.empty and "unavailable" in m["warning"]
    fake["list_error"] = None
    fake["list"] = [hotel("a"), hotel("b")]
    fake["rates"] = {"a": [r("Booking.com", 100)]}
    fake["rate_error"] = {"b"}
    df, m = t4.search_hotels(FUTURE, 1, 2, 200)
    assert list(df.hotel_key) == ["a"] and "could not be fetched" in m["warning"]


# ---------------------------------------------------------------- cached-price age in the warning
def test_warning_gives_age_of_oldest_price_used(fake):
    fake["list"] = [hotel(k) for k in "abc"]
    fake["rates"] = {"a": [r("Booking.com", 100)], "b": [r("Booking.com", 110)], "c": []}
    fake["metas"] = {"a": meta(age=2.0, extra={"live_error": "timeout"}),
                     "b": meta(age=30.0),
                     "c": meta(age=99.0)}          # older, but has no price, so it is not "used"
    _, m = t4.search_hotels(FUTURE, 1, 2, 200, live=True)
    assert "showing cached prices (oldest is 30.0 hours old)" in m["warning"]
    assert m["age_hours"] == 30.0


def test_warning_when_failure_leaves_no_cached_prices(fake):
    fake["list"] = [hotel("a")]
    fake["metas"] = {"a": meta(extra={"live_error": "timeout"})}
    df, m = t4.search_hotels(FUTURE, 1, 2, 200, live=True)
    assert df.empty and "no cached prices" in m["warning"] and "hours old" not in m["warning"]


# ---------------------------------------------------------------- timeout, early stop, live fallback
def rate_calls(state):
    return [c for c in state["calls"] if c[0] == t4.XOTELO_RATES_URL]


def setup_hotels(state, keys):
    state["list"] = [hotel(k) for k in keys]
    state["rates"] = {k: [r("Booking.com", 100)] for k in keys}


def test_price_calls_use_15_second_timeout(fake):
    setup_hotels(fake, "ab")
    t4.search_hotels(FUTURE, 1, 2, 200)
    assert fake["timeouts"] == [15, 15]


def test_stops_after_three_failures_in_a_row(fake):
    setup_hotels(fake, "abcdefghij")
    fake["rate_error"] = set("abcdefghij")
    df, m = t4.search_hotels(FUTURE, 1, 2, 200)
    assert t4.MAX_CONSECUTIVE_FAILURES == 3 and len(rate_calls(fake)) == 3
    assert df.empty and "stopped early" in m["warning"] and "7 hotels were not checked" in m["warning"]


def test_early_stop_keeps_prices_already_found(fake):
    setup_hotels(fake, "abcdef")
    fake["rate_error"] = set("bcd")
    df, m = t4.search_hotels(FUTURE, 1, 2, 200)
    assert list(df.hotel_key) == ["a"] and len(rate_calls(fake)) == 4
    assert "stopped early" in m["warning"] and "oldest is 1.5 hours old" in m["warning"]


def test_two_failures_or_failures_on_last_hotels_do_not_say_stopped_early(fake):
    setup_hotels(fake, "abc")
    for failing in (set("ab"), set("abc")):
        fake["rate_error"] = failing
        _, m = t4.search_hotels(FUTURE, 1, 2, 200)
        assert "stopped early" not in m["warning"]


def test_live_success_resets_failure_count(fake):
    setup_hotels(fake, "abcdef")
    fake["rate_error"] = set("abde")
    fake["metas"] = {k: meta(from_cache=False, age=0.0) for k in "cf"}
    df, m = t4.search_hotels(FUTURE, 1, 2, 200)
    assert list(df.hotel_key) == ["c", "f"] and len(rate_calls(fake)) == 6
    assert "stopped early" not in m["warning"]


def test_cache_hit_does_not_reset_failure_count(fake):
    setup_hotels(fake, "abcdefg")
    fake["rate_error"] = set("ace")             # b and d come from the cache without contacting Xotelo
    df, m = t4.search_hotels(FUTURE, 1, 2, 200)
    assert list(df.hotel_key) == ["b", "d"] and len(rate_calls(fake)) == 5
    assert "stopped early" in m["warning"]


def test_live_mode_stops_forcing_refresh_after_first_failure(fake):
    setup_hotels(fake, "abcde")
    fake["metas"] = {"a": meta(from_cache=False, age=0.0)}
    fake["live_fail"] = set("bcde")
    df, m = t4.search_hotels(FUTURE, 1, 2, 200, live=True)
    assert [c[2] for c in rate_calls(fake)] == [True, True, False, False, False]
    assert len(df) == 5 and "stopped early" not in m["warning"]
    assert "oldest is 1.5 hours old" in m["warning"]


def test_live_mode_uncached_failure_also_switches_to_cache(fake):
    setup_hotels(fake, "abc")
    fake["rate_error"] = {"a"}
    df, m = t4.search_hotels(FUTURE, 1, 2, 200, live=True)
    assert [c[2] for c in rate_calls(fake)] == [True, False, False]
    assert list(df.hotel_key) == ["b", "c"] and "oldest is 1.5 hours old" in m["warning"]


# ---------------------------------------------------------------- command line
ARGS = ["--check-in", FUTURE.isoformat(), "--max-price", "200"]


def test_cli_keeps_old_csv_when_no_prices(fake, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(t4, "OUT_DIR", tmp_path)
    old = tmp_path / "t4_hotels.csv"
    old.write_text("old,results\n1,2\n")
    fake["list"] = [hotel("a")]                  # no rates -> no rows
    t4.main(ARGS)
    assert old.read_text() == "old,results\n1,2\n"
    assert ("No prices found; kept the existing t4_hotels.csv, which may be for different dates."
            in capsys.readouterr().out)


def test_cli_writes_csv_when_there_are_prices(fake, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(t4, "OUT_DIR", tmp_path)
    setup_hotels(fake, "a")
    t4.main(ARGS)
    assert list(pd.read_csv(tmp_path / "t4_hotels.csv").hotel_key) == ["a"]
    assert "No prices found" not in capsys.readouterr().out


def test_date_rules(fake):
    with pytest.raises(ValueError):
        t4.search_hotels(date.today(), 1, 2, 100)
    with pytest.raises(ValueError):
        t4.search_hotels(date.today() + timedelta(days=400), 1, 2, 100)
    with pytest.raises(ValueError):
        t4.search_hotels(FUTURE, 0, 2, 100)


def _table():
    return pd.DataFrame([
        {"hotel_key": "a", "name": "Alpha", "precinct": 14, "cheapest_price": 80.0},
        {"hotel_key": "b", "name": "Beta", "precinct": 18, "cheapest_price": 95.0},
        {"hotel_key": "c", "name": "Gamma", "precinct": 20.0, "cheapest_price": 95.0},
        {"hotel_key": "d", "name": "Delta", "precinct": 20, "cheapest_price": 300.0},
    ])


def test_cheapest_options():
    cheapest, calm = t4.cheapest_options(_table(), 150, busy_precincts={14})
    assert cheapest["name"] == "Alpha"           # cheapest overall, even though precinct 14 is busy
    assert calm["name"] == "Beta"                # tie at 95 -> alphabetical; skips busy precinct 14
    cheapest, calm = t4.cheapest_options(_table(), 150, busy_precincts={14, 18, 20})
    assert cheapest["name"] == "Alpha" and calm is None
    assert t4.cheapest_options(_table(), 10, set()) == (None, None)     # nothing in budget
    assert t4.cheapest_options(_table().iloc[0:0], 150, set()) == (None, None)
