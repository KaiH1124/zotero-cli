"""Configuration management — API credentials and connection settings."""

from zotero.utils.zotero_backend import (
    CONFIG_PATH,
    get_client,
    load_config,
    save_config,
)


def setup_config(
    api_key: str,
    user_id: str,
    library_type: str = "user",
    use_local: bool = False,
) -> dict:
    """Save Zotero API credentials to config file."""
    config = {
        "api_key": api_key,
        "user_id": str(user_id),
        "library_type": library_type,
        "use_local": use_local,
    }
    save_config(config)
    return config


def show_config() -> dict:
    """Return current config with API key masked."""
    config = load_config()
    display = dict(config)
    key = display.get("api_key", "")
    if key and len(key) > 8:
        display["api_key"] = key[:4] + "****" + key[-4:]
    elif key:
        display["api_key"] = "****"
    display["config_path"] = str(CONFIG_PATH)
    return display


def test_connection() -> dict:
    """Test API connection and return key metadata."""
    config = load_config()
    zot = get_client(config)
    key_info = zot.key_info()
    return {"status": "connected", "key_info": key_info}
