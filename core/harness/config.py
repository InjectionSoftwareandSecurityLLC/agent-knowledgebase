"""Out-of-repo configuration and workspace allowlist management for KB Harness.

All secrets, auth hashes, TOTP keys, session signing secrets, workspace allowlists,
and adapter preferences live strictly outside the KB git repository under
`~/.config/kb-harness/` (directory mode 700, files mode 600), so `share.py` can
never export private host configuration or credentials.
"""
import json
import os
import re
import secrets
import tempfile
import threading
from pathlib import Path

KB_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_DIR = Path(os.environ.get("KB_HARNESS_CONFIG_DIR", Path.home() / ".config" / "kb-harness"))
DEFAULT_PORT = 8787
DEFAULT_HOST = "127.0.0.1"
BUILTIN_ADAPTERS = ("pi-durable", "agy", "pi", "claude", "gemini", "opencode")
# Turned on (put first) the first time they're detected on an already-configured harness, e.g.
# after the setup script or a manual `npm ci` installs them. Each is offered once: if the user
# later switches it off, that choice stands.
AUTO_ENABLE_ON_DETECT = ("pi-durable",)


def ensure_private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def write_private_json(path: Path, data: dict) -> None:
    ensure_private_dir(path.parent)
    fd, tmp_str = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_str)
    try:
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def parse_app_workspace_from_state(kb_root: Path) -> str | None:
    state_md = kb_root / "core" / "state.md"
    if not state_md.is_file():
        return None
    text = state_md.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"^\|\s*app_workspace\s*\|\s*`?([^|`\n]+?)`?\s*\|", text, re.M)
    if not m:
        return None
    val = m.group(1).strip()
    if not val or "not set" in val.lower():
        return None
    return str(Path(val).expanduser().resolve())


def default_config(kb_root: Path = KB_ROOT) -> dict:
    kb_real = str(kb_root.resolve())
    app_ws = parse_app_workspace_from_state(kb_root)
    workspaces = [{"id": "kb", "name": "Knowledgebase", "path": kb_real, "is_kb": True}]
    if app_ws and os.path.isdir(app_ws) and app_ws != kb_real:
        workspaces.append({"id": "app_workspace", "name": Path(app_ws).name or "tools", "path": app_ws, "is_kb": False})

    return {
        "version": 1,
        "kb_root": kb_real,
        "host": DEFAULT_HOST,
        "port": DEFAULT_PORT,
        "app_workspace": app_ws or str((Path.home() / "tools").resolve()),
        "workspaces": workspaces,
        "auth": {
            "initialized": False,
            "password_hash": "",
            "password_salt": "",
            "totp_enabled": False,
            "totp_secret": "",
            "session_secret": secrets.token_hex(32),
            "token_version": 1,
            "session_ttl_days": 30,
            "allowed_tailscale_users": [],
            "trust_proxy_headers": True,
        },
        "adapters": {
            "configured": False,
            "enabled": [],
            "default_adapter": "",
            "default_model": "",
            "auto_select": True,
            "custom_requests": [],
            "binary_overrides": {},
        },
        "persona": {
            "name": "",
            "aliases": [],
        },
        "appearance": {
            "dynamic_themes": True,
            "custom_color": "",
        },
        "combos": {},
        "maintenance": {
            "auto_gate_after_kb_write": True,
            "weekly_scan_enabled": True,
            "last_health_scan": None,
            "auto_resume_on_quota_refresh": True,
            "auto_resume_max_attempts": 4,
        },
    }


