"""Tag management — list, add, and delete tags."""

from zotero.core.session import Session
from zotero.utils.zotero_backend import get_client


def list_tags(
    config: dict,
    item_key: str | None = None,
    collection_key: str | None = None,
    limit: int = 100,
) -> list[dict]:
    """List tags — library-wide, per-item, or per-collection."""
    zot = get_client(config)
    if item_key:
        return zot.item_tags(item_key)
    if collection_key:
        return zot.collection_tags(collection_key)
    return zot.tags(limit=limit)


def add_tags(
    config: dict,
    item_key: str,
    tags: list[str],
    session: Session | None = None,
) -> bool:
    """Add one or more tags to an item."""
    zot = get_client(config)
    item = zot.item(item_key)
    zot.add_tags(item, *tags)

    if session:
        session.record(
            {
                "type": "add_tags",
                "item_key": item_key,
                "tags": tags,
                "description": f"Added tags {tags} to item {item_key}",
            }
        )
    return True


def delete_tags(
    config: dict,
    tags: list[str],
    session: Session | None = None,
) -> bool:
    """Delete one or more tags from the entire library."""
    if session:
        session.record(
            {
                "type": "delete_tags",
                "tags": tags,
                "description": f"Deleted library-wide tags: {tags}",
                "irreversible": True,
            }
        )

    zot = get_client(config)
    zot.delete_tags(*tags)
    return True


def remove_tags_from_item(
    config: dict,
    item_key: str,
    tags: list[str],
    session: Session | None = None,
) -> dict:
    """Remove specific tags from a single item."""
    zot = get_client(config)
    item = zot.item(item_key)
    existing = [t["tag"] for t in item["data"].get("tags", [])]
    keep = [{"tag": t} for t in existing if t not in tags]

    if session:
        session.record(
            {
                "type": "remove_tags_from_item",
                "item_key": item_key,
                "removed_tags": tags,
                "before_tags": existing,
                "description": f"Removed tags {tags} from item {item_key}",
            }
        )

    item["data"]["tags"] = keep
    zot.update_item(item)
    return zot.item(item_key)
