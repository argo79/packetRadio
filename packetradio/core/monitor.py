"""Monitor live del log Direwolf: tail incrementale + classificazione righe."""
from __future__ import annotations

import re
from pathlib import Path

from . import process

_RX_RE = re.compile(r"^\[\d+(?:\.\d+)?\]")
_ERR = ("error", "missing", "failed", "invalid", "write error", "could not", "unable")

# colori (hex) per tipo di riga
COLORS = {"rx": "#00ff9c", "tx": "#ff7a00", "err": "#ff2e4d", "info": "#37503a"}
LABELS = {"rx": "RX", "tx": "TX", "err": "ERR", "info": "INFO"}


def sources() -> dict:
    """Mappa nome-sorgente -> path del log del rispettivo tool."""
    from pathlib import Path
    home = Path.home()
    return {
        "direwolf": process.DW_LOG,
        "pat": home / ".local" / "state" / "pat" / "pat.log",
        "rnsd": process.LOG_DIR / "rnsd.log",
        "yaac": process.LOG_DIR / "yaac.log",
    }


def classify(line: str) -> str:
    """Tipo di riga: rx (ricevuto), tx (trasmesso), err (errore), info."""
    low = line.lower()
    if any(k in low for k in _ERR):
        return "err"
    if line.startswith("[0L]"):
        return "tx"
    if _RX_RE.match(line) and ">" in line:
        return "rx"
    return "info"


class LogTail:
    """Legge le nuove righe di un file di log (tipo tail -f, senza bloccare)."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else process.DW_LOG
        self._pos = 0
        self._ino = None

    def last_lines(self, n: int = 200) -> list[str]:
        try:
            st = self.path.stat()
            text = self.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        self._ino = st.st_ino
        self._pos = st.st_size
        return text.splitlines()[-n:]

    def read_new(self) -> list[str]:
        try:
            st = self.path.stat()
        except OSError:
            return []
        if self._ino is None:
            self._ino = st.st_ino
            self._pos = st.st_size
            return []
        if st.st_ino != self._ino or st.st_size < self._pos:
            self._ino = st.st_ino
            self._pos = 0
        if st.st_size == self._pos:
            return []
        try:
            with open(self.path, "r", encoding="utf-8", errors="replace") as f:
                f.seek(self._pos)
                data = f.read()
                self._pos = f.tell()
        except OSError:
            return []
        return data.splitlines()
