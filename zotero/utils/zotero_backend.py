"""Zotero backend — pyzotero client factory and credential management."""

import json
from pathlib import Path

from pyzotero import zotero

CONFIG_PATH = Path.home() / ".cli-anything-pyzotero" / "config.json"


def load_config() -> dict:
    """Load credentials from config file."""
    if not CONFIG_PATH.exists():
        raise RuntimeError(
            "Zotero credentials not configured.\n"
            "Run: cli-anything-pyzotero config setup"
        )
    with open(CONFIG_PATH) as f:
        return json.load(f)


def save_config(config: dict) -> None:
    """Persist credentials to config file."""
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)


def get_client(config: dict | None = None) -> zotero.Zotero:
    """Create and return a pyzotero Zotero client.

    Raises RuntimeError if credentials are not configured.
    """
    if config is None:
        config = load_config()

    if not config.get("user_id"):
        raise RuntimeError(
            "Zotero user_id is not set. Run: cli-anything-pyzotero config setup"
        )

    return zotero.Zotero(
        library_id=config["user_id"],
        library_type=config.get("library_type", "user"),
        api_key=config.get("api_key"),
        local=config.get("use_local", False),
    )
