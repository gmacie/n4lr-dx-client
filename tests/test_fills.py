import json

from engine import fills as F
from engine.adif import parse_adif
from engine.logbook import Logbook
from services import lotw_files as L


def adif(*recs, header="<APP_LoTW_LASTQSL:19>2026-12-22 15:00:00 <EOH>\n"):
    def rec(d):
        return " ".join(f"<{k}:{len(v)}>{v}" for k, v in d.items()) + " <EOR>"
    return header + "\n".join(rec(d) for d in recs)


def qsl(call, dxcc, band, mode="CW", date="20260214", time="1203", grid="", qslr="20261221"):
    r = {"CALL": call, "BAND": band, "MODE": mode, "QSO_DATE": date, "TIME_ON": time, "QSL_RCVD": "Y",
         "QSLRDATE": qslr, "DXCC": str(dxcc)}
    if grid:
        r["GRIDSQUARE"] = grid
    return r


def base():
    lb = Logbook()
    lb.add_lotw_adif(adif(qsl("K1ABC", 291, "20m"), qsl("VE3XX", 1, "20m", grid="FN03")))
    return lb


def test_new_challenge_slot_with_call_and_date():
    lb = base()
    before = F.snapshot(lb)
    down = adif(qsl("K1ABC", 291, "40m", date="20251103", qslr="20261222"))
    lb.add_lotw_adif(down)
    got = F.new_fills(before, lb, [("confirmations", down)], synced="2026-12-22 15:10 UTC")
    assert len(got) == 1
    f = got[0]
    assert (f.call, f.band, f.mode, f.qso_date, f.filled) == ("K1ABC", "40m", "CW", "2025-11-03", ["Challenge 40m"])
    assert f.entity and f.synced == "2026-12-22 15:10 UTC"
    assert f.line().startswith("K1ABC (") and f.line().endswith("40m CW, worked 2025-11-03: Challenge 40m")


def test_a_new_entity_is_one_fill_with_everything_it_filled():
    lb = base()
    before = F.snapshot(lb)
    down = adif(qsl("3Y0J", 24, "20m", mode="FT8"))
    lb.add_lotw_adif(down)
    [f] = F.new_fills(before, lb, [("confirmations", down)])
    assert f.call == "3Y0J" and f.filled == ["New DXCC", "Challenge 20m", "DXCC Digital"]


def test_nothing_new_and_already_confirmed():
    lb = base()
    before = F.snapshot(lb)
    down = adif(qsl("W2XYZ", 291, "20m"))  # 20m USA was already confirmed
    lb.add_lotw_adif(down)
    assert F.new_fills(before, lb, [("confirmations", down)]) == []


def test_vhf_grid_and_ffma():
    lb = base()
    before = F.snapshot(lb)
    down = adif(qsl("W5XYZ", 291, "6m", mode="FT8", grid="EM12"), qsl("K5ZZ", 291, "2m", mode="FT8", grid="EM13"))
    lb.add_lotw_adif(down)
    got = {f.call: f for f in F.new_fills(before, lb, [("confirmations", down)])}
    assert "VUCC 6m EM12, FFMA EM12" in got["W5XYZ"].filled and "Challenge 6m" in got["W5XYZ"].filled
    assert got["W5XYZ"].grid == "EM12"
    assert got["K5ZZ"].filled == ["VUCC 2m EM13"]


def test_a_credit_with_no_qso_found_still_shows():
    lb = base()
    before = F.snapshot(lb)
    lb.confirmed_band.add((24, "15m"))
    lb.confirmed_dxcc.add(24)
    got = F.new_fills(before, lb, [])
    assert [f.filled for f in got] == [["New DXCC"], ["Challenge 15m"]]
    assert got[1].band == "15m" and got[1].call == ""


def test_fill_round_trip():
    f = F.Fill(filled=["Challenge 40m"], call="K1ABC", band="40m", qso_date="2025-11-03")
    assert F.Fill.from_dict(json.loads(json.dumps(f.to_dict()))) == f


# ---- the files


