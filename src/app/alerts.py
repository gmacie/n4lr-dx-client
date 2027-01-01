"""User alerts: the editor's form <-> engine Triggers.

The Alarms tab (called Alerts before 0.9.14) edits AlertForm objects; they're stored as ordinary
triggers in alerts.json, with ids starting "user-". The five built-in
triggers (Watch, Voice, Challenge, FFMA, VUCC) are not shown there.

Priority, used for a row's colour when a spot matches several: Watch,
Voice, then the user's alerts in their Alerts-tab order, then Challenge,
FFMA and VUCC. `order` keeps the trigger list in that order.

Every condition in a form is ANDed with the others; inside one condition
any ticked value matches (OR). Nothing ticked means "any".
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from engine import Trigger, TriggerError
from engine.states import filter_code

USER_PREFIX = "user-"
# which colour wins on a row: the first match in this order. Any ATNO first,
# ahead of Watch and your own alarms (since 0.9.20).
TOP = ("atno", "atno_mode", "watch", "voice")
BOTTOM = ("challenge", "was", "marathon", "marathon_challenge", "ffma", "vucc")

BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m", "4m", "2m")
CONTINENTS = ("NA", "SA", "EU", "AF", "AS", "OC", "AN")

# editor's mode choices -> the spot modes they cover
MODE_CHOICES: dict[str, tuple[str, ...]] = {
    "CW": ("CW",),
    "Phone": ("SSB", "FM", "AM"),
    "FT8": ("FT8",),
    "FT4": ("FT4",),
    "RTTY": ("RTTY",),
    "Other digital": ("PSK", "JT65", "MSK144", "Q65", "DIGI"),
}

# editor's needs choices -> needs tags
NEED_CHOICES: dict[str, str] = {
    "New DXCC (never worked)": "new_dxcc",
    "Unconfirmed DXCC": "unconfirmed_dxcc",
    "New band DXCC": "new_band_dxcc",
    "New mode DXCC": "new_mode_dxcc",
    "Needed state (WAS)": "new_state",
    "New Marathon country (this year)": "new_marathon_dxcc",
    "New Marathon zone (this year)": "new_marathon_zone",
    "New Marathon Challenge band country": "new_marathon_band_dxcc",
    "New Marathon Challenge band zone": "new_marathon_band_zone",
    "New band state (WAS)": "new_band_state",
}

SOURCES = {"any": "Any spots", "cluster": "Human spots only", "rbn": "RBN (skimmer) only"}

# alert colours: chosen not to look like the built-ins (yellow, orange, red, cyan, blue)
PALETTE: dict[str, str] = {
    "Green": "#66BB6A",
    "Teal": "#26A69A",
    "Orange": "#FF7043",
    "Pink": "#EC407A",
    "Indigo": "#5C6BC0",
    "Lime": "#D4E157",
    "Brown": "#8D6E63",
    "Grey": "#78909C",
}


@dataclass
class AlertForm:
    name: str = "New alert"
    enabled: bool = True
    calls: list[str] = field(default_factory=list)  # wildcards: VP8*, 3Y0?
    not_calls: list[str] = field(default_factory=list)  # D2UY also hides D2UY/P, EA8/D2UY
    not_prefixes: list[str] = field(default_factory=list)  # 5H, CN, CT3, EA8
    entities: list[int] = field(default_factory=list)  # ARRL DXCC codes
    dx_cont: list[str] = field(default_factory=list)
    spotter_cont: list[str] = field(default_factory=list)
    bands: list[str] = field(default_factory=list)
    modes: list[str] = field(default_factory=list)  # keys of MODE_CHOICES
    cq_zones: list[int] = field(default_factory=list)  # DX station's CQ zone, 1-40
    grids: list[str] = field(default_factory=list)  # DX grid starts with: EM50, EM, FN3?
    states: list[str] = field(default_factory=list)  # DX station's US state / VE province: VT, NH
    needs: list[str] = field(default_factory=list)  # needs tags
    time_from: str = ""  # "2200" UTC; both blank = any time
    time_to: str = ""  # "0600": a window may cross midnight
    source: str = "any"  # any | cluster | rbn
    comment_words: list[str] = field(default_factory=list)
    color: str = PALETTE["Green"]
    bold: bool = False
    show_always: bool = True
    voice: bool = False
    voice_text: str = "{call} on {band}"
    history: bool = False  # save its spots in data/history/alarm (History tab)
    notify: bool = False  # send it to your phone (Settings > Notifications)
    repeat_min: float = 10.0
    id: str = ""

    # ---------------------------------------------------------------- checks

    def has_condition(self) -> bool:
        return any([self.calls, self.entities, self.dx_cont, self.spotter_cont, self.bands, self.modes, self.cq_zones, self.grids,
                    self.states, self.needs, self.source != "any", self.comment_words, self.time_from])

    def problems(self) -> list[str]:
        out = []
        if not self.name.strip():
            out.append("Give the alarm a name")
        if not self.has_condition():
            out.append("Choose at least one condition (otherwise every spot would match)")
        for c in self.calls + self.not_calls:
            if not re.fullmatch(r"[A-Z0-9/*?]+", c):
                out.append(f"'{c}' isn't a callsign or pattern (letters, digits, / * ?)")
        for g in self.grids:
            if not re.fullmatch(r"[A-R]{2}(\d{2}([A-X]{2})?)?|[A-R?*]{2}[\d?*]{0,2}[A-X?*]{0,2}", g):
                out.append(f"'{g}' isn't a grid square like EM50 or EM")
        for st in self.states:
            if not filter_code(st):
                out.append(f"'{st}' isn't a US state or Canadian province (two letters, like VT or ON)")
        if any(not 1 <= z <= 40 for z in self.cq_zones):
            out.append("CQ zones are 1 to 40")
        if bool(self.time_from) != bool(self.time_to):
            out.append("Give both times (From and To), or leave both blank")
        for t in (self.time_from, self.time_to):
            if t and not _hhmm_ok(t):
                out.append(f"'{t}' isn't a UTC time like 2200 or 0630")
        if self.time_from and self.time_from == self.time_to:
            out.append("From and To are the same time; leave both blank for any time")
        for p in self.not_prefixes:
            if not re.fullmatch(r"[A-Z0-9]+", p):
                out.append(f"'{p}' isn't a prefix (letters and digits, e.g. EA8)")
        if self.voice and not self.voice_text.strip():
            out.append("Enter what to say, e.g. {call} on {band}")
        if self.repeat_min < 0:
            out.append("Repeat minutes can't be negative")
        return out

    # ---------------------------------------------------------------- convert

    def to_trigger(self) -> Trigger:
        cond: dict = {}
        if self.calls:
            cond["dx_call"] = {"any": list(self.calls)}
        if self.not_calls:
            cond["dx_base_call"] = {"none": list(self.not_calls)}
        if self.not_prefixes:
            cond["dx_prefix"] = {"none": list(self.not_prefixes)}
        if self.entities:
            cond["dx_dxcc"] = {"any": list(self.entities)}
        if self.dx_cont:
            cond["dx_cont"] = {"any": list(self.dx_cont)}
        if self.spotter_cont:
            cond["spotter_cont"] = {"any": list(self.spotter_cont)}
        if self.bands:
            cond["band"] = {"any": [b for b in BANDS if b in self.bands]}
        if self.cq_zones:
            cond["dx_cq"] = {"any": sorted(set(self.cq_zones))}
        if self.grids:  # "starts with": EM50 also matches EM50ab
            cond["dx_grid"] = {"any": [g if g.endswith("*") else g + "*" for g in self.grids]}
        if self.states:  # DC spots count as Maryland for WAS, but match DC here
            cond["dx_state"] = {"any": sorted(set(self.states))}
        if self.modes:
            cond["mode"] = {"any": [m for k in MODE_CHOICES if k in self.modes for m in MODE_CHOICES[k]]}
        if self.needs:
            cond["needs"] = {"any": list(self.needs)}
        if self.time_from and self.time_to:
            a, b = int(self.time_from), int(self.time_to)
            cond["utc_hhmm"] = {"any": [[a, b]] if a < b else [[a, 2359], [0, b]]}  # crosses midnight
        if self.source in ("cluster", "rbn"):
            cond["source"] = {"any": [self.source]}
        if self.comment_words:
            cond["comment"] = {"any": [r"\b" + re.escape(w) + r"\b" for w in self.comment_words]}
        actions: list[dict] = [{"type": "highlight", "color": self.color}]
        if self.bold:
            actions.append({"type": "bold"})
        if self.show_always:
            actions.append({"type": "show_always"})
        if self.voice:
            actions.append({"type": "voice", "text": self.voice_text.strip()})
        if self.history:
            actions.append({"type": "history"})
        if self.notify:
            actions.append({"type": "notify"})
        return Trigger(id=self.id or new_id(), name=self.name.strip(), enabled=self.enabled,
                       conditions=cond, actions=actions, cooldown_min=float(self.repeat_min))

    @classmethod
    def from_trigger(cls, t: Trigger) -> "AlertForm":
        c = t.conditions
        anyof = lambda k: list((c.get(k) or {}).get("any") or [])  # noqa: E731
        noneof = lambda k: list((c.get(k) or {}).get("none") or [])  # noqa: E731
        spot_modes = set(anyof("mode"))
        modes = [k for k, ms in MODE_CHOICES.items() if spot_modes & set(ms)]
        words = []
        for rx in anyof("comment"):
            m = re.fullmatch(r"\\b(.*)\\b", rx)
            words.append(re.sub(r"\\(.)", r"\1", m.group(1) if m else rx))
        src = anyof("source")
        tr = anyof("utc_hhmm")
        t_from = t_to = ""
        if len(tr) == 1:
            t_from, t_to = f"{int(tr[0][0]):04d}", f"{int(tr[0][1]):04d}"
        elif len(tr) == 2:
            t_from, t_to = f"{int(tr[0][0]):04d}", f"{int(tr[1][1]):04d}"
        acts = {a.get("type"): a for a in t.actions if isinstance(a, dict)}
        return cls(
            id=t.id, name=t.name, enabled=t.enabled,
            calls=[str(x).upper() for x in anyof("dx_call")],
            not_calls=[str(x).upper() for x in noneof("dx_base_call")],
            not_prefixes=[str(x).upper() for x in noneof("dx_prefix")],
            entities=[int(x) for x in anyof("dx_dxcc")],
            dx_cont=[str(x).upper() for x in anyof("dx_cont")],
            spotter_cont=[str(x).upper() for x in anyof("spotter_cont")],
            bands=[str(x).lower() for x in anyof("band")],
            modes=modes,
            cq_zones=sorted(int(z) for z in anyof("dx_cq")),
            grids=[str(g).upper().rstrip("*") for g in anyof("dx_grid")],
            states=[str(x).upper() for x in anyof("dx_state")],
            needs=anyof("needs"),
            time_from=t_from, time_to=t_to,
            source=src[0] if len(src) == 1 and src[0] in ("cluster", "rbn") else "any",
            comment_words=words,
            color=(acts.get("highlight") or {}).get("color") or PALETTE["Green"],
            bold="bold" in acts,
            show_always="show_always" in acts,
            voice="voice" in acts,
            voice_text=(acts.get("voice") or {}).get("text") or "{call} on {band}",
            history="history" in acts,
            notify="notify" in acts,
            repeat_min=t.cooldown_min,
        )

    # ---------------------------------------------------------------- text

    def summary(self, entity_label=lambda code: str(code)) -> str:
        """One line for the alerts list: 'VP8* · 20m 17m · CW · New band DXCC'."""
        parts = []
        if self.calls:
            parts.append(" ".join(self.calls))
        if self.entities:
            names = [entity_label(e) for e in self.entities[:4]]
            parts.append(", ".join(names) + (f" +{len(self.entities) - 4}" if len(self.entities) > 4 else ""))
        if self.dx_cont:
            parts.append("DX in " + "/".join(self.dx_cont))
        if self.not_calls:
            parts.append("not " + " ".join(self.not_calls))
        if self.not_prefixes:
            parts.append("not " + " ".join(self.not_prefixes))
        if self.spotter_cont:
            parts.append("spotted in " + "/".join(self.spotter_cont))
        if self.bands:
            parts.append(" ".join(b for b in BANDS if b in self.bands))
        if self.modes:
            parts.append("/".join(self.modes))
        if self.cq_zones:
            parts.append("CQ " + format_zones(self.cq_zones))
        if self.grids:
            parts.append("grid " + " ".join(self.grids))
        if self.states:
            parts.append("state " + " ".join(self.states))
        if self.needs:
            rev = {v: k for k, v in NEED_CHOICES.items()}
            parts.append(", ".join(rev.get(n, n) for n in self.needs))
        if self.time_from:
            parts.append(f"{self.time_from}-{self.time_to}Z")
        if self.source != "any":
            parts.append(SOURCES[self.source])
        if self.comment_words:
            parts.append("comment: " + ", ".join(self.comment_words))
        return " · ".join(parts) or "(no conditions)"


def parse_zones(text: str) -> list[int] | str:
    """'3, 4, 14-16' -> [3, 4, 14, 15, 16]; an error message if it can't be read."""
    zones: set[int] = set()
    for part in re.split(r"[\s,;]+", (text or "").strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d{1,2})(?:-(\d{1,2}))?", part)
        if not m:
            return f"'{part}' isn't a CQ zone or range (e.g. 3, 14-16)"
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if not (1 <= a <= 40 and 1 <= b <= 40) or b < a:
            return f"'{part}': CQ zones are 1 to 40"
        zones.update(range(a, b + 1))
    return sorted(zones)


