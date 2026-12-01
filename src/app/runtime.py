"""Load everything the app needs at start-up, from the app data folder.

  settings.json   callsign, cluster, award accounts
  cty.dat         country file (copy the current one here from country-files.com)
  logbook.json    from LoTW sync
  triggers.json   created from the starter triggers on first run
  lotw-user-activity.csv   downloaded weekly

Missing pieces are reported in `problems`, never fatal: the app still
runs and shows spots, just without whatever is missing.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from engine import CtyDat, Logbook, NeedsProvider, Trigger, load_triggers, save_triggers
from services.lotw_users import LotwUsers
from services.settings import Settings, data_dir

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
    lotw_users: LotwUsers = field(default_factory=LotwUsers)
    problems: list[str] = field(default_factory=list)

    @property
    def triggers_path(self) -> Path:
        return self.folder / "triggers.json"

    @property
    def lotw_users_path(self) -> Path:
        return self.folder / "lotw-user-activity.csv"

    def save_triggers(self, triggers) -> None:
        save_triggers(self.triggers_path, triggers)


def load_runtime(folder: Path | None = None) -> Runtime:
    folder = folder or data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    problems: list[str] = []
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
        problems.append(f"No cty.dat in {folder}: DXCC columns and needs will be empty")

    logbook = needs = None
    lb_path = folder / "logbook.json"
    if lb_path.exists():
        try:
            logbook = Logbook.load(lb_path)
            logbook.account = settings.get_default_account() or logbook.account
            needs = NeedsProvider(logbook)
        except Exception as e:
            problems.append(f"logbook.json couldn't be read ({type(e).__name__})")
    else:
        problems.append("No LoTW logbook yet: run tools/lotw_sync.py (needed-spot colours stay off)")

    tpath = folder / "triggers.json"
    if tpath.exists():
        try:
            triggers = load_triggers(tpath)
        except Exception as e:
            problems.append(f"triggers.json has a problem: {e}. Using the starter triggers.")
            triggers = starter_triggers()
    else:
        triggers = starter_triggers()
        save_triggers(tpath, triggers)

    return Runtime(folder, settings, cty, logbook, needs, triggers, problems=problems)
