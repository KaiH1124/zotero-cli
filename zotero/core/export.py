"""Export operations — serialize items to citation formats."""

import httpx

from zotero.utils.zotero_backend import get_client

EXPORT_FORMATS = {
    "bibtex": "bibtex",
    "ris": "ris",
    "csl": "csljson",
    "rdf": "rdf_zotero",
    "mods": "mods",
    "wikipedia": "wikipedia",
    "bookmarks": "rdf_bookmarks",
    "coins": "coins",
    "csv": "csv",
}


def list_formats() -> dict[str, str]:
    """Return the mapping of short format names to Zotero API format strings."""
    return dict(EXPORT_FORMATS)


def _fetch_raw(zot, path: str, fmt: str, limit: int) -> str:
    """Fetch export data via direct HTTP, bypassing pyzotero format handling."""
    url = f"{zot.endpoint}/{zot.library_type}/{zot.library_id}/{path}"
    headers = {"Zotero-API-Key": zot.api_key or ""}
    params = {"format": fmt, "limit": limit}
    resp = httpx.get(url, headers=headers, params=params, timeout=60)
    resp.raise_for_status()
    return resp.text


def export_items(
    config: dict,
    keys: list[str] | None = None,
    format: str = "bibtex",
    collection_key: str | None = None,
    limit: int = 100,
    output_path: str | None = None,
) -> str:
    """Export items to the specified citation format.

    Args:
        config: Loaded credentials dict.
        keys: Specific item keys to export. If None, exports all (or collection).
        format: Short format name (bibtex, ris, csl, rdf, mods, csv, ...).
        collection_key: Export items from this collection.
        limit: Maximum items when exporting all.
        output_path: If given, write output to this file path.

    Returns:
        Exported content as a string.
    """
    fmt = EXPORT_FORMATS.get(format, format)
    zot = get_client(config)

    if keys:
        # Export specific items one by one and concatenate
        parts = []
        for key in keys:
            part = _fetch_raw(zot, f"items/{key}", fmt, limit=1)
            parts.append(part)
        result = "\n".join(parts)
    elif collection_key:
        result = _fetch_raw(zot, f"collections/{collection_key}/items/top", fmt, limit)
    else:
        result = _fetch_raw(zot, "items/top", fmt, limit)

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(result)

    return result