def test_save_download_keeps_the_latest(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "KEEP", 3)
    for i in range(5):
        L.save_download(tmp_path, "confirmations", f"text {i}", when=1_800_000_000 + i)
    L.save_download(tmp_path, "credits", "credits", when=1_800_000_000)
    d = tmp_path / "lotw" / "downloads"
    conf = sorted(p.name for p in d.glob("*-confirmations.adi"))
    assert len(conf) == 3 and conf[-1].endswith("04Z-confirmations.adi")
    assert (d / sorted(conf)[-1]).read_text() == "text 4"
    assert len(list(d.glob("*-dxcc-credits.adi"))) == 1


def test_merge_confirmations_adds_and_replaces(tmp_path):
    assert L.merge_confirmations(tmp_path, adif(qsl("K1ABC", 291, "20m"), qsl("VE3XX", 1, "20m"))) == 2
    newer = qsl("K1ABC", 291, "20m")
    newer["QSLRDATE"] = "20261222"
    assert L.merge_confirmations(tmp_path, adif(newer, qsl("3Y0J", 24, "20m", mode="FT8", date="20260301"))) == 3
    _, recs = parse_adif((tmp_path / "lotw" / L.MERGED).read_text(encoding="utf-8"))
    assert [r["CALL"] for r in recs] == ["K1ABC", "VE3XX", "3Y0J"]  # by QSO date
    assert {r["CALL"]: r["QSLRDATE"] for r in recs}["K1ABC"] == "20261222"
    lb = Logbook()  # the file reads back as a LoTW report
    lb.add_lotw_adif((tmp_path / "lotw" / L.MERGED).read_text(encoding="utf-8"))
    assert {24, 291, 1} <= lb.confirmed_dxcc


def test_fills_file_newest_first(tmp_path):
    L.add_fills(tmp_path, [F.Fill(filled=["Challenge 40m"], call="OLD")])
    L.add_fills(tmp_path, [F.Fill(filled=["New DXCC"], call="NEW1"), F.Fill(filled=["CW"], call="NEW2")])
    assert [f.call for f in L.load_fills(tmp_path)] == ["NEW1", "NEW2", "OLD"]
    assert L.load_fills(tmp_path / "nothing") == []


def test_which_award_a_confirmation_counts_for():
    ch = F.Fill(filled=["Challenge 40m"], band="40m")
    new = F.Fill(filled=["New DXCC", "Challenge 20m", "DXCC Digital"], band="20m")
    mode = F.Fill(filled=["DXCC CW"], band="20m")
    g6 = F.Fill(filled=["VUCC 6m EM12, FFMA EM12"], band="6m", grid="EM12")
    g6dx = F.Fill(filled=["VUCC 6m JN58"], band="6m", grid="JN58")  # not one of the 488
    g2 = F.Fill(filled=["VUCC 2m EM13"], band="2m", grid="EM13")
    old = F.Fill(filled=["FFMA 6m EM15"], band="6m", grid="EM15")  # saved by 0.9.25
    allf = [ch, new, mode, g6, g6dx, g2, old]

    def pick(award, band="6m"):
        return [f for f in allf if F.for_award(f, award, band)]
    assert pick("challenge") == [ch, new]
    assert pick("dxcc") == [new, mode]
    assert pick("vucc") == [g6, g6dx, old] and pick("vucc", "2m") == [g2]
    assert pick("ffma") == [g6, old]
    assert pick(None) == allf


def test_6m_grid_label_says_vucc_and_ffma():
    lb = base()
    before = F.snapshot(lb)
    down = adif(qsl("W5XYZ", 291, "6m", mode="FT8", grid="EM12"), qsl("DL1X", 230, "6m", mode="FT8", grid="JO62"))
    lb.add_lotw_adif(down)
    got = {f.call: f for f in F.new_fills(before, lb, [("confirmations", down)])}
    assert "VUCC 6m EM12, FFMA EM12" in got["W5XYZ"].filled
    assert "VUCC 6m JO62" in got["DL1X"].filled
