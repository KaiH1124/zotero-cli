"""Backup operations — export a collection (and optionally sub-collections) to disk."""

import json
import os
from datetime import datetime
from pathlib import Path

import httpx

from zotero.utils.zotero_backend import get_client


def _fetch_raw(zot, path: str, fmt: str, limit: int = 500) -> str:
    url = f"{zot.endpoint}/{zot.library_type}/{zot.library_id}/{path}"
    headers = {"Zotero-API-Key": zot.api_key or ""}
    params = {"format": fmt, "limit": limit}
    resp = httpx.get(url, headers=headers, params=params, timeout=60)
    resp.raise_for_status()
    return resp.text


def _get_subcollections(zot, collection_key: str) -> list[dict]:
    """Return immediate sub-collections of a collection."""
    url = f"{zot.endpoint}/{zot.library_type}/{zot.library_id}/collections/{collection_key}/collections"
    headers = {"Zotero-API-Key": zot.api_key or ""}
    resp = httpx.get(url, headers=headers, params={"limit": 100}, timeout=30)
    resp.raise_for_status()
    return resp.json()


def _backup_collection(
    zot,
    collection_key: str,
    collection_name: str,
    out_dir: Path,
    formats: list[str],
    recursive: bool,
    depth: int,
    manifest: list[dict],
) -> None:
    """Backup a single collection to out_dir, optionally recursing into sub-collections."""
    out_dir.mkdir(parents=True, exist_ok=True)
    coll_manifest: dict = {
        "collection_key": collection_key,
        "collection_name": collection_name,
        "path": str(out_dir),
        "files": [],
        "sub_collections": [],
    }

    for fmt in formats:
        try:
            content = _fetch_raw(zot, f"collections/{collection_key}/items/top", fmt)
            if not content.strip():
                continue
            suffix = {"bibtex": ".bib", "ris": ".ris", "csljson": ".json",
                      "csv": ".csv"}.get(fmt, f".{fmt}")
            filename = f"{collection_name}{suffix}"
            filepath = out_dir / filename
            filepath.write_text(content, encoding="utf-8")
            coll_manifest["files"].append({"format": fmt, "file": filename, "bytes": len(content)})
        except Exception as e:
            coll_manifest["files"].append({"format": fmt, "error": str(e)})

    if recursive:
        try:
            sub_colls = _get_subcollections(zot, collection_key)
        except Exception:
            sub_colls = []

        for sub in sub_colls:
            sub_key = sub["key"]
            sub_name = sub["data"]["name"]
            safe_name = "".join(c if c.isalnum() or c in " _-" else "_" for c in sub_name)
            sub_dir = out_dir / safe_name
            sub_manifest: list = []
            _backup_collection(
                zot, sub_key, safe_name, sub_dir,
                formats, recursive, depth + 1, sub_manifest,
            )
            coll_manifest["sub_collections"].append(
                sub_manifest[0] if sub_manifest else {"collection_key": sub_key}
            )

    manifest.append(coll_manifest)


def backup_collection(
    config: dict,
    collection_key: str,
    output_dir: str | None = None,
    formats: list[str] | None = None,
    recursive: bool = False,
) -> dict:
    """Backup a Zotero collection to a local directory.

    Args:
        config: Loaded credentials dict.
        collection_key: Key of the collection to back up.
        output_dir: Destination directory (default: ~/zotero-backups/<collection>_<timestamp>).
        formats: List of export formats (default: ["bibtex", "csljson"]).
        recursive: If True, also back up all sub-collections into subdirectories.

    Returns:
        Dict with backup summary: path, collections backed up, file sizes.
    """
    if formats is None:
        formats = ["bibtex", "csljson"]

    zot = get_client(config)

    # Resolve collection name
    url = f"{zot.endpoint}/{zot.library_type}/{zot.library_id}/collections/{collection_key}"
    resp = httpx.get(url, headers={"Zotero-API-Key": zot.api_key or ""}, timeout=30)
    resp.raise_for_status()
    coll_name = resp.json()["data"]["name"]
    safe_name = "".join(c if c.isalnum() or c in " _-" else "_" for c in coll_name)

    if output_dir is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = str(Path.home() / "zotero-backups" / f"{safe_name}_{timestamp}")

    out_path = Path(output_dir)
    manifest: list[dict] = []

    _backup_collection(
        zot, collection_key, safe_name, out_path,
        formats, recursive, depth=0, manifest=manifest,
    )

    # Write manifest
    manifest_data = {
        "created_at": datetime.now().isoformat(),
        "collection_key": collection_key,
        "collection_name": coll_name,
        "formats": formats,
        "recursive": recursive,
        "collections": manifest,
    }
    (out_path / "manifest.json").write_text(
        json.dumps(manifest_data, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    total_files = sum(len(m.get("files", [])) for m in manifest)
    return {
        "path": str(out_path),
        "collection": coll_name,
        "formats": formats,
        "recursive": recursive,
        "collections_backed_up": len(manifest),
        "files_written": total_files,
    }
