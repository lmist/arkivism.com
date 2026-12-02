"""Runtime configuration, from ``ARKIVISM_*`` environment variables.

Arkivism serves public data without an account. Every request carries an
``X-Session`` uuid - the same header the web app sends from localStorage - which
is the identity the guest rate budget is counted against. One is generated and
saved on first use so the CLI and the MCP server share one budget; set
``ARKIVISM_SESSION`` to pin your own.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from pathlib import Path

DEFAULT_BASE_URL = "https://arkivism.com"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)

MEDIA_CLASSES = ("painting", "print", "drawing", "photograph", "sculpture", "map", "diagram", "object")
MEDIA_TYPES = ("image", "video")
ASPECTS = ("landscape", "portrait", "square")
TABS = ("all", "by", "about")
IMAGE_HOSTS = ("arkivism.com",)
THUMB_HOSTS = ("thumbs.arkivism.com",)


class ConfigError(RuntimeError):
    """Raised when the server is configured in a way that cannot work."""


def config_dir() -> Path:
    """Where the session file lives (``$XDG_CONFIG_HOME/arkivism-mcp``)."""
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base).expanduser() / "arkivism-mcp"


def default_session_file() -> Path:
    return config_dir() / "session"


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:  # pragma: no cover - operator error
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc


def load_or_create_session() -> str:
    """``ARKIVISM_SESSION``, else the saved uuid, else generate and save one."""
    inline = (os.environ.get("ARKIVISM_SESSION") or "").strip()
    if inline:
        return inline
    path = default_session_file()
    try:
        text = path.read_text(encoding="utf-8").strip()
        if text:
            return text
    except OSError:
        pass
    session = str(uuid.uuid4())
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        path.write_text(session + "\n", encoding="utf-8")
        os.chmod(path, 0o600)
    except OSError:
        pass  # a read-only home still works; the budget is just less stable
    return session


@dataclass(frozen=True)
class Settings:
    base_url: str
    session: str
    user_agent: str
    timeout: float
    max_image_bytes: int

    @classmethod
    def from_env(cls) -> "Settings":
        base_url = (os.environ.get("ARKIVISM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        return cls(
            base_url=base_url,
            session=load_or_create_session(),
            user_agent=os.environ.get("ARKIVISM_USER_AGENT") or DEFAULT_USER_AGENT,
            timeout=_env_int("ARKIVISM_TIMEOUT", 30),
            max_image_bytes=_env_int("ARKIVISM_MAX_IMAGE_BYTES", 40 * 1024 * 1024),
        )
