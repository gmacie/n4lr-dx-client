"""Spoken alerts.

On Windows the built-in voice (System.Speech) speaks through one
PowerShell process that stays running, so each alert is spoken at once
and nothing extra needs installing. Elsewhere `say` (macOS) or
`espeak` is used if present; otherwise alerts are only logged.

Callsigns are spelled out ("V P 8 P J") so the voice doesn't try to read
them as words; "/" is read as "stroke" and "20m" as "20 meters".
"""

from __future__ import annotations

import atexit
import base64
import logging
import tempfile
import queue
import shutil
import subprocess
import sys
import threading
from string import Formatter

log = logging.getLogger(__name__)

_PS_LOOP = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.Rate = 0
while ($true) {
  $line = [Console]::In.ReadLine()
  if ($line -eq $null) { break }
  if ($line.Length -gt 0) { $s.Speak($line) }
  [Console]::Out.WriteLine("done")
  [Console]::Out.Flush()
}
"""
MAX_BACKLOG = 4  # a burst of spots shouldn't leave it talking for minutes


def spell_call(call: str) -> str:
    out = []
    for ch in (call or "").upper():
        out.append("stroke" if ch == "/" else ch)
    return " ".join(out)


def say_band(band: str | None) -> str:
    if not band:
        return ""
    if band.endswith("cm"):
        return band[:-2] + " centimeters"
    if band.endswith("m"):
        return band[:-1] + " meters"
    return band


def alert_text(template: str, spot) -> str:
    """Fill "{call} on {band}" style templates from a spot."""
    values = {"call": spell_call(spot.dx_call), "band": say_band(spot.band),
              "mode": spot.mode or "", "freq": f"{spot.freq_khz:.1f}" if getattr(spot, "freq_khz", None) else ""}
    names = {f for _, f, _, _ in Formatter().parse(template) if f}
    text = template.format(**{n: values.get(n, "") for n in names})
    return " ".join(text.split())


class Speaker:
    """Speak lines in the background, one at a time, dropping the oldest
    when more than MAX_BACKLOG are waiting."""

    def __init__(self):
        self._q: queue.Queue[str] = queue.Queue()
        self._proc: subprocess.Popen | None = None
        self.muted = False  # the Mute button on Live Spots: alarms stay quiet, tests still speak
        self._cmd = self._find_backend()
        self.available = self._cmd is not None
        threading.Thread(target=self._run, name="speech", daemon=True).start()

    @staticmethod
    def _find_backend():
        if sys.platform == "win32":
            ps = shutil.which("powershell") or shutil.which("pwsh")
            if ps:
                enc = base64.b64encode(_PS_LOOP.encode("utf-16-le")).decode()
                return ("loop", [ps, "-NoProfile", "-NonInteractive", "-EncodedCommand", enc])
            return None
        if shutil.which("say"):  # macOS
            return ("each", ["say"])
        # Linux: espeak-ng is what current distros ship (often also as "espeak");
        # spd-say goes through speech-dispatcher, which desktops often have
        for name, args in (("espeak-ng", []), ("espeak", []), ("spd-say", ["--wait"])):
            if shutil.which(name):
                return ("each", [name, *args])
        return None

    def alert(self, text: str) -> None:
        """An alarm's voice: quiet while muted."""
        if self.muted:
            log.info("voice (muted): %s", text)
            return
        self.say(text)

    def set_muted(self, on: bool) -> None:
        """Mute stops at once: what's waiting is dropped and the current line is cut off."""
        self.muted = bool(on)
        log.info("voice alerts %s", "muted" if on else "on")
        if not on:
            return
        while True:
            try:
                self._q.get_nowait()
            except queue.Empty:
                break
        proc = self._proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()  # the speech loop starts it again for the next line
            except Exception:
                pass

    def say(self, text: str) -> None:
        log.info("voice: %s", text)
        if not self.available or not text:
            return
        while self._q.qsize() >= MAX_BACKLOG:
            try:
                self._q.get_nowait()
            except queue.Empty:
                break
        self._q.put(text.replace("\n", " "))

    def _run(self) -> None:
        while True:
            text = self._q.get()
            try:
                self._speak(text)
            except Exception:  # never let speech take the app down
                log.exception("speech failed")
                self._proc = None

    def _speak(self, text: str) -> None:
        kind, cmd = self._cmd
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        # run it from the temp folder, not the app's: a speech process left
        # behind would otherwise keep the app folder "in use", so Windows
        # wouldn't let you delete an old copy without admin rights
        cwd = tempfile.gettempdir()
        if kind == "each":
            subprocess.run(cmd + [text], check=False, creationflags=flags, cwd=cwd)
            return
        if self._proc is None or self._proc.poll() is not None:
            self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL, creationflags=flags, cwd=cwd,
                                          text=True, encoding="utf-8", bufsize=1)
            atexit.register(self.close)  # stopped when the app closes, not left running
        self._proc.stdin.write(text + "\n")
        self._proc.stdin.flush()
        if not self._proc.stdout.readline():  # wait until spoken; "" means it died
            self._proc = None

    def close(self) -> None:
        proc = self._proc
        if proc and proc.poll() is None:
            try:
                proc.stdin.close()
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
