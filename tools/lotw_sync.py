"""Download your LoTW data into the app's logbook (until the UI has a button).

    uv run python tools/lotw_sync.py --call N4LR --home-grid EM50 --cty C:\\path\\to\\cty.dat

--home-grid creates the grid award account CALL-GRID (e.g. N4LR-EM50), like
your LoTW VUCC account, and makes it the default. FFMA and VUCC counts are
for that account.

Grid credits that aren't in LoTW reports (e.g. paper cards) can be added by
copying the grid list from LoTW's VUCC Account Credits page into a text file:
    --import-grids vucc_6m.txt --band 6m

Asks for your LoTW login the first time and offers to save it in Windows
Credential Manager. The first run downloads everything (can take a few
minutes); later runs only fetch what's new.

The logbook is saved to logbook.json in the app's data folder.
"""

from __future__ import annotations

import argparse
import getpass
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engine import Account, CtyDat, Logbook  # noqa: E402
from services import credentials  # noqa: E402
from services.lotw import DxccAccountChoice, LotwError, sync_logbook  # noqa: E402
from services.settings import Settings, data_dir  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--call", required=True, help="your callsign as logged in LoTW (no -SSID)")
    ap.add_argument("--home-grid", help="grid award account location, e.g. EM50 -> account N4LR-EM50")
    ap.add_argument("--dxcc-account", type=int, help="LoTW DXCC award account ID, if you have several")
    ap.add_argument("--import-grids", help="text file with grids copied from LoTW's VUCC credits page")
    ap.add_argument("--band", default="6m", help="band for --import-grids (default 6m)")
    ap.add_argument("--paper", help="paper cards CSV: callsign,prefix,band,date[,mode][,dxcc]")
    ap.add_argument("--cty", default=str(ROOT / "tests" / "data" / "cty_sample.dat"),
                    help="CTY.DAT, needed for paper cards")
    ap.add_argument("--full", action="store_true", help="ignore the saved bookmark and download everything")
    ap.add_argument("--all-qsos", action="store_true",
                    help="also download all QSOs, not just confirmations (slow for a big log)")
    ap.add_argument("--forget-login", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")

    if a.forget_login:
        credentials.delete()
        print("LoTW login removed from Credential Manager.")
        return

    settings = Settings.load()
    if a.home_grid:
        settings.add_account(Account.simple(a.call, a.home_grid), make_default=True)
        settings.save()
    account = settings.get_default_account()

    path = data_dir() / "logbook.json"
    if path.exists() and not a.full:
        lb = Logbook.load(path)
        print(f"Updating {path}")
    else:
        old_acct = Logbook.load(path).dxcc_account_id if path.exists() else None
        lb = Logbook()
        lb.dxcc_account_id = old_acct
        print(f"Creating {path} (full download, may take a few minutes)")
    lb.account = account
    if account:
        print(f"Grid award account: {account.name}")

    if a.import_grids:
        if not account:
            print("--import-grids needs an account: add --home-grid")
            sys.exit(1)
        text = Path(a.import_grids).read_text(encoding="utf-8", errors="replace")
        n = lb.import_grid_credits(account.name, a.band, text)
        lb.save(path)
        print(f"Imported {n} new {a.band} grids into {account.name}.")
        return

    user, pw = credentials.load()
    if not (user and pw):
        user = input("LoTW username: ").strip()
        pw = getpass.getpass("LoTW password (not shown): ")
        if input("Save login in Windows Credential Manager? [Y/n] ").strip().lower() in ("", "y", "yes"):
            print("Saved." if credentials.save(user, pw) else "Couldn't save; you'll be asked next time.")

    try:
        counts = sync_logbook(lb, user, pw, owncall=a.call.split("-")[0], progress=print, include_qsos=a.all_qsos,
                              save_credits_to=data_dir() / "dxcc_credits.adi", dxcc_account_id=a.dxcc_account)
    except DxccAccountChoice as e:
        print("\nYour LoTW login has more than one DXCC award account:")
        for acc in e.accounts:
            print(f"  {acc.id}  {acc.callsign}  ({acc.entity_name})")
        print("Run again with --dxcc-account <ID>.")
        sys.exit(1)
    except LotwError as e:
        print(f"LoTW: {e}")
        print(f"(last DXCC credits download, if any, is in {data_dir() / 'dxcc_credits.adi'})")
        sys.exit(1)
    print(f"Got {counts['credits']} DXCC credit records, {counts['qsos']} QSO records "
          f"and {counts['qsls']} confirmations.")

    if a.paper:
        added, problems = lb.add_paper_cards_csv(Path(a.paper).read_text(encoding="utf-8"), CtyDat(a.cty))
        print(f"Paper cards: {added} added")
        for p in problems:
            print("  ", p)

    lb.save(path)
    st = lb.stats()
    rows = [("Mixed", st["dxcc_confirmed"]), ("CW", st["dxcc_by_mode"]["CW"]),
            ("Phone", st["dxcc_by_mode"]["PHONE"]), ("Digital", st["dxcc_by_mode"]["DIGI"])]
    rows += [(b.upper(), n) for b, n in st["challenge_by_band"].items()]
    rows += [("Challenge", st["challenge_slots"])]
    print("\nCompare with LoTW > Awards > DXCC, column 'Total (Current)':")
    for name, n in rows:
        print(f"  {name:<10} {n:>5}")
    print(f"\nDXCC worked (any QSO): {st['dxcc_worked']}")
    if st["account"]:
        print(f"\nCompare with LoTW > Awards > VUCC {st['account']}, column 'Total':")
    else:
        print("\nGrids (no account set, so QSOs from every location count):")
    print(f"  {'FFMA':<10} {st['ffma_confirmed']:>5}  of {st['ffma_total']}")
    print(f"  {'VUCC 6m':<10} {st['grids_6m_confirmed']:>5}")


if __name__ == "__main__":
    main()
