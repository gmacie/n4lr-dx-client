from datetime import datetime, timezone

from app import watchlist as W
from app.alerts import AlertForm
from app.history import History, file_name, where_to
from engine import Spot, Trigger


def spot(call="3Y0J", band="20m", **kw):
    s = Spot(dx_call=call, freq_khz=14025.0, spotter="W3LPL", comment="CW 599",
             time=datetime(2026, 12, 16, 20, 5, tzinfo=timezone.utc), **kw)
    s.band, s.mode = band, "CW"
    return s


def watch_trigger(entries):
    return W.with_entries(Trigger(id="watch", name="Watch"), entries)


def test_file_name():
    assert file_name("3Y0J") == "3Y0J.csv"
    assert file_name("vp2v/k1abc") == "VP2V_K1ABC.csv"
    assert file_name("") == "UNKNOWN.csv"


def test_watch_history_only_for_ticked_calls_and_bands():
    t = watch_trigger([{"call": "3Y0J", "bands": [], "history": True},
                       {"call": "VP8*", "bands": ["40m"], "history": True},
                       {"call": "K1ABC", "bands": []}])
    assert where_to(spot("3Y0J"), [t]) == {"watch": ["Watch"]}
    assert where_to(spot("VP8PJ", "40m"), [t]) == {"watch": ["Watch"]}
    assert where_to(spot("VP8PJ", "20m"), [t]) == {}  # VP8* only on 40m
    assert where_to(spot("K1ABC"), [t]) == {}  # History not ticked


def test_alarm_history_flag_round_trips():
    f = AlertForm(name="Peter I", calls=["3Y0J"], history=True)
    t = f.to_trigger()
    assert {"type": "history"} in t.actions
    assert AlertForm.from_trigger(t).history is True
    assert where_to(spot(), [t]) == {"alarm": ["Peter I"]}
    assert where_to(spot(), [AlertForm(name="x", calls=["3Y0J"]).to_trigger()]) == {}


def test_record_read_and_delete(tmp_path):
    h = History(tmp_path)
    t = watch_trigger([{"call": "3Y0J", "bands": [], "history": True}])
    h.record_spot(spot(), [t], "Peter 1 I.")
    h.record_spot(spot(band="15m"), [t], "Peter 1 I.")
    files = h.files("watch")
    assert [(f.name, f.call, f.spots) for f in files] == [("3Y0J.csv", "3Y0J", 2)]
    rows = h.read("watch", "3Y0J.csv")
    assert rows[0]["band"] == "15m" and rows[1]["band"] == "20m"  # newest first
    assert rows[0]["entity"] == "Peter 1 I." and rows[0]["alarm"] == "Watch"
    assert (tmp_path / "watch" / "3Y0J.csv").read_text().startswith("utc,freq_khz,call")
    h.delete("watch", "3Y0J.csv")
    assert h.files("watch") == [] and h.files("alarm") == []


def test_watch_entries_keep_history_flag():
    entries = W.add_entry([], "3Y0J", [], voice=True, history=True)
    entries = W.add_entry(entries, "K1ABC", [], voice=False)
    watch_e, voice_e = W.split(entries)
    w = watch_trigger(watch_e)
    v = W.with_entries(Trigger(id="voice", name="Voice"), voice_e)
    back = {e["call"]: e for e in W.unified(w, v)}
    assert back["3Y0J"]["history"] and back["3Y0J"]["voice"] and not back["K1ABC"]["history"]
    assert W.set_history(list(back.values()), "K1ABC", True)[1]["history"]
    # the engine accepts the history key, and it doesn't change what matches
    assert w.matches(spot("3Y0J"))


def test_sort_rows():
    from app.history import sort_rows
    rows = [{"utc": "2026-12-01 10:00", "band": "20m", "mode": "CW", "freq_khz": "14025.0"},
            {"utc": "2026-12-03 10:00", "band": "160m", "mode": "FT8", "freq_khz": "1840.0"},
            {"utc": "2026-12-02 10:00", "band": "20m", "mode": "SSB", "freq_khz": "14195.0"},
            {"utc": "2026-12-04 10:00", "band": "", "mode": "", "freq_khz": ""}]
    utc = lambda rs: [r["utc"][8:10] for r in rs]  # noqa: E731
    assert utc(sort_rows(rows)) == ["04", "03", "02", "01"]  # newest first
    assert utc(sort_rows(rows, "utc", desc=False)) == ["01", "02", "03", "04"]
    # 160m before 20m (band order, not A to Z); same band newest first; blank last
    assert utc(sort_rows(rows, "band", desc=False)) == ["03", "02", "01", "04"]
    assert utc(sort_rows(rows, "mode", desc=False)) == ["01", "03", "02", "04"]  # CW, FT8, SSB
    assert utc(sort_rows(rows, "freq_khz", desc=False)) == ["03", "01", "02", "04"]  # as numbers


def test_file_list_shows_the_newest_spot_wherever_it_is(tmp_path):
    d = tmp_path / "watch"
    d.mkdir()
    (d / "3Y0J.csv").write_text("utc,freq_khz,call,band,mode,spotter,comment,entity,alarm\n"
                                "2026-12-13 14:55,14195.0,3Y0J,20m,SSB,G3XYZ,,,Watch\n"
                                "2026-12-09 23:30,7004.0,3Y0J,40m,CW,N4ZKF,,,Watch\n")
    assert History(tmp_path).files("watch")[0].last == "2026-12-13 14:55"


def test_delete_one_line(tmp_path):
    h = History(tmp_path)
    t = watch_trigger([{"call": "3Y0J", "bands": [], "history": True}])
    h.record_spot(spot(band="20m"), [t], "Peter 1 I.")
    h.record_spot(spot(band="15m"), [t], "Peter 1 I.")
    rows = h.read("watch", "3Y0J.csv")
    assert h.delete_line("watch", "3Y0J.csv", rows[0])  # the 15m one
    assert [r["band"] for r in h.read("watch", "3Y0J.csv")] == ["20m"]
    assert not h.delete_line("watch", "3Y0J.csv", rows[0])  # already gone
    assert h.delete_line("watch", "3Y0J.csv", rows[1])  # the last one: the file goes too
    assert h.files("watch") == []