class HarnessConfig:
    """Loads, validates, and atomically persists out-of-repo harness configuration."""

    def __init__(self, config_dir: Path = DEFAULT_CONFIG_DIR, kb_root: Path = KB_ROOT):
        self._lock = threading.RLock()
        self.config_dir = ensure_private_dir(Path(config_dir))
        self.config_path = self.config_dir / "config.json"
        self.db_path = self.config_dir / "harness.db"
        self.kb_root = Path(kb_root).resolve()
        self.data = self.load()

    def load(self) -> dict:
        base = default_config(self.kb_root)
        if not self.config_path.is_file():
            write_private_json(self.config_path, base)
            return base
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return base
        if not isinstance(raw, dict):
            return base
        merged = dict(base)
        for k, v in raw.items():
            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                sub = dict(merged[k])
                sub.update(v)
                merged[k] = sub
            else:
                merged[k] = v
        merged["kb_root"] = str(self.kb_root)
        ws = merged.get("workspaces") or []
        if not any(w.get("id") == "kb" for w in ws):
            ws.insert(0, {"id": "kb", "name": "Knowledgebase", "path": str(self.kb_root), "is_kb": True})
        else:
            for w in ws:
                if w.get("id") == "kb":
                    w["path"] = str(self.kb_root)
                    w["is_kb"] = True
        merged["workspaces"] = ws
        needs_save = False
        if not merged["auth"].get("session_secret"):
            merged["auth"]["session_secret"] = secrets.token_hex(32)
            needs_save = True
        adp = merged.get("adapters")
        if isinstance(adp, dict) and adp.pop("pi_durable_migrated", None):
            # The 1.2.0 pre-release flag: that config already had its one pi-durable offer.
            seen = list(adp.get("auto_enabled") or [])
            if "pi-durable" not in seen:
                adp["auto_enabled"] = seen + ["pi-durable"]
            needs_save = True
        if needs_save:
            write_private_json(self.config_path, merged)
        return merged

    def mark_auto_enable_seen(self, detected: list[dict]) -> None:
        """Record auto-enable adapters the user just saw while choosing adapters (no save)."""
        adp = self.data.setdefault("adapters", {})
        seen = list(adp.get("auto_enabled") or [])
        avail = {d.get("id") for d in detected if d.get("available")}
        for aid in AUTO_ENABLE_ON_DETECT:
            if aid in avail and aid not in seen:
                seen.append(aid)
        adp["auto_enabled"] = seen

    def auto_enable_detected(self, detected: list[dict]) -> bool:
        """Enable newly detected AUTO_ENABLE_ON_DETECT adapters once; True if the config changed."""
        adp = self.data.get("adapters")
        if not isinstance(adp, dict) or not adp.get("configured"):
            return False
        seen = list(adp.get("auto_enabled") or [])
        enabled = list(adp.get("enabled") or [])
        avail = {d.get("id") for d in detected if d.get("available")}
        changed = False
        for aid in AUTO_ENABLE_ON_DETECT:
            if aid in avail and aid not in seen:
                seen.append(aid)
                if aid not in enabled:
                    enabled.insert(0, aid)
                changed = True
        if changed:
            adp["enabled"] = enabled
            adp["auto_enabled"] = seen
            self.save()
        return changed

    def save(self) -> None:
        with self._lock:
            write_private_json(self.config_path, self.data)

    def sync_agent_name_to_state_md(self) -> None:
        """Mirror persona.name into private core/state.md so local CLI sessions also know the wake-name."""
        state_md = self.kb_root / "core" / "state.md"
        if not state_md.is_file():
            return
        persona = self.data.get("persona") or {}
        name = (persona.get("name") or "").strip()
        aliases = [a.strip() for a in (persona.get("aliases") or []) if a.strip()]
        val = name if not aliases else f"{name} (aliases: {', '.join(aliases)})"
        row_val = val if name else "none"
        try:
            text = state_md.read_text(encoding="utf-8")
            row_re = re.compile(r"^\|\s*agent_name\s*\|.*$", re.M)
            new_row = f"| agent_name | {row_val} |"
            if row_re.search(text):
                updated = row_re.sub(new_row, text, count=1)
            else:
                updated = text.rstrip() + "\n" + new_row + "\n"
            state_md.write_text(updated, encoding="utf-8")
        except OSError:
            pass

    def get_workspace(self, workspace_id: str) -> dict | None:
        for w in self.data.get("workspaces", []):
            if w.get("id") == workspace_id:
                return w
        return None

    def resolve_allowed_path(self, workspace_id: str, rel_path: str = "") -> Path:
        ws = self.get_workspace(workspace_id)
        if not ws:
            raise ValueError(f"Unknown workspace: {workspace_id}")
        root = Path(ws["path"]).resolve()
        target = (root / rel_path).resolve() if rel_path else root
        if os.path.commonpath([str(root), str(target)]) != str(root):
            raise PermissionError("Path escapes workspace boundary")
        return target

    def add_workspace(self, name: str, path_str: str, create_if_under_app_workspace: bool = False) -> dict:
        p = Path(path_str).expanduser().resolve()
        app_ws = Path(self.data.get("app_workspace", str(Path.home() / "tools"))).expanduser().resolve()
        if not p.exists():
            if create_if_under_app_workspace and os.path.commonpath([str(app_ws), str(p)]) == str(app_ws):
                p.mkdir(parents=True, exist_ok=True)
            else:
                raise ValueError(f"Workspace path does not exist: {p}")
        if not p.is_dir():
            raise ValueError(f"Workspace path is not a directory: {p}")
        slug = re.sub(r"[^a-z0-9_-]+", "_", name.strip().lower()).strip("_") or "workspace"
        existing_ids = {w["id"] for w in self.data["workspaces"]}
        wid = slug
        n = 2
        while wid in existing_ids:
            wid = f"{slug}_{n}"
            n += 1
        entry = {"id": wid, "name": name.strip() or p.name, "path": str(p), "is_kb": str(p) == str(self.kb_root)}
        self.data["workspaces"].append(entry)
        self.save()
        return entry

    def public_summary(self) -> dict:
        """Safe subset of config suitable for returning to authenticated UI clients."""
        auth = self.data["auth"]
        return {
            "kb_root": self.data["kb_root"],
            "app_workspace": self.data.get("app_workspace", ""),
            "workspaces": self.data.get("workspaces", []),
            "auth": {
                "initialized": bool(auth.get("initialized")),
                "totp_enabled": bool(auth.get("totp_enabled")),
                "allowed_tailscale_users": list(auth.get("allowed_tailscale_users", [])),
                "session_ttl_days": int(auth.get("session_ttl_days", 30)),
            },
            "adapters": self.data.get("adapters", {}),
            "persona": self.data.get("persona", {"name": "", "aliases": []}),
            "appearance": self.data.get("appearance", {"dynamic_themes": True, "custom_color": ""}),
            "maintenance": self.data.get("maintenance", {}),
        }
