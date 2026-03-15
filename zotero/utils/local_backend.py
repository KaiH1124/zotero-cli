"""Local Zotero backend — reads directly from zotero.sqlite and storage directory.

This backend works entirely offline without needing Zotero to be running or
an API key. It provides read-only access to the local Zotero database.
"""

import os
import sqlite3
from pathlib import Path

ZOTERO_DATA_DIR = Path.home() / "Zotero"
ZOTERO_DB = ZOTERO_DATA_DIR / "zotero.sqlite"
ZOTERO_STORAGE = ZOTERO_DATA_DIR / "storage"


def _require_db() -> None:
    if not ZOTERO_DB.exists():
        raise RuntimeError(
            f"Zotero database not found at {ZOTERO_DB}\n"
            "Make sure Zotero is installed and has been opened at least once."
        )


def _connect() -> sqlite3.Connection:
    """Open a read-only connection to zotero.sqlite."""
    _require_db()
    conn = sqlite3.connect(f"file:{ZOTERO_DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def get_item_metadata(key: str) -> dict:
    """Return all metadata fields for a single item by its Zotero key."""
    conn = _connect()
    try:
        cur = conn.cursor()

        # Get base item info
        cur.execute(
            """
            SELECT i.itemID, i.key, it.typeName, i.dateAdded, i.dateModified
            FROM items i, itemTypes it
            WHERE i.key = ? AND i.itemTypeID = it.itemTypeID
            """,
            (key,),
        )
        row = cur.fetchone()
        if row is None:
            raise KeyError(f"Item not found: {key}")

        item_id = row["itemID"]
        result = {
            "key": row["key"],
            "itemType": row["typeName"],
            "dateAdded": row["dateAdded"],
            "dateModified": row["dateModified"],
        }

        # Get all field values
        cur.execute(
            """
            SELECT f.fieldName, idv.value
            FROM itemData id2, fields f, itemDataValues idv
            WHERE id2.itemID = ?
              AND f.fieldID = id2.fieldID
              AND idv.valueID = id2.valueID
            """,
            (item_id,),
        )
        for field_row in cur.fetchall():
            result[field_row["fieldName"]] = field_row["value"]

        # Get creators
        cur.execute(
            """
            SELECT ct.creatorType, c.firstName, c.lastName
            FROM itemCreators ic, creatorTypes ct, creators c
            WHERE ic.itemID = ?
              AND ct.creatorTypeID = ic.creatorTypeID
              AND c.creatorID = ic.creatorID
            ORDER BY ic.orderIndex
            """,
            (item_id,),
        )
        result["creators"] = [
            {
                "creatorType": r["creatorType"],
                "firstName": r["firstName"] or "",
                "lastName": r["lastName"] or "",
            }
            for r in cur.fetchall()
        ]

        # Get tags
        cur.execute(
            """
            SELECT t.name
            FROM itemTags it2, tags t
            WHERE it2.itemID = ? AND t.tagID = it2.tagID
            """,
            (item_id,),
        )
        result["tags"] = [r["name"] for r in cur.fetchall()]

        # Get collections
        cur.execute(
            """
            SELECT c.key, c.collectionName
            FROM collectionItems ci, collections c
            WHERE ci.itemID = ? AND c.collectionID = ci.collectionID
            """,
            (item_id,),
        )
        result["collections"] = [
            {"key": r["key"], "name": r["collectionName"]} for r in cur.fetchall()
        ]

        # Get attachments
        result["attachments"] = list_item_attachments(key, conn=conn)

        return result
    finally:
        conn.close()


def list_items(
    limit: int = 25,
    item_type: str | None = None,
    tag: str | None = None,
    collection_key: str | None = None,
    query: str | None = None,
    sort: str = "dateAdded",
    offset: int = 0,
) -> list[dict]:
    """List items from the local database with optional filters."""
    conn = _connect()
    try:
        cur = conn.cursor()

        where_clauses = [
            "it.typeName NOT IN ('attachment', 'note')",
            "i.itemID NOT IN (SELECT itemID FROM deletedItems)",
        ]
        params: list = []

        if item_type:
            where_clauses.append("it.typeName = ?")
            params.append(item_type)

        if tag:
            where_clauses.append(
                """i.itemID IN (
                    SELECT it2.itemID FROM itemTags it2, tags t
                    WHERE it2.tagID = t.tagID AND t.name = ?
                )"""
            )
            params.append(tag)

        if collection_key:
            where_clauses.append(
                """i.itemID IN (
                    SELECT ci.itemID FROM collectionItems ci, collections c
                    WHERE ci.collectionID = c.collectionID AND c.key = ?
                )"""
            )
            params.append(collection_key)

        if query:
            where_clauses.append(
                """i.itemID IN (
                    SELECT id2.itemID FROM itemData id2, itemDataValues idv
                    WHERE id2.valueID = idv.valueID AND idv.value LIKE ?
                )"""
            )
            params.append(f"%{query}%")

        where_sql = " AND ".join(where_clauses)

        sort_col = {
            "dateAdded": "i.dateAdded",
            "dateModified": "i.dateModified",
            "title": "title",
        }.get(sort, "i.dateAdded")

        sql = f"""
            SELECT i.itemID, i.key, it.typeName,
                   (SELECT idv.value FROM itemData id2, fields f, itemDataValues idv
                    WHERE id2.itemID = i.itemID AND f.fieldID = id2.fieldID
                      AND f.fieldName = 'title' AND idv.valueID = id2.valueID
                    LIMIT 1) as title,
                   i.dateAdded, i.dateModified
            FROM items i, itemTypes it
            WHERE i.itemTypeID = it.itemTypeID AND {where_sql}
            ORDER BY {sort_col} DESC
            LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])
        cur.execute(sql, params)

        rows = cur.fetchall()
        results = []
        for row in rows:
            results.append(
                {
                    "key": row["key"],
                    "itemType": row["typeName"],
                    "title": row["title"] or "",
                    "dateAdded": row["dateAdded"],
                    "dateModified": row["dateModified"],
                }
            )
        return results
    finally:
        conn.close()


def list_collections(parent_key: str | None = None) -> list[dict]:
    """List collections from the local database."""
    conn = _connect()
    try:
        cur = conn.cursor()
        if parent_key:
            cur.execute(
                """
                SELECT c.key, c.collectionName,
                       (SELECT COUNT(*) FROM collectionItems ci WHERE ci.collectionID = c.collectionID) as itemCount
                FROM collections c, collections parent
                WHERE c.parentCollectionID = parent.collectionID AND parent.key = ?
                ORDER BY c.collectionName
                """,
                (parent_key,),
            )
        else:
            cur.execute(
                """
                SELECT c.key, c.collectionName,
                       (SELECT COUNT(*) FROM collectionItems ci WHERE ci.collectionID = c.collectionID) as itemCount
                FROM collections c
                WHERE c.parentCollectionID IS NULL
                ORDER BY c.collectionName
                """
            )
        return [
            {"key": r["key"], "name": r["collectionName"], "itemCount": r["itemCount"]}
            for r in cur.fetchall()
        ]
    finally:
        conn.close()


def list_item_attachments(key: str, conn: sqlite3.Connection | None = None) -> list[dict]:
    """List attachments for an item, resolving storage paths to absolute file paths."""
    close = conn is None
    if conn is None:
        conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT i.key, ia.path, ia.contentType
            FROM items i, items parent_item, itemAttachments ia
            WHERE parent_item.key = ?
              AND ia.parentItemID = parent_item.itemID
              AND i.itemID = ia.itemID
            """,
            (key,),
        )
        attachments = []
        for row in cur.fetchall():
            path = row["path"] or ""
            abs_path = None
            filename = path
            if path.startswith("storage:"):
                filename = path[len("storage:"):]
                abs_path = str(ZOTERO_STORAGE / row["key"] / filename)
            elif path.startswith("/"):
                abs_path = path
                filename = os.path.basename(path)

            attachments.append(
                {
                    "key": row["key"],
                    "contentType": row["contentType"] or "",
                    "filename": filename,
                    "path": abs_path,
                    "exists": os.path.exists(abs_path) if abs_path else False,
                }
            )
        return attachments
    finally:
        if close:
            conn.close()


