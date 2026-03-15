"""Search operations — full-text and metadata search."""

from zotero.utils.zotero_backend import get_client


def search_items(
    config: dict,
    query: str,
    limit: int = 25,
    qmode: str = "titleCreatorYear",
) -> list[dict]:
    """Search items by title/creator/year or full-text.

    qmode options:
      titleCreatorYear  — searches title, creator, year fields (default)
      everything        — searches all fields including notes/attachments
    """
    zot = get_client(config)
    zot.add_parameters(q=query, qmode=qmode)
    return zot.items(limit=limit)


def search_by_tag(
    config: dict,
    tag: str,
    limit: int = 25,
) -> list[dict]:
    """Return all items that have a specific tag."""
    zot = get_client(config)
    zot.add_parameters(tag=tag)
    return zot.items(limit=limit)


def search_by_collection(
    config: dict,
    collection_key: str,
    query: str | None = None,
    limit: int = 25,
) -> list[dict]:
    """List items in a collection, optionally filtered by query."""
    zot = get_client(config)
    if query:
        zot.add_parameters(q=query)
    return zot.collection_items(collection_key, limit=limit)


def search_everything(
    config: dict,
    query: str,
    limit: int = 100,
) -> list[dict]:
    """Paginate through all results for a query (up to limit)."""
    zot = get_client(config)
    zot.add_parameters(q=query, qmode="everything")
    results = zot.everything(zot.items())
    return results[:limit]
