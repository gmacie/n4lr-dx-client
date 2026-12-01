"""N4LR spot filter engine.

Pure logic, no UI: a Spot goes in, the list of matching triggers and the
alerts that survived their cooldown come out.
"""

from .spot import Spot
from .bandplan import band_for, guess_mode, enrich_basic
from .triggers import Trigger, TriggerError, load_triggers, save_triggers
from .matcher import FilterEngine, MatchResult, Alert
from .dxcc import DxccList, Entity, default_list
from .cty import CtyDat, Lookup, clean_call
from .enrich import enrich
from .adif import parse_adif
from .accounts import Account
from .logbook import Logbook, CHALLENGE_BANDS
from .status import NeedsProvider, ffma_grids
from . import needs

__all__ = [
    "Spot",
    "band_for",
    "guess_mode",
    "enrich_basic",
    "Trigger",
    "TriggerError",
    "load_triggers",
    "save_triggers",
    "FilterEngine",
    "MatchResult",
    "Alert",
    "needs",
    "DxccList",
    "Entity",
    "default_list",
    "CtyDat",
    "Lookup",
    "clean_call",
    "enrich",
    "parse_adif",
    "Account",
    "Logbook",
    "CHALLENGE_BANDS",
    "NeedsProvider",
    "ffma_grids",
]