def search_fulltext(query: str, limit: int = 25) -> list[dict]:
    """Search items by any field value (title, abstract, notes, etc.)."""
    return list_items(limit=limit, query=query)


def count_items(item_type: str | None = None) -> int:
    """Count items in the local library."""
    conn = _connect()
    try:
        cur = conn.cursor()
        if item_type:
            cur.execute(
                """
                SELECT COUNT(*) FROM items i, itemTypes it
                WHERE i.itemTypeID = it.itemTypeID
                  AND it.typeName = ?
                  AND it.typeName NOT IN ('attachment', 'note')
                  AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
                """,
                (item_type,),
            )
        else:
            cur.execute(
                """
                SELECT COUNT(*) FROM items i, itemTypes it
                WHERE i.itemTypeID = it.itemTypeID
                  AND it.typeName NOT IN ('attachment', 'note')
                  AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
                """
            )
        return cur.fetchone()[0]
    finally:
        conn.close()


def read_pdf(attachment_path: str, max_pages: int | None = None) -> dict:
    """Extract text from a PDF file.

    Args:
        attachment_path: Absolute path to the PDF file.
        max_pages: Maximum number of pages to extract. None = all pages.

    Returns:
        Dict with keys: path, page_count, pages (list of text per page), full_text.
    """
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError(
            "pypdf is required for PDF reading.\n"
            "Install with: pip install pypdf"
        )

    if not os.path.exists(attachment_path):
        raise FileNotFoundError(f"PDF not found: {attachment_path}")

    reader = PdfReader(attachment_path)
    total_pages = len(reader.pages)
    pages_to_read = reader.pages[:max_pages] if max_pages else reader.pages

    page_texts = []
    for i, page in enumerate(pages_to_read):
        text = page.extract_text() or ""
        page_texts.append({"page": i + 1, "text": text.strip()})

    full_text = "\n\n".join(p["text"] for p in page_texts if p["text"])

    return {
        "path": attachment_path,
        "page_count": total_pages,
        "pages_extracted": len(page_texts),
        "pages": page_texts,
        "full_text": full_text,
        "char_count": len(full_text),
    }


def get_item_with_pdf(key: str, max_pages: int | None = None) -> dict:
    """Get item metadata and extract text from its PDF attachment (if any)."""
    metadata = get_item_metadata(key)

    pdf_result = None
    for att in metadata.get("attachments", []):
        if att.get("contentType") == "application/pdf" and att.get("exists"):
            try:
                pdf_result = read_pdf(att["path"], max_pages=max_pages)
            except Exception as e:
                pdf_result = {"error": str(e), "path": att.get("path")}
            break

    metadata["pdf"] = pdf_result
    return metadata
