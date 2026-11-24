"""O que o agente lembra, no disco (no Sprite, o disco persiste e dorme junto).

    <data>/sessions/<id>/session.json   a sessão crua do trainer
    <data>/sessions/<id>/analysis.json  as medidas
    <data>/sessions/<id>/coach.json     a leitura do coach (status + texto)
    <data>/memory.jsonl                 notas duráveis sobre o jogador
    <data>/chat.jsonl                   a conversa
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

ID_RE = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")
_lock = threading.Lock()


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)

    # ---------------------------------------------------------- sessões

    @property
    def sessions_dir(self) -> Path:
        d = self.root / "sessions"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def session_dir(self, sid: str) -> Path | None:
        if not ID_RE.match(sid or ""):
            return None
        d = self.sessions_dir / sid
        return d if d.exists() else None

    def save_session(self, sid: str, session: dict, analysis: dict) -> None:
        d = self.sessions_dir / sid
        d.mkdir()
        (d / "session.json").write_text(json.dumps(session), encoding="utf-8")
        (d / "analysis.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=1), encoding="utf-8")

    def analysis(self, sid: str) -> dict | None:
        d = self.session_dir(sid)
        if d is None or not (d / "analysis.json").exists():
            return None
        return json.loads((d / "analysis.json").read_text(encoding="utf-8"))

    def session_ids(self) -> list[str]:
        """Do mais novo para o mais velho."""
        return sorted((p.name for p in self.sessions_dir.iterdir() if ID_RE.match(p.name)), reverse=True)

    def coach(self, sid: str) -> dict | None:
        d = self.session_dir(sid)
        if d is None or not (d / "coach.json").exists():
            return None
        return json.loads((d / "coach.json").read_text(encoding="utf-8"))

    def set_coach(self, sid: str, status: str, text: str | None = None, error: str | None = None) -> None:
        d = self.sessions_dir / sid
        payload = {"status": status, "text": text, "error": error, "at": time.time()}
        (d / "coach.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    # ---------------------------------------------------------- memória

    def _append(self, name: str, item: dict) -> None:
        with _lock:
            with (self.root / name).open("a", encoding="utf-8") as f:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

    def _read(self, name: str) -> list[dict]:
        p = self.root / name
        if not p.exists():
            return []
        return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]

    def notes(self) -> list[dict]:
        return self._read("memory.jsonl")

    def add_note(self, text: str) -> dict:
        item = {"at": time.strftime("%Y-%m-%d %H:%M"), "text": text.strip()}
        self.root.mkdir(parents=True, exist_ok=True)
        self._append("memory.jsonl", item)
        return item

    def chat_history(self) -> list[dict]:
        return self._read("chat.jsonl")

    def add_chat(self, role: str, text: str) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self._append("chat.jsonl", {"at": time.strftime("%Y-%m-%d %H:%M"), "role": role, "text": text})
