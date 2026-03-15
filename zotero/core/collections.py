"""Collection CRUD operations."""

from zotero.core.session import Session
from zotero.utils.zotero_backend import get_client


def list_collections(config: dict, parent_key: str | None = None) -> list[dict]:
    """List top-level collections, or sub-collections of a parent."""
    zot = get_client(config)
    if parent_key:
        return zot.collections_sub(parent_key)
    return zot.collections()


def all_collections(config: dict) -> list[dict]:
    """Recursively retrieve all collections and sub-collections."""
    zot = get_client(config)
    return zot.all_collections()


def get_collection(config: dict, key: str) -> dict:
    """Retrieve a single collection by key."""
    zot = get_client(config)
    return zot.collection(key)


def collection_item_count(config: dict, key: str) -> int:
    """Return the number of items in a collection."""
    zot = get_client(config)
    return zot.num_collectionitems(key)


def create_collection(
    config: dict,
    name: str,
    parent_key: str | None = None,
    session: Session | None = None,
) -> dict:
    """Create a new collection, optionally nested under a parent."""
    zot = get_client(config)
    payload: dict = {"name": name}
    if parent_key:
        payload["parentCollection"] = parent_key
    result = zot.create_collections([payload])

    if session and result.get("successful"):
        created = list(result["successful"].values())[0]
        session.record(
            {
                "type": "create_collection",
                "key": created["key"],
                "description": f"Created collection: {name}",
            }
        )
    return result


def update_collection(
    config: dict,
    key: str,
    name: str,
    session: Session | None = None,
) -> dict:
    """Rename a collection."""
    zot = get_client(config)
    coll = zot.collection(key)

    if session:
        session.record(
            {
                "type": "update_collection",
                "key": key,
                "before_name": coll["data"].get("name", ""),
                "description": f"Renamed collection {key} to: {name}",
            }
        )

    coll["data"]["name"] = name
    zot.update_collection(coll)
    return zot.collection(key)


def delete_collection(
    config: dict,
    key: str,
    session: Session | None = None,
) -> bool:
    """Delete a collection (items are not deleted)."""
    zot = get_client(config)
    coll = zot.collection(key)

    if session:
        session.record(
            {
                "type": "delete_collection",
                "key": key,
                "name": coll["data"].get("name", key),
                "description": f"Deleted collection: {coll['data'].get('name', key)}",
                "irreversible": True,
            }
        )

    zot.delete_collection(coll)
    return True


def add_item_to_collection(
    config: dict,
    collection_key: str,
    item_key: str,
    session: Session | None = None,
) -> bool:
    """Add an item to a collection."""
    zot = get_client(config)
    item = zot.item(item_key)
    zot.addto_collection(collection_key, item)

    if session:
        session.record(
            {
                "type": "add_to_collection",
                "collection_key": collection_key,
                "item_key": item_key,
                "description": f"Added {item_key} to collection {collection_key}",
            }
        )
    return True


def remove_item_from_collection(
    config: dict,
    collection_key: str,
    item_key: str,
    session: Session | None = None,
) -> bool:
    """Remove an item from a collection."""
    zot = get_client(config)
    item = zot.item(item_key)
    zot.deletefrom_collection(collection_key, item)

    if session:
        session.record(
            {
                "type": "remove_from_collection",
                "collection_key": collection_key,
                "item_key": item_key,
                "description": f"Removed {item_key} from collection {collection_key}",
            }
        )
    return True
