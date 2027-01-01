"""Load everything the app needs at start-up, from the app data folder.

  settings.json   callsign, cluster, award accounts, display
  alerts.json     alerts (created from the starter triggers on first run)
  watch.json      the Watch tab's calls
  blocks.json     the Block tab's list
  cty.dat         country file (copy the current one here from country-files.com)
  logbook.json    from LoTW sync
  lotw-user-activity.csv   downloaded weekly

(Before 0.9.13: triggers.json held alerts + watch list, and the block list
was inside settings.json; services.userfiles.migrate splits them.)

Missing pieces are reported in `problems`, never fatal: the app still
runs and shows spots, just without whatever is missing.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from engine import CtyDat, Logbook, NeedsProvider, Trigger, load_triggers
from services.lotw_users import LotwUsers
from services.settings import Settings, data_dir

from services import userfiles
from .starter_triggers import starter_triggers

log = logging.getLogger(__name__)


@dataclass
class Runtime:
    folder: Path
    settings: Settings
    cty: CtyDat | None
    logbook: Logbook | None
    needs: NeedsProvider | None
    triggers: list[Trigger]
    blocks: dict = field(default_factory=lambda: dict(userfiles.EMPTY_BLOCKS))
    lotw_users: LotwUsers = field(default_factory=LotwUsers)
    problems: list[str] = field(default_factory=list)


    @property
    def lotw_users_path(self) -> Path:
        return self.folder / "lotw-user-activity.csv"

    def save_triggers(self, triggers) -> None:
        """Alerts to alerts.json, the Watch/Voice call lists to watch.json."""
        userfiles.save_alerts_and_watch(self.folder, list(triggers))

    def save_blocks(self, blocks: dict) -> None:
        self.blocks = dict(blocks)
        userfiles.save_blocks(self.folder, self.blocks)


def load_runtime(folder: Path | None = None) -> Runtime:
    folder = folder or data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    problems: list[str] = []
    if userfiles.needs_migration(folder):
        try:
            _backup_before_migrating(folder)
            userfiles.migrate(folder)
        except Exception as e:  # never stop the app; the old files are still there
            log.exception("splitting the data files failed")
            problems.append(f"Couldn't split the data files ({e}); using them as they are")
    settings = Settings.load(folder / "settings.json")

    cty = None
    cty_path = folder / "cty.dat"
    if cty_path.exists():
        try:
            cty = CtyDat(cty_path)
            if cty.unmapped:
                problems.append(f"cty.dat has entities with no DXCC number: {', '.join(cty.unmapped)}")
        except Exception as e:  # a corrupt file shouldn't stop the app
            problems.append(f"cty.dat couldn't be read ({type(e).__name__})")
    else:
        problems.append("No CTY.DAT yet: use Settings > Get latest CTY.DAT")

    logbook = needs = None
    lb_path = folder / "logbook.json"
    if lb_path.exists():
        try:
            logbook = Logbook.load(lb_path)
            logbook.account = settings.get_default_account() or logbook.account
            logbook.was_place = settings.was_place or None
            _states_from_lotw_file(folder, logbook, lb_path)
            _marathon_from_lotw_files(folder, logbook, lb_path)
            needs = NeedsProvider(logbook)
        except Exception as e:
            problems.append(f"logbook.json couldn't be read ({type(e).__name__})")
    else:
        problems.append("No LoTW logbook yet: use Settings > Sync LoTW (needed-spot colours stay off)")

    try:
        triggers = userfiles.load_alerts_and_watch(folder)
        if triggers is None and (folder / userfiles.OLD_TRIGGERS).exists():  # migration failed: read the old file
            triggers = load_triggers(folder / userfiles.OLD_TRIGGERS)
    except Exception as e:
        problems.append(f"alerts.json or watch.json has a problem: {e}. Using the starter alerts.")
        triggers = starter_triggers()
    if triggers is None:
        triggers = starter_triggers()
        userfiles.save_alerts_and_watch(folder, triggers)

    try:
        blocks = userfiles.load_blocks(folder)
    except Exception as e:
        problems.append(f"blocks.json has a problem: {e}. Starting with an empty block list.")
        blocks = dict(userfiles.EMPTY_BLOCKS)

    return Runtime(folder, settings, cty, logbook, needs, triggers, blocks=blocks, problems=problems)


def _backup_before_migrating(folder: Path) -> None:
    """A backup of the old layout, just in case, before splitting the files."""
    from services import backup  # noqa: PLC0415

    try:
        backup.make_backup(folder, backup.backup_dir(), note="before-0.9.13")
    except FileNotFoundError:
        pass  # nothing to back up


def _states_from_lotw_file(folder: Path, logbook: Logbook, lb_path: Path) -> None:
    """Once: the states of the LoTW confirmations already downloaded
    (lotw\\lotw-confirmations.adi), for a logbook synced before LRspots kept
    them. A full LoTW download gets any older ones."""
    if logbook.states_version >= 2:
        return
    from services import lotw_files  # noqa: PLC0415

    f = lotw_files.folder(folder) / lotw_files.MERGED
    # LoTW ones saved without a place (0.9.32 test builds) go; the file brings them back with one
    logbook.state_confirmed = {x for x in logbook.state_confirmed if x[2]}
    try:
        n = logbook.add_lotw_states(f.read_text(encoding="utf-8", errors="replace")) if f.exists() else 0
        logbook.states_version = 2
        logbook.save(lb_path)
        log.info("WAS: %d confirmed QSOs with a state from %s", n, f.name)
    except Exception:  # never stop the app over this
        log.exception("WAS: couldn't read the states from %s", f)


def _marathon_from_lotw_files(folder: Path, logbook: Logbook, lb_path: Path) -> None:
    """Once: the Marathon Challenge's bands from the LoTW downloads already
    saved (the confirmations file and the latest all-QSOs downloads), for a
    logbook from before the Challenge was counted."""
    if logbook.marathon_version >= 2:
        return
    from services import lotw_files  # noqa: PLC0415

    base = lotw_files.folder(folder)
    files = [base / lotw_files.MERGED, *sorted((base / lotw_files.DOWNLOADS).glob("*.adi"))]
    n = 0
    try:
        for f in files:
            if f.exists():
                n += logbook.add_lotw_marathon(f.read_text(encoding="utf-8", errors="replace"))
        logbook.marathon_version = 2
        logbook.save(lb_path)
        log.info("Marathon: %d QSOs read again from the saved LoTW files for the Challenge", n)
    except Exception:  # never stop the app over this
        log.exception("Marathon: couldn't read the saved LoTW files")
