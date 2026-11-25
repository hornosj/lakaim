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

    # ------------------------------------------------- gravações de partida

    REC_RE = re.compile(r"^rec-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")
    REC_FILES = ("manifest.json", "mouse.parquet", "enemies.parquet", "screen.parquet", "screen_stats.json",
                 "capture_stats.json")

    @property
    def recordings_dir(self) -> Path:
        d = self.root / "recordings"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def recording_dir(self, rid: str) -> Path | None:
        if not self.REC_RE.match(rid or ""):
            return None
        d = self.recordings_dir / rid
        return d if d.exists() else None

    def new_recording(self, meta: dict) -> str:
        import secrets

        rid = "rec-" + time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
        d = self.recordings_dir / rid
        d.mkdir()
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return rid

    def recording_ids(self) -> list[str]:
        return sorted((p.name for p in self.recordings_dir.iterdir() if self.REC_RE.match(p.name)), reverse=True)

    def duels(self, rid: str) -> dict | None:
        d = self.recording_dir(rid)
        if d is None or not (d / "duels.json").exists():
            return None
        return json.loads((d / "duels.json").read_text(encoding="utf-8"))

    # -------------------------------------------------- cenários gerados

    @property
    def generated_dir(self) -> Path:
        d = self.root / "generated"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save_generated(self, spec: dict) -> None:
        (self.generated_dir / f"{spec['id']}.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")

    def generated(self) -> list[dict]:
        specs = [json.loads(p.read_text(encoding="utf-8")) for p in self.generated_dir.glob("gerado-*.json")]
        return sorted(specs, key=lambda s: s.get("source", {}).get("created_at", ""), reverse=True)

    def variants(self) -> list[dict]:
        """As variações de mapas do KovaaK's que o coach criou (create_map_variant), a mais nova primeiro."""
        return list(reversed(self._read("kvk_variants.jsonl")))

    def add_variant(self, item: dict) -> None:
        self._append("kvk_variants.jsonl", item)

    def faisca_equilibrium(self) -> float | None:
        """O equilíbrio da Faísca adaptativa mais recente (a 'pontuação' que o gerador usa)."""
        for sid in self.session_ids():
            a = self.analysis(sid)
            if a and a.get("scenario") == "faisca-adaptativo" and (a.get("adaptive") or {}).get("equilibrium"):
                return float(a["adaptive"]["equilibrium"])
        return None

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
