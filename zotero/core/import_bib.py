"""Import BibTeX files into the Zotero library."""

import re

import bibtexparser
from bibtexparser.bparser import BibTexParser
from bibtexparser.customization import convert_to_unicode

from zotero.utils.zotero_backend import get_client

# BibTeX entry type → Zotero item type
_TYPE_MAP = {
    "article": "journalArticle",
    "book": "book",
    "booklet": "book",
    "inbook": "bookSection",
    "incollection": "bookSection",
    "inproceedings": "conferencePaper",
    "conference": "conferencePaper",
    "mastersthesis": "thesis",
    "phdthesis": "thesis",
    "techreport": "report",
    "report": "report",
    "misc": "document",
    "online": "webpage",
    "electronic": "webpage",
    "patent": "patent",
    "unpublished": "manuscript",
    "manual": "report",
}


def _parse_authors(author_str: str, creator_type: str = "author") -> list[dict]:
    """Parse a BibTeX author/editor string into Zotero creator dicts."""
    creators = []
    for part in re.split(r"\s+and\s+", author_str, flags=re.IGNORECASE):
        part = part.strip()
        if not part:
            continue
        if "," in part:
            # "Last, First" format
            last, _, first = part.partition(",")
            creators.append({
                "creatorType": creator_type,
                "lastName": last.strip(),
                "firstName": first.strip(),
            })
        else:
            # "First Last" format — last word is surname
            tokens = part.split()
            if len(tokens) == 1:
                creators.append({
                    "creatorType": creator_type,
                    "lastName": tokens[0],
                    "firstName": "",
                })
            else:
                creators.append({
                    "creatorType": creator_type,
                    "lastName": tokens[-1],
                    "firstName": " ".join(tokens[:-1]),
                })
    return creators


def _entry_to_zotero(entry: dict) -> dict:
    """Convert a bibtexparser entry dict to a Zotero item dict."""
    bib_type = entry.get("ENTRYTYPE", "misc").lower()
    item_type = _TYPE_MAP.get(bib_type, "document")

    item: dict = {"itemType": item_type}

    # Title
    if "title" in entry:
        item["title"] = entry["title"]

    # Date
    year = entry.get("year", "")
    month = entry.get("month", "")
    if year and month:
        item["date"] = f"{month} {year}"
    elif year:
        item["date"] = year

    # Creators
    creators = []
    if "author" in entry:
        creators.extend(_parse_authors(entry["author"], "author"))
    if "editor" in entry:
        creators.extend(_parse_authors(entry["editor"], "editor"))
    if creators:
        item["creators"] = creators

    # Publication-specific fields
    if item_type == "journalArticle":
        if "journal" in entry:
            item["publicationTitle"] = entry["journal"]
        elif "journaltitle" in entry:
            item["publicationTitle"] = entry["journaltitle"]
        if "issn" in entry:
            item["ISSN"] = entry["issn"]

    elif item_type in ("bookSection", "conferencePaper"):
        if "booktitle" in entry:
            key = "proceedingsTitle" if item_type == "conferencePaper" else "bookTitle"
            item[key] = entry["booktitle"]

    elif item_type == "thesis":
        if "school" in entry:
            item["university"] = entry["school"]
        if bib_type == "phdthesis":
            item["thesisType"] = "PhD thesis"
        elif bib_type == "mastersthesis":
            item["thesisType"] = "Master's thesis"

    elif item_type == "report":
        if "institution" in entry:
            item["institution"] = entry["institution"]
        if "number" in entry:
            item["reportNumber"] = entry["number"]

    # Common fields
    for bib_key, zot_key in [
        ("volume", "volume"),
        ("number", "issue"),
        ("pages", "pages"),
        ("publisher", "publisher"),
        ("address", "place"),
        ("edition", "edition"),
        ("series", "series"),
        ("chapter", "section"),
        ("language", "language"),
        ("isbn", "ISBN"),
        ("url", "url"),
        ("doi", "DOI"),
        ("abstract", "abstractNote"),
    ]:
        if bib_key in entry and entry[bib_key]:
            item[zot_key] = entry[bib_key]

    # Extra: note + howpublished
    extra_parts = []
    if "note" in entry:
        extra_parts.append(entry["note"])
    if "howpublished" in entry:
        extra_parts.append(entry["howpublished"])
    if extra_parts:
        item["extra"] = "\n".join(extra_parts)

    # Tags from keywords
    if "keywords" in entry:
        tags = [t.strip() for t in re.split(r"[,;]", entry["keywords"]) if t.strip()]
        if tags:
            item["tags"] = [{"tag": t} for t in tags]

    return item


def parse_bib_file(path: str) -> list[dict]:
    """Parse a .bib file and return a list of Zotero item dicts."""
    parser = BibTexParser(common_strings=True)
    parser.customization = convert_to_unicode
    with open(path, encoding="utf-8") as f:
        bib_db = bibtexparser.load(f, parser=parser)
    return [_entry_to_zotero(e) for e in bib_db.entries]


def import_bib(
    config: dict,
    path: str,
    collection_key: str | None = None,
    dry_run: bool = False,
) -> dict:
    """Import a BibTeX file into the Zotero library.

    Args:
        config: Loaded credentials dict.
        path: Path to the .bib file.
        collection_key: If given, add imported items to this collection.
        dry_run: Parse and return items without uploading.

    Returns:
        Dict with keys: parsed, imported, failed, skipped, items (on dry_run).
    """
    items = parse_bib_file(path)

    if dry_run:
        return {"parsed": len(items), "dry_run": True, "items": items}

    zot = get_client(config)

    # Zotero API accepts up to 50 items per create_items call
    BATCH = 50
    imported_keys = []
    failed = []

    for i in range(0, len(items), BATCH):
        batch = items[i : i + BATCH]
        result = zot.create_items(batch)
        for idx, item in result.get("successful", {}).items():
            imported_keys.append(item.get("key") or item.get("data", {}).get("key"))
        for idx, err in result.get("failed", {}).items():
            failed.append({"index": int(idx) + i, "error": err})

    # Add to collection if specified
    if collection_key and imported_keys:
        for key in imported_keys:
            try:
                item_obj = zot.item(key)
                zot.addto_collection(collection_key, item_obj)
            except Exception as e:
                # Non-fatal: item was created, just not added to collection
                failed.append({"key": key, "collection_error": str(e)})

    return {
        "parsed": len(items),
        "imported": len(imported_keys),
        "failed": len(failed),
        "keys": imported_keys,
        "errors": failed,
    }
