"""Item CRUD operations — create, read, update, delete Zotero items."""

import httpx

from zotero.core.session import Session
from zotero.utils.zotero_backend import get_client


def _patch_item(zot, key: str, version: int, payload: dict) -> None:
    """Send a direct PATCH to /items/{key} bypassing pyzotero field validation."""
    url = f"{zot.endpoint}/{zot.library_type}/{zot.library_id}/items/{key}"
    headers = {
        "Zotero-API-Key": zot.api_key or "",
        "If-Unmodified-Since-Version": str(version),
        "Content-Type": "application/json",
    }
    resp = httpx.patch(url, json=payload, headers=headers, timeout=30)
    resp.raise_for_status()


def list_items(
    config: dict,
    limit: int = 25,
    collection_key: str | None = None,
    item_type: str | None = None,
    tag: str | None = None,
    sort: str = "dateAdded",
    direction: str = "desc",
) -> list[dict]:
    """List library items with optional filters."""
    zot = get_client(config)
    params: dict = {"sort": sort, "direction": direction}
    if item_type:
        params["itemType"] = item_type
    if tag:
        params["tag"] = tag
    if params:
        zot.add_parameters(**params)
    if collection_key:
        return zot.collection_items(collection_key, limit=limit)
    return zot.items(limit=limit)


def get_item(config: dict, key: str) -> dict:
    """Retrieve a single item by key."""
    zot = get_client(config)
    return zot.item(key)


def get_children(config: dict, key: str) -> list[dict]:
    """Retrieve child items (attachments, notes) of an item."""
    zot = get_client(config)
    return zot.children(key)


def get_template(config: dict, item_type: str) -> dict:
    """Get a blank template for the given item type."""
    zot = get_client(config)
    return zot.item_template(item_type)


def list_item_types(config: dict) -> list[dict]:
    """List all valid Zotero item types."""
    zot = get_client(config)
    return zot.item_types()


def list_item_fields(config: dict, item_type: str) -> list[dict]:
    """List valid fields for an item type."""
    zot = get_client(config)
    return zot.item_type_fields(item_type)


def count_items(config: dict) -> int:
    """Return the total number of items in the library."""
    zot = get_client(config)
    return zot.count_items()


def create_item(
    config: dict,
    item_type: str,
    fields: dict,
    session: Session | None = None,
) -> dict:
    """Create a new item from a template + field overrides."""
    zot = get_client(config)
    template = zot.item_template(item_type)
    template.update(fields)
    result = zot.create_items([template])

    if session and result.get("successful"):
        created = list(result["successful"].values())[0]
        session.record(
            {
                "type": "create_item",
                "key": created["key"],
                "description": f"Created {item_type}: {fields.get('title', 'untitled')}",
            }
        )
    return result


def update_item(
    config: dict,
    key: str,
    fields: dict,
    session: Session | None = None,
) -> dict:
    """Update fields on an existing item."""
    zot = get_client(config)
    item = zot.item(key)

    if session:
        session.record(
            {
                "type": "update_item",
                "key": key,
                "before": dict(item["data"]),
                "description": f"Updated item {key}: {item['data'].get('title', '')}",
            }
        )

    item["data"].update(fields)
    zot.update_item(item)
    return zot.item(key)


def trash_item(
    config: dict,
    key: str,
    session: Session | None = None,
) -> dict:
    """Move an item to the trash (soft delete, reversible)."""
    zot = get_client(config)
    item = zot.item(key)

    if session:
        session.record(
            {
                "type": "trash_item",
                "key": key,
                "title": item["data"].get("title", ""),
                "description": f"Trashed item {key}: {item['data'].get('title', '')}",
            }
        )

    _patch_item(zot, key, item["version"], {"deleted": 1})
    return zot.item(key)


def restore_item(config: dict, key: str) -> dict:
    """Restore a trashed item."""
    zot = get_client(config)
    item = zot.item(key)
    _patch_item(zot, key, item["version"], {"deleted": 0})
    return zot.item(key)


def delete_item(
    config: dict,
    key: str,
    session: Session | None = None,
) -> bool:
    """Permanently delete an item (irreversible)."""
    zot = get_client(config)
    item = zot.item(key)

    if session:
        session.record(
            {
                "type": "delete_item",
                "key": key,
                "before": dict(item["data"]),
                "description": f"Deleted item {key}: {item['data'].get('title', '')}",
                "irreversible": True,
            }
        )

    zot.delete_item(item)
    return True


def list_trash(config: dict, limit: int = 25) -> list[dict]:
    """List items currently in the trash."""
    zot = get_client(config)
    return zot.trash(limit=limit)