def format_zones(zones: list[int]) -> str:
    """[3, 4, 14, 15, 16] -> '3, 4, 14-16'."""
    out, run = [], []
    for z in sorted(set(zones)):
        if run and z == run[-1] + 1:
            run.append(z)
            continue
        if run:
            out.append(f"{run[0]}-{run[-1]}" if len(run) > 2 else ", ".join(map(str, run)))
        run = [z]
    if run:
        out.append(f"{run[0]}-{run[-1]}" if len(run) > 2 else ", ".join(map(str, run)))
    return ", ".join(out)


def _hhmm_ok(t: str) -> bool:
    return bool(re.fullmatch(r"\d{4}", t)) and int(t[:2]) < 24 and int(t[2:]) < 60


def new_id() -> str:
    return USER_PREFIX + uuid.uuid4().hex[:8]


def is_user(t: Trigger) -> bool:
    return t.id.startswith(USER_PREFIX)


def split_words(text: str) -> list[str]:
    """'VP8*, 3Y0J  ft8' -> ['VP8*', '3Y0J', 'FT8'] (commas or spaces)."""
    return [w for w in re.split(r"[\s,;]+", (text or "").strip().upper()) if w]


def order(triggers: list[Trigger]) -> list[Trigger]:
    """ATNO, ATNO MODE, Watch, Voice, user alerts (kept in their order),
    Challenge, FFMA, VUCC, then anything else."""
    by_id = {t.id: t for t in triggers}
    top = [by_id[i] for i in TOP if i in by_id]
    bottom = [by_id[i] for i in BOTTOM if i in by_id]
    users = [t for t in triggers if is_user(t)]
    rest = [t for t in triggers if t.id not in TOP + BOTTOM and not is_user(t)]
    return top + users + bottom + rest


def user_forms(triggers: list[Trigger]) -> list[AlertForm]:
    return [AlertForm.from_trigger(t) for t in triggers if is_user(t)]


def with_user_alerts(triggers: list[Trigger], forms: list[AlertForm]) -> list[Trigger]:
    """Replace the user alerts with `forms` (in that order), keeping the built-ins."""
    built_in = [t for t in triggers if not is_user(t)]
    new = []
    for f in forms:
        t = f.to_trigger()
        f.id = t.id
        new.append(t)
    return order(built_in + new)


def validate(form: AlertForm) -> list[str]:
    """Form problems, plus anything the engine itself rejects."""
    problems = form.problems()
    if not problems:
        try:
            form.to_trigger()  # Trigger compiles its conditions when made
        except TriggerError as e:
            problems.append(str(e))
    return problems
