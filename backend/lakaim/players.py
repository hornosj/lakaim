"""Lakaim players: each one signs in with a PERSONAL CODE and has their own
folder (sessions, coach memory, chat, recordings, generated scenarios).

    <data>/players.json             the registry: id, name, code sha256, owner?, revoked?
    <data>/players/<id>/...          everything of the player (the same layout as the Store)

The code is never stored, only its sha256; the comparison is constant-time.
The OWNER (who pays for the Claude credits) creates and revokes the guests'
codes. The owner is created from the sha256 in LAKAIM_OWNER_CODE_SHA256 and, when
created, inherits the old data that was loose in the root (from before players existed).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/l/i: easy to read out loud
CODE_LEN = 20
LEGACY = ("sessions", "recordings", "generated", "memory.jsonl", "chat.jsonl")
_lock = threading.Lock()


def code_hash(code: str) -> str:
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower().strip())
    s = s.strip("-")[:24] or "player"
    return f"{s}-{secrets.token_hex(2)}"


@dataclass
class Player:
    id: str
    name: str
    owner: bool
    created: str
    demo: bool = False
    guest: bool = False  # an account of its own per browser, created without a code (ADR 0017)


class Registry:
    def __init__(self, data: Path):
        self.data = Path(data)
        self.file = self.data / "players.json"

    def _load(self) -> dict:
        if not self.file.exists():
            return {"players": {}}
        return json.loads(self.file.read_text(encoding="utf-8"))

    def _save(self, reg: dict) -> None:
        self.data.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.file)

    def folder(self, pid: str) -> Path:
        if not ID_RE.match(pid):
            raise ValueError("invalid player id")
        return self.data / "players" / pid

    def any(self) -> bool:
        return bool(self._load()["players"])

    def resolve(self, code: str | None) -> Player | None:
        if not code:
            return None
        h = code_hash(code)
        found = None
        for pid, p in self._load()["players"].items():
            # compares all of them, in constant time, so it doesn't leak which prefix matched
            if hmac.compare_digest(p["code_sha256"], h) and not p.get("revoked"):
                found = Player(pid, p["name"], bool(p.get("owner")), p.get("created", ""), bool(p.get("demo")),
                               bool(p.get("guest")))
        return found

    def create(self, name: str, owner: bool = False, code_sha256: str | None = None) -> tuple[Player, str | None]:
        """Creates the player. Returns the plain code ONCE (None if only the hash was given)."""
        name = (name or "").strip()[:40] or "Player"
        code = None if code_sha256 else new_code()
        with _lock:
            reg = self._load()
            pid = _slug(name)
            while pid in reg["players"]:
                pid = _slug(name)
            reg["players"][pid] = {
                "name": name,
                "code_sha256": code_sha256 or code_hash(code),
                "owner": owner,
                "revoked": False,
                "created": time.strftime("%Y-%m-%d %H:%M"),
            }
            self._save(reg)
        self.folder(pid).mkdir(parents=True, exist_ok=True)
        return Player(pid, name, owner, reg["players"][pid]["created"]), code

    def list(self) -> list[dict]:
        out = []
        for pid, p in self._load()["players"].items():
            folder = self.folder(pid)
            sessions = folder / "sessions"
            out.append({
                "id": pid,
                "name": p["name"],
                "owner": bool(p.get("owner")),
                "demo": bool(p.get("demo")),
                "guest": bool(p.get("guest")),
                "revoked": bool(p.get("revoked")),
                "created": p.get("created"),
                "sessions": len(list(sessions.iterdir())) if sessions.exists() else 0,
            })
        return sorted(out, key=lambda x: (not x["owner"], x["created"] or ""))

    def revoke(self, pid: str) -> bool:
        with _lock:
            reg = self._load()
            p = reg["players"].get(pid)
            if p is None or p.get("owner"):
                return False  # the owner is not revoked through here
            p["revoked"] = True
            self._save(reg)
        return True

    def ensure_owner(self, code_sha256: str, name: str = "Owner") -> Player:
        """The owner is created from the configured hash and inherits the loose data in the root."""
        reg = self._load()
        for pid, p in reg["players"].items():
            if p.get("owner"):
                if p["code_sha256"] != code_sha256:
                    with _lock:
                        reg["players"][pid]["code_sha256"] = code_sha256  # the owner changed their code
                        self._save(reg)
                return Player(pid, p["name"], True, p.get("created", ""))
        owner, _ = self.create(name, owner=True, code_sha256=code_sha256)
        dest = self.folder(owner.id)
        for item in LEGACY:
            src = self.data / item
            if src.exists():
                shutil.move(str(src), str(dest / item))
        return owner


    def create_guest(self) -> tuple[Player, str]:
        """An account of its own for a browser that arrived without a code (ADR 0017).
        The plain code goes out once, to that browser, which keeps it and sends it like
        any personal code; the registry keeps only the hash."""
        code = new_code()
        with _lock:
            reg = self._load()
            pid = f"guest-{secrets.token_hex(4)}"
            while pid in reg["players"]:
                pid = f"guest-{secrets.token_hex(4)}"
            reg["players"][pid] = {
                "name": "Guest",
                "code_sha256": code_hash(code),
                "owner": False,
                "guest": True,
                "revoked": False,
                "created": time.strftime("%Y-%m-%d %H:%M"),
            }
            self._save(reg)
        self.folder(pid).mkdir(parents=True, exist_ok=True)
        return Player(pid, "Guest", False, reg["players"][pid]["created"], False, True), code

    def prune_guests(self, idle_days: float) -> int:
        """Removes guest accounts nobody touched for `idle_days` (folder and registry entry)."""
        cutoff = time.time() - idle_days * 86400
        removed = []
        with _lock:
            reg = self._load()
            for pid, p in list(reg["players"].items()):
                if not p.get("guest"):
                    continue
                folder = self.folder(pid)
                last = max((f.stat().st_mtime for f in folder.rglob("*")), default=None) if folder.exists() else None
                last = last or (folder.stat().st_mtime if folder.exists() else 0)
                if last < cutoff:
                    removed.append(pid)
                    del reg["players"][pid]
            if removed:
                self._save(reg)
        for pid in removed:
            shutil.rmtree(self.folder(pid), ignore_errors=True)
        return len(removed)

    def ensure_demo(self, name: str = "Demo") -> Player | None:
        """The shared demo account: whoever opens the site WITHOUT a code lands here
        (e.g. a hackathon judge), starting empty. It is a regular guest (daily coach
        cap, no admin) whose code nobody knows: a random one is hashed and thrown
        away. Revoking it from the Players panel turns the demo off (returns None)."""
        for pid, p in self._load()["players"].items():
            if p.get("demo"):
                return None if p.get("revoked") else Player(pid, p["name"], False, p.get("created", ""), True)
        with _lock:
            reg = self._load()
            pid = "demo"
            while pid in reg["players"]:
                pid = f"demo-{secrets.token_hex(2)}"
            reg["players"][pid] = {
                "name": name,
                "code_sha256": code_hash(new_code()),
                "owner": False,
                "demo": True,
                "revoked": False,
                "created": time.strftime("%Y-%m-%d %H:%M"),
            }
            self._save(reg)
        self.folder(pid).mkdir(parents=True, exist_ok=True)
        return Player(pid, name, False, reg["players"][pid]["created"], True)
