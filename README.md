<p align="center"><img src="docs/logo.png" width="160" alt="LRspots logo"></p>

# LRspots (the N4LR DX Client)

Website: https://www.lrspots.com

A DX cluster spot client for Windows that knows what you still need. It's built in Python and
[Flet](https://flet.dev), and is in public beta.

*With thanks to Lee Sawkins, VE7CC, author of CC User and CC Cluster, whose work inspired LRspots.*

- **Live Spots** from any DX cluster (telnet), coloured by what each spot means to you: ATNO,
  ATNO CW / SSB / DIGI, DXCC Challenge band slots, FFMA and VUCC grids, your Watch list and alarms.
- **Correct DXCC tracking:** 340 current entities, ARRL numbering, the same as LoTW.
- **Award tabs:** DXCC (Mixed, CW, SSB, Digital), Challenge, FFMA and VUCC, filled in from LoTW,
  with worked (W) and paper-card (✓\*) marks from your logger's ADIF.
- **Alarms** in the style of HamAlert, spoken alerts (with a Mute button), a Watch list, a Block list
  (calls, spotters, skimmers, nodes, comment words) and a spot **History** per call.
- **CQ DX Marathon** tab (countries + CQ zones worked this year, DXCC entities only), with the
  **Marathon Challenge** (the same counted on each of 80-10 m) and highlights for what you still need.
- **New confirmations** after each LoTW sync (call, date, what it filled), and the LoTW downloads kept
  as ADIF in `userdata\lotw`.
- **Phone alerts** by Telegram (your own bot) or ntfy, with a repeat limit per call and band.
- **Your cluster node** made easy: tick the bands and hours it sends, send spots, read WWV and WCY,
  and type any command.
- Backups, settings carried over on upgrade, and a portable `userdata` folder beside the app.

## For testers

Download the latest `LRspots-...-windows.zip` from the
[Releases](../../releases) page. Right-click it, choose **Extract All**, then run
`lrspots.exe` from the folder you extracted to. Don't run it from inside the zip: it
needs the files next to it (a "battery_plus plugin is missing" error means it was started
without them).

On first start the app asks for your callsign, grid and cluster server, downloads CTY.DAT, and offers
to sync with LoTW. Later: **Settings > Data > Get latest CTY.DAT** (or **Load from file...** when a
VPN blocks the download), **Sync LoTW...** and **Import ADIF...**.

Windows may show a blue "Windows protected your PC" box because the app isn't code-signed.
Click **More info**, then **Run anyway**.

Linux (a test version, from 0.9.30): download `LRspots-...-linux-x64.tar.gz`, unpack it and
run `LRspots/lrspots`; see [Is there a Linux version?](docs/FAQ.md#is-there-a-linux-version).

Questions about LoTW sync, upgrading, backups or where your files are: see the
[FAQ](docs/FAQ.md). Bugs and ideas: [Issues](../../issues).

## Layout

```
src/
  main.py              Flet app entry point
  engine/              filter engine: no UI, fully tested
    spot.py            Spot record
    bandplan.py        freq -> band, mode guess
    triggers.py        HamAlert-style triggers (JSON)
    matcher.py         FilterEngine: hits + alerts with cooldown
    dxcc.py            ARRL DXCC list (340 current / 62 deleted)
    cty.py             CTY.DAT lookup tied to ARRL codes
    enrich.py          raw spot -> band, mode, DXCC, continent, zones
    geo.py             grid squares, bearing and distance
    needs.py           status tag names (new_dxcc, new_band_dxcc, new_ffma_grid, ...)
    adif.py            ADIF parser (reads fields by declared length)
    logbook.py         worked/confirmed DXCC, bands, modes, grids, Marathon; ADIF import, paper cards
    fills.py           what a LoTW sync newly confirmed, and the QSO behind each
    accounts.py        award accounts for grid credit (VUCC, FFMA)
    status.py          NeedsProvider: logbook + spot -> needs tags
    data/              dxcc_entities.json, cty_to_dxcc.json, ffma_grids.json (488)
  app/                 the app's logic, no UI (tested)
    controller.py      spots -> table rows: colours, pinning, keep time, alert labels
    runtime.py         start-up loading
    starter_triggers.py  built-in alarms: ATNO, Watch, Voice, Challenge, FFMA, VUCC
    alerts.py          the Alarms tab's form <-> triggers, priority order
    watchlist.py, blocklist.py, history.py   Watch list, Block list, spot history files
    whats_new.py       What's new after an upgrade, from src/assets/whats_new.md
    dxbm.py, bandtime.py   cluster node band and time filters (Ask / Tell)
    spot_command.py, entity_search.py, columns.py, sorting.py, band_colors.py
  services/            the parts that talk to the outside world
    cluster.py         telnet cluster client: CC11 + "DX de" lines, auto-reconnect
    cluster_log.py     the Cluster Log file
    clusters.py        CC Cluster servers for Settings: weekly from the repo copy (tools/update_clusters.py)
    lotw.py            LoTW report download + incremental sync (never logs the password)
    lotw_users.py      who uses LoTW
    credentials.py     LoTW and cluster logins in Windows Credential Manager (keyring)
    settings.py        settings, and the userdata folder beside the app
    userfiles.py       the data folder's files, and moving older layouts over
    backup.py          backups, restore, and finding an earlier copy's settings
    cty_update.py      downloads (or loads from a file) and checks the current CTY.DAT
    speech.py          spoken alerts (Windows speech), mute
    notify.py          phone alerts: Telegram, ntfy (and WhatsApp via CallMeBot, off for now), repeat limit
    lotw_files.py      userdata\lotw: each LoTW download, all confirmations in one ADIF, new confirmations
    sun.py, solar.py   sunrise/sunset at your grid; SFI/SN/A/K from N0NBH
    wwv.py             WWV / WCY reports from the cluster
    updates.py         checks GitHub for a newer release
  ui/                  Flet screens: one file per tab, plus app.py (layout, Settings) and setup.py
tests/                 pytest suite
tools/watch.py         live spots through the engine, in the terminal
tools/lotw_sync.py     download LoTW into the logbook
tools/build_dxcc.py    rebuilds the DXCC table from the ARRL list
tools/update_clusters.py  rebuilds the cluster server list (see below)
tools/downloads.ps1    release download counts from GitHub (-Log keeps a history)
tools/release_notes.py  a release's notes: its What's new section (src/assets/whats_new.md) + install note
bench.py               engine speed test
docs/                  the website (www.lrspots.com, GitHub Pages) and the FAQ
.github/workflows/     tests on every push; Windows release on every version tag
```

## Development

Needs [uv](https://docs.astral.sh/uv/). It installs Python and every dependency for you.

```
uv run --group dev pytest        # run the tests
uv run python src/main.py        # run the app
uv run python bench.py           # engine speed test

# download your LoTW data (first time: full download)
uv run python tools/lotw_sync.py --call N4LR --home-grid EM50 --cty path\to\cty.dat --full

# watch live spots, tagged and matched against triggers.example.json
uv run python tools/watch.py --call N4LR-22 --cty path\to\cty.dat
```

## Making a release

Releases are built by GitHub, not on your PC.

1. Bump `APP_VERSION` in `src/ui/app.py` (and `version` in `pyproject.toml`).
2. Add a `## <version>` section at the top of `src/assets/whats_new.md`: a few lines on
   what's new. The app shows it once after the upgrade, and the release page starts with it.
   (A test fails if the current version has no section.)
3. Commit and push.
4. Tag the commit and push the tag:
   ```
   git tag v0.9.23-beta.1
   git push origin v0.9.23-beta.1
   ```
5. Wait about 15 minutes. The **Releases** page will have `LRspots-v0.9.23-beta.1-windows.zip`,
   with What's new and the install notes on top, and then `LRspots-v0.9.23-beta.1-linux-x64.tar.gz`
   (the Linux build runs after the Windows one; if it fails, the Windows release is still there). You don't need to create the release yourself.
   Tags with a `-` (like `-beta.1`) are marked as pre-releases.

To test a build without publishing it, go to **Actions**, open **Release (Windows and Linux)**, and
click **Run workflow**. The zip and the .tar.gz appear under that run's artifacts.

### Refreshing the cluster server list

The app downloads `src/services/data/clusters.json` from this repo once a week.
To refresh it (every month or two is plenty): open
https://dxcluster.info/telnet/DXCLUSTER.htm in your browser, wait for the list,
save it with Ctrl+S ("Webpage, HTML only"), then run

```
uv run python tools/update_clusters.py %USERPROFILE%\Downloads\DXCLUSTER.htm
```

and commit and push `src/services/data/clusters.json`. No new release needed:
every copy of the app picks it up within a week.

Building on your own PC (`uv run flet build windows`) is optional. It needs Visual Studio 2022
with the "Desktop development with C++" workload, plus Windows Developer Mode.

## Trigger rules

- Fields are **AND**ed. Inside a field, `any` is **OR** and `none` excludes.
- An empty list means no restriction.
- If a spot value is unknown (`None`), `any` fails and `none` passes.
- Bad triggers raise `TriggerError` when loaded, never mid-contest.
- `cooldown_min` plus `cooldown_key` (default call+band+mode) stop repeated alerts.
  Rows still show as hits during a cooldown.

Fields: `dx_call`, `spotter`, `dx_grid` (wildcards `* ? [..]`); `band`, `source`, `mode`,
`mode_group`, `dx_cont`, `spotter_cont`; `dx_dxcc`, `spotter_dxcc`, `dx_cq`, `spotter_cq`,
`dx_itu`, `spotter_itu` (numbers); `freq_khz` (`[[lo, hi], ...]`); `comment` (regex);
`needs` (status tags).

`source` is set automatically: `rbn` if the spotter ends in `-#` (skimmer), otherwise `cluster`.

## DXCC: why the count is now right

- What counts is the **ARRL list**: 340 current entities. Codes are the ARRL numbers, the same ones LoTW and ADIF use.
- CTY.DAT has **346** entries. 6 of them are WAE-only (Sicily, African Italy, Shetland, Bear Island,
  European Turkey, Vienna Intl Ctr), and these are *not* DXCC entities. They keep their own name and zones
  for display, but they report the parent DXCC code (Italy, Scotland, Svalbard, Turkey, Austria).
- CTY.DAT has no entity numbers. `data/cty_to_dxcc.json` ties each CTY.DAT name to its ARRL code.
  A test checks that the result is exactly the 340 current codes, with no duplicates, and that the
  continents agree with ARRL.
- If a new CTY.DAT renames an entity, `CtyDat.unmapped` lists it, so it shows up as an error.
  Fix it by adding the new name to `cty_to_dxcc.json`.
- Count DXCC worked or confirmed as **distinct current codes**, never as CTY.DAT names.
- Keep CTY.DAT current (country-files.com). Bouvet, Peter I and many DXpedition calls only
  resolve through exact-call entries.

## Needs tags

| Tag | Meaning |
|---|---|
| `new_dxcc` | entity never worked (all-time new one) |
| `unconfirmed_dxcc` | worked but not confirmed |
| `new_band_dxcc` | not confirmed on this band (Challenge slot) |
| `new_mode_dxcc` | not confirmed on this mode group (CW / PHONE / DIGI) |
| `worked_mode_dxcc` | ...but worked on this mode group (the "- W" in "ATNO CW - W") |
| `new_grid` / `new_band_grid` | grid not confirmed on any band / on this band (VUCC) |
| `new_ffma_grid` | 6m, one of the 488 FFMA grids, not confirmed |
| `new_marathon_dxcc` / `new_marathon_zone` | not worked yet this calendar year |

"Confirmed" means LoTW, a DXCC credit (paper or LoTW), or a paper card in your ADIF import
(`QSL_RCVD` Y or V). Without paper cards, DXCC totals match the **Total (Current)** column of
LoTW's DXCC page; the tabs' headers say how many come from paper cards.

Grid credit (VUCC, FFMA) is per **award account**, like LoTW's VUCC accounts: a name such as
`N4LR-EM50`, a callsign and the grid(s) you operated from. The logbook stores grids by the grid you
were in, so switching accounts needs no new download. Paper cards in your ADIF count for grids
too (`GRIDSQUARE` or `VUCC_GRIDS`, by `MY_GRIDSQUARE`). **Compare with LoTW...** on the FFMA and
VUCC tabs shows which grids differ from a list pasted from LoTW. Grids only count from your home
grid if one is set.

## App data folder

Everything lives in a `userdata` folder beside the app (beside the `.exe` for a
release, or in the project folder when run from source), one file per kind of
thing: `settings.json`, `alerts.json`, `watch.json`, `blocks.json`,
`logbook.json`, plus `cty.dat`, the downloaded lists, the Cluster Log and the spot history
(`history\watch`, `history\alarm`: a CSV per call). Each copy of the app has
its own data, and deleting the app's folder removes it all. (Before 0.9.13 the
alarms and watch list shared `triggers.json` and the block list was inside
`settings.json`; the first start of 0.9.13 splits them, after a backup.)

Up to 0.9.23 this was the `data` folder, which Flutter also uses for its own
files (`app.so`, `icudtl.dat`, `flutter_assets`). The first start of 0.9.24
moves your files from `data` to `userdata` (settings.json last, so a move cut
short finishes on the next start) and logs what it moved in `app.log`.
Flutter's files stay in `data`.

A new version is usually unzipped into a new folder of its own. When it starts
with an empty `userdata` folder and earlier copies of the app sit in folders beside
it (or it was unzipped inside an earlier copy's folder), it offers to copy one of
them over (you pick which if there are several):
settings, alarms, watch list, block list, LoTW log and spot history. It finds an
earlier copy's files in its `userdata` folder, or in `data` for 0.9.23 and earlier. The earlier copy is left
as it is.

**Backups:** Settings > Data > *Back up now* saves your settings, alarms, watch
list, block list and LoTW log in one zip in `Documents\N4LR DX Client backups`.
*Restore...* lists those backups; pick one, then tick what to put back (all of
it by default). What you had is backed up first, then the app closes so it
starts with what you restored. Backups from before 0.9.13 restore part by part
too.

If the app's folder can't be written to (for example under Program Files) it
falls back to `%APPDATA%\N4LR-DX-Client`. The LoTW and cluster passwords are kept
in Windows Credential Manager, not in a file, so they aren't in backups.

## Ideas and open work

- Chat with other stations through the cluster's TALK command, in a proper window.
- Linux build: done as a test version in 0.9.30 ([issue 3](../../issues/3)); [user files in their own folder](../../issues/6).

## Data credits

- ARRL DXCC List (March 2019 edition; Swaziland renamed Kingdom of Eswatini).
- CTY.DAT by AD1C / country-files.com. `tests/data/cty_sample.dat` is an old copy used for tests only.
- FFMA grid list (488) from the ARRL.
- CTY name -> DXCC code table derived from pyhamtools (MIT), with fixes for Bear Island (Svalbard 259),
  Vienna Intl Ctr (Austria 206), Cape Verde and Tristan da Cunha.
