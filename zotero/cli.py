"""cli-anything-zotero — Zotero CLI entry point."""

import json
import sys

import click

from zotero.core import collections as coll_mod
from zotero.core import config as config_mod
from zotero.core import export as export_mod
from zotero.core import items as items_mod
from zotero.core import search as search_mod
from zotero.core import tags as tags_mod
from zotero.core.session import Session
from zotero.utils.repl_skin import ReplSkin
from zotero.utils.zotero_backend import load_config

VERSION = "1.0.0"
skin = ReplSkin("zotero", version=VERSION)


# ── Helpers ───────────────────────────────────────────────────────────


def _cfg(ctx: click.Context) -> dict:
    """Load config, exit with error if not configured."""
    try:
        return load_config()
    except RuntimeError as e:
        if ctx.obj.get("as_json"):
            click.echo(json.dumps({"error": str(e)}))
        else:
            skin.error(str(e))
        sys.exit(1)


def _out(ctx: click.Context, data, *, success_msg: str = "") -> None:
    """Print data as JSON or human-readable."""
    if ctx.obj.get("as_json"):
        click.echo(json.dumps(data, indent=2, default=str))
    else:
        if success_msg:
            skin.success(success_msg)
        if isinstance(data, list):
            _print_list(data)
        elif isinstance(data, dict):
            _print_dict(data)
        else:
            click.echo(str(data))


def _print_list(items: list) -> None:
    if not items:
        skin.info("No results.")
        return
    first = items[0]
    if isinstance(first, dict) and "data" in first:
        # Zotero items/collections
        headers = ["key", "type", "title/name"]
        rows = []
        for it in items:
            d = it.get("data", it)
            key = d.get("key", it.get("key", ""))
            itype = d.get("itemType", d.get("collectionType", "collection"))
            title = d.get("title", d.get("name", ""))
            rows.append([key, itype, title[:60]])
        skin.table(headers, rows)
    elif isinstance(first, dict) and "tag" in first:
        # Tags
        headers = ["tag", "type"]
        rows = [[t["tag"], str(t.get("type", 0))] for t in items]
        skin.table(headers, rows)
    elif isinstance(first, dict) and "itemType" in first:
        # Item types
        headers = ["itemType", "localized"]
        rows = [[t["itemType"], t.get("localized", "")] for t in items]
        skin.table(headers, rows)
    else:
        for item in items:
            click.echo(json.dumps(item, default=str))


def _print_dict(data: dict) -> None:
    if "data" in data:
        d = data["data"]
        skin.status_block(
            {k: str(v)[:80] for k, v in d.items() if v not in ("", [], None)},
            title=d.get("title", d.get("name", data.get("key", "Item"))),
        )
    elif "successful" in data:
        for idx, item in data["successful"].items():
            skin.success(f"[{idx}] key={item.get('key', '?')}")
        if data.get("failed"):
            for idx, err in data["failed"].items():
                skin.error(f"[{idx}] {err.get('message', err)}")
    else:
        skin.status_block({k: str(v)[:80] for k, v in data.items()})


# ── Root group ────────────────────────────────────────────────────────


@click.group(invoke_without_command=True, context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
@click.version_option(VERSION, prog_name="cli-anything-zotero")
@click.pass_context
def main(ctx: click.Context, as_json: bool) -> None:
    """Zotero CLI — manage your Zotero library from the command line.

    Run without arguments to enter interactive REPL mode.
    Use --json for machine-readable output in any command.
    """
    ctx.ensure_object(dict)
    ctx.obj["as_json"] = as_json
    if ctx.invoked_subcommand is None:
        ctx.invoke(repl)


# ── Config ────────────────────────────────────────────────────────────


@main.group()
def config() -> None:
    """Manage Zotero API credentials."""


@config.command("setup")
@click.option("--api-key", prompt="Zotero API key", help="Your Zotero API key (from zotero.org/settings/keys)")
@click.option("--user-id", prompt="User/Group ID", help="Your numeric Zotero user ID or group ID")
@click.option("--library-type", default="user", show_default=True,
              type=click.Choice(["user", "group"]), help="Library type")
@click.option("--local", "use_local", is_flag=True,
              help="Use local Zotero HTTP API (requires Zotero running on localhost:23119)")
@click.pass_context
def config_setup(ctx: click.Context, api_key: str, user_id: str,
                 library_type: str, use_local: bool) -> None:
    """Configure Zotero API credentials."""
    config_mod.setup_config(api_key, user_id, library_type, use_local)
    _out(ctx, {"status": "ok"}, success_msg="Configuration saved")


@config.command("show")
@click.pass_context
def config_show(ctx: click.Context) -> None:
    """Show current configuration (API key masked)."""
    try:
        cfg = config_mod.show_config()
        _out(ctx, cfg)
    except RuntimeError as e:
        skin.error(str(e))
        sys.exit(1)


@config.command("test")
@click.pass_context
def config_test(ctx: click.Context) -> None:
    """Test connectivity to the Zotero API."""
    try:
        result = config_mod.test_connection()
        _out(ctx, result, success_msg="Connected to Zotero API")
    except Exception as e:
        if ctx.obj.get("as_json"):
            click.echo(json.dumps({"error": str(e)}))
        else:
            skin.error(f"Connection failed: {e}")
        sys.exit(1)


# ── Items ─────────────────────────────────────────────────────────────


@main.group()
def items() -> None:
    """List, create, update, and delete items."""


@items.command("list")
@click.option("-l", "--limit", default=25, show_default=True, help="Max items to return")
@click.option("-c", "--collection", "collection_key", default=None, help="Filter by collection key")
@click.option("-t", "--type", "item_type", default=None, help="Filter by item type (e.g. journalArticle)")
@click.option("--tag", default=None, help="Filter by tag")
@click.option("--sort", default="dateAdded", show_default=True,
              type=click.Choice(["dateAdded", "dateModified", "title", "creator", "date"]))
@click.option("--asc", "direction", flag_value="asc")
@click.option("--desc", "direction", flag_value="desc", default=True)
@click.pass_context
def items_list(ctx: click.Context, limit: int, collection_key: str | None,
               item_type: str | None, tag: str | None, sort: str, direction: str) -> None:
    """List library items."""
    cfg = _cfg(ctx)
    result = items_mod.list_items(cfg, limit=limit, collection_key=collection_key,
                                   item_type=item_type, tag=tag, sort=sort, direction=direction)
    _out(ctx, result)


@items.command("get")
@click.argument("key")
@click.pass_context
def items_get(ctx: click.Context, key: str) -> None:
    """Get a single item by key."""
    cfg = _cfg(ctx)
    result = items_mod.get_item(cfg, key)
    _out(ctx, result)


@items.command("children")
@click.argument("key")
@click.pass_context
def items_children(ctx: click.Context, key: str) -> None:
    """List child items (attachments, notes) of an item."""
    cfg = _cfg(ctx)
    result = items_mod.get_children(cfg, key)
    _out(ctx, result)


@items.command("create")
@click.option("-t", "--type", "item_type", required=True, help="Item type (e.g. journalArticle)")
@click.option("--title", default="", help="Item title")
@click.option("--author", default="", help="Author(s), comma-separated: 'Last, First'")
@click.option("--year", default="", help="Publication year")
@click.option("--doi", default="", help="DOI")
@click.option("--url", default="", help="URL")
@click.option("--journal", default="", help="Publication title / journal name")
@click.option("--abstract", default="", help="Abstract note")
@click.option("--tags", default="", help="Comma-separated tags")
@click.option("--fields-json", default=None, help="Extra fields as JSON string")
@click.pass_context
def items_create(ctx: click.Context, item_type: str, title: str, author: str,
                 year: str, doi: str, url: str, journal: str, abstract: str,
                 tags: str, fields_json: str | None) -> None:
    """Create a new item."""
    cfg = _cfg(ctx)
    session = Session()

    fields: dict = {}
    if title:
        fields["title"] = title
    if year:
        fields["date"] = year
    if doi:
        fields["DOI"] = doi
    if url:
        fields["url"] = url
    if journal:
        fields["publicationTitle"] = journal
    if abstract:
        fields["abstractNote"] = abstract
    if author:
        creators = []
        for part in author.split(","):
            part = part.strip()
            if " " in part:
                last, first = part.split(" ", 1)
            else:
                last, first = part, ""
            creators.append({"creatorType": "author", "lastName": last, "firstName": first})
        fields["creators"] = creators
    if tags:
        fields["tags"] = [{"tag": t.strip()} for t in tags.split(",") if t.strip()]
    if fields_json:
        fields.update(json.loads(fields_json))

    result = items_mod.create_item(cfg, item_type, fields, session=session)
    _out(ctx, result, success_msg="Item created")


@items.command("update")
@click.argument("key")
@click.option("--title", default=None)
@click.option("--year", default=None)
@click.option("--doi", default=None)
@click.option("--url", default=None)
@click.option("--abstract", default=None)
@click.option("--fields-json", default=None, help="Fields to update as JSON string")
@click.pass_context
def items_update(ctx: click.Context, key: str, title: str | None, year: str | None,
                 doi: str | None, url: str | None, abstract: str | None,
                 fields_json: str | None) -> None:
    """Update fields on an existing item."""
    cfg = _cfg(ctx)
    session = Session()

    fields: dict = {}
    if title is not None:
        fields["title"] = title
    if year is not None:
        fields["date"] = year
    if doi is not None:
        fields["DOI"] = doi
    if url is not None:
        fields["url"] = url
    if abstract is not None:
        fields["abstractNote"] = abstract
    if fields_json:
        fields.update(json.loads(fields_json))

    if not fields:
        skin.warning("No fields to update. Use --title, --year, --doi, --url, --abstract, or --fields-json.")
        sys.exit(1)

    result = items_mod.update_item(cfg, key, fields, session=session)
    _out(ctx, result, success_msg=f"Item {key} updated")


@items.command("trash")
@click.argument("key")
@click.pass_context
def items_trash(ctx: click.Context, key: str) -> None:
    """Move an item to trash (soft delete, reversible via undo)."""
    cfg = _cfg(ctx)
    session = Session()
    result = items_mod.trash_item(cfg, key, session=session)
    _out(ctx, result, success_msg=f"Item {key} moved to trash")


@items.command("delete")
@click.argument("key")
@click.option("--force", is_flag=True, help="Skip confirmation prompt")
@click.pass_context
def items_delete(ctx: click.Context, key: str, force: bool) -> None:
    """Permanently delete an item (irreversible — use trash instead)."""
    cfg = _cfg(ctx)
    if not force:
        click.confirm(f"Permanently delete item {key}? This cannot be undone.", abort=True)
    session = Session()
    items_mod.delete_item(cfg, key, session=session)
    _out(ctx, {"key": key, "deleted": True}, success_msg=f"Item {key} permanently deleted")


@items.command("restore")
@click.argument("key")
@click.pass_context
def items_restore(ctx: click.Context, key: str) -> None:
    """Restore a trashed item."""
    cfg = _cfg(ctx)
    result = items_mod.restore_item(cfg, key)
    _out(ctx, result, success_msg=f"Item {key} restored from trash")


@items.command("trash-list")
@click.option("-l", "--limit", default=25, show_default=True)
@click.pass_context
def items_trash_list(ctx: click.Context, limit: int) -> None:
    """List items currently in trash."""
    cfg = _cfg(ctx)
    result = items_mod.list_trash(cfg, limit=limit)
    _out(ctx, result)


@items.command("template")
@click.argument("item_type")
@click.pass_context
def items_template(ctx: click.Context, item_type: str) -> None:
    """Get a blank item template for the given type."""
    cfg = _cfg(ctx)
    result = items_mod.get_template(cfg, item_type)
    _out(ctx, result)


@items.command("types")
@click.pass_context
def items_types(ctx: click.Context) -> None:
    """List all valid item types."""
    cfg = _cfg(ctx)
    result = items_mod.list_item_types(cfg)
    _out(ctx, result)


@items.command("fields")
@click.argument("item_type")
@click.pass_context
def items_fields(ctx: click.Context, item_type: str) -> None:
    """List valid fields for an item type."""
    cfg = _cfg(ctx)
    result = items_mod.list_item_fields(cfg, item_type)
    _out(ctx, result)


@items.command("count")
@click.pass_context
def items_count(ctx: click.Context) -> None:
    """Return the total item count in the library."""
    cfg = _cfg(ctx)
    n = items_mod.count_items(cfg)
    _out(ctx, {"count": n}, success_msg=f"Library contains {n} items")


# ── Collections ───────────────────────────────────────────────────────


@main.group()
def collections() -> None:
    """Manage collections."""


@collections.command("list")
@click.option("-p", "--parent", "parent_key", default=None, help="List sub-collections of this key")
@click.option("--all", "show_all", is_flag=True, help="Recursively list all collections")
@click.pass_context
def collections_list(ctx: click.Context, parent_key: str | None, show_all: bool) -> None:
    """List collections."""
    cfg = _cfg(ctx)
    if show_all:
        result = coll_mod.all_collections(cfg)
    else:
        result = coll_mod.list_collections(cfg, parent_key=parent_key)
    _out(ctx, result)


@collections.command("get")
@click.argument("key")
@click.pass_context
def collections_get(ctx: click.Context, key: str) -> None:
    """Get a single collection by key."""
    cfg = _cfg(ctx)
    result = coll_mod.get_collection(cfg, key)
    _out(ctx, result)


@collections.command("create")
@click.option("-n", "--name", required=True, help="Collection name")
@click.option("-p", "--parent", "parent_key", default=None, help="Parent collection key")
@click.pass_context
def collections_create(ctx: click.Context, name: str, parent_key: str | None) -> None:
    """Create a new collection."""
    cfg = _cfg(ctx)
    session = Session()
    result = coll_mod.create_collection(cfg, name, parent_key=parent_key, session=session)
    _out(ctx, result, success_msg=f"Collection '{name}' created")


@collections.command("update")
@click.argument("key")
@click.option("-n", "--name", required=True, help="New collection name")
@click.pass_context
def collections_update(ctx: click.Context, key: str, name: str) -> None:
    """Rename a collection."""
    cfg = _cfg(ctx)
    session = Session()
    result = coll_mod.update_collection(cfg, key, name, session=session)
    _out(ctx, result, success_msg=f"Collection {key} renamed to '{name}'")


@collections.command("delete")
@click.argument("key")
@click.option("--force", is_flag=True)
@click.pass_context
def collections_delete(ctx: click.Context, key: str, force: bool) -> None:
    """Delete a collection (items are not deleted)."""
    cfg = _cfg(ctx)
    if not force:
        click.confirm(f"Delete collection {key}?", abort=True)
    session = Session()
    coll_mod.delete_collection(cfg, key, session=session)
    _out(ctx, {"key": key, "deleted": True}, success_msg=f"Collection {key} deleted")


@collections.command("add-item")
@click.argument("collection_key")
@click.argument("item_key")
@click.pass_context
def collections_add_item(ctx: click.Context, collection_key: str, item_key: str) -> None:
    """Add an item to a collection."""
    cfg = _cfg(ctx)
    session = Session()
    coll_mod.add_item_to_collection(cfg, collection_key, item_key, session=session)
    _out(ctx, {"collection": collection_key, "item": item_key},
         success_msg=f"Item {item_key} added to collection {collection_key}")


@collections.command("remove-item")
@click.argument("collection_key")
@click.argument("item_key")
@click.pass_context
def collections_remove_item(ctx: click.Context, collection_key: str, item_key: str) -> None:
    """Remove an item from a collection."""
    cfg = _cfg(ctx)
    session = Session()
    coll_mod.remove_item_from_collection(cfg, collection_key, item_key, session=session)
    _out(ctx, {"collection": collection_key, "item": item_key},
         success_msg=f"Item {item_key} removed from collection {collection_key}")


@collections.command("count")
@click.argument("key")
@click.pass_context
def collections_count(ctx: click.Context, key: str) -> None:
    """Return the item count in a collection."""
    cfg = _cfg(ctx)
    n = coll_mod.collection_item_count(cfg, key)
    _out(ctx, {"collection": key, "count": n}, success_msg=f"Collection contains {n} items")


# ── Tags ──────────────────────────────────────────────────────────────


@main.group()
def tags() -> None:
    """Manage tags."""


@tags.command("list")
@click.option("-i", "--item", "item_key", default=None, help="List tags for this item key")
@click.option("-c", "--collection", "collection_key", default=None, help="List tags for this collection key")
@click.option("-l", "--limit", default=100, show_default=True)
@click.pass_context
def tags_list(ctx: click.Context, item_key: str | None, collection_key: str | None, limit: int) -> None:
    """List tags."""
    cfg = _cfg(ctx)
    result = tags_mod.list_tags(cfg, item_key=item_key, collection_key=collection_key, limit=limit)
    _out(ctx, result)


@tags.command("add")
@click.argument("item_key")
@click.argument("tag_names", nargs=-1, required=True)
@click.pass_context
def tags_add(ctx: click.Context, item_key: str, tag_names: tuple[str, ...]) -> None:
    """Add one or more tags to an item."""
    cfg = _cfg(ctx)
    session = Session()
    tags_mod.add_tags(cfg, item_key, list(tag_names), session=session)
    _out(ctx, {"item": item_key, "added_tags": list(tag_names)},
         success_msg=f"Added {len(tag_names)} tag(s) to {item_key}")


@tags.command("remove")
@click.argument("item_key")
@click.argument("tag_names", nargs=-1, required=True)
@click.pass_context
def tags_remove(ctx: click.Context, item_key: str, tag_names: tuple[str, ...]) -> None:
    """Remove specific tags from an item."""
    cfg = _cfg(ctx)
    session = Session()
    result = tags_mod.remove_tags_from_item(cfg, item_key, list(tag_names), session=session)
    _out(ctx, result, success_msg=f"Removed tags from {item_key}")


@tags.command("delete")
@click.argument("tag_names", nargs=-1, required=True)
@click.option("--force", is_flag=True)
@click.pass_context
def tags_delete(ctx: click.Context, tag_names: tuple[str, ...], force: bool) -> None:
    """Delete tags from the entire library (irreversible)."""
    cfg = _cfg(ctx)
    if not force:
        click.confirm(f"Delete tags {list(tag_names)} library-wide?", abort=True)
    session = Session()
    tags_mod.delete_tags(cfg, list(tag_names), session=session)
    _out(ctx, {"deleted_tags": list(tag_names)}, success_msg="Tags deleted from library")


# ── Search ────────────────────────────────────────────────────────────


@main.group()
def search() -> None:
    """Search items."""


@search.command("query")
@click.argument("query_string")
@click.option("-l", "--limit", default=25, show_default=True)
@click.option("--mode", default="titleCreatorYear", show_default=True,
              type=click.Choice(["titleCreatorYear", "everything"]),
              help="Search mode: titleCreatorYear (fast) or everything (full-text)")
@click.pass_context
def search_query(ctx: click.Context, query_string: str, limit: int, mode: str) -> None:
    """Search items by query string."""
    cfg = _cfg(ctx)
    result = search_mod.search_items(cfg, query_string, limit=limit, qmode=mode)
    _out(ctx, result)


@search.command("by-tag")
@click.argument("tag")
@click.option("-l", "--limit", default=25, show_default=True)
@click.pass_context
def search_by_tag(ctx: click.Context, tag: str, limit: int) -> None:
    """Find all items with a specific tag."""
    cfg = _cfg(ctx)
    result = search_mod.search_by_tag(cfg, tag, limit=limit)
    _out(ctx, result)


@search.command("in-collection")
@click.argument("collection_key")
@click.argument("query_string", required=False, default=None)
@click.option("-l", "--limit", default=25, show_default=True)
@click.pass_context
def search_in_collection(ctx: click.Context, collection_key: str,
                          query_string: str | None, limit: int) -> None:
    """Search items within a specific collection."""
    cfg = _cfg(ctx)
    result = search_mod.search_by_collection(cfg, collection_key, query=query_string, limit=limit)
    _out(ctx, result)


# ── Export ────────────────────────────────────────────────────────────


@main.group()
def export() -> None:
    """Export citations to various formats."""


@export.command("items")
@click.argument("keys", nargs=-1)
@click.option("-f", "--format", "fmt", default="bibtex", show_default=True,
              type=click.Choice(list(export_mod.EXPORT_FORMATS.keys())),
              help="Export format")
@click.option("-c", "--collection", "collection_key", default=None,
              help="Export all items from this collection")
@click.option("-l", "--limit", default=100, show_default=True)
@click.option("-o", "--output", "output_path", default=None, help="Output file path")
@click.pass_context
def export_items(ctx: click.Context, keys: tuple[str, ...], fmt: str,
                 collection_key: str | None, limit: int, output_path: str | None) -> None:
    """Export items to a citation format."""
    cfg = _cfg(ctx)
    result = export_mod.export_items(
        cfg,
        keys=list(keys) if keys else None,
        format=fmt,
        collection_key=collection_key,
        limit=limit,
        output_path=output_path,
    )
    if ctx.obj.get("as_json"):
        click.echo(json.dumps({"content": result, "format": fmt}))
    else:
        if output_path:
            skin.success(f"Exported to {output_path}")
        else:
            click.echo(result)


@export.command("formats")
@click.pass_context
def export_formats(ctx: click.Context) -> None:
    """List available export formats."""
    fmts = export_mod.list_formats()
    _out(ctx, fmts)


# ── Session / undo-redo ───────────────────────────────────────────────


@main.group()
def session() -> None:
    """Undo, redo, and inspect operation history."""


@session.command("undo")
@click.pass_context
def session_undo(ctx: click.Context) -> None:
    """Undo the last reversible operation."""
    cfg = _cfg(ctx)
    s = Session()

    if not s.can_undo:
        skin.warning("Nothing to undo.")
        return

    op = s.pop_undo()
    op_type = op.get("type", "unknown")

    try:
        if op_type == "create_item":
            items_mod.delete_item(cfg, op["key"])
            _out(ctx, op, success_msg=f"Undone: deleted created item {op['key']}")

        elif op_type == "update_item":
            zot_item = items_mod.get_item(cfg, op["key"])
            zot_item["data"].update(op["before"])
            from zotero.utils.zotero_backend import get_client
            get_client(cfg).update_item(zot_item)
            _out(ctx, op, success_msg=f"Undone: restored item {op['key']} to previous state")

        elif op_type == "trash_item":
            items_mod.restore_item(cfg, op["key"])
            _out(ctx, op, success_msg=f"Undone: restored trashed item {op['key']}")

        elif op_type == "create_collection":
            coll_mod.delete_collection(cfg, op["key"])
            _out(ctx, op, success_msg=f"Undone: deleted created collection {op['key']}")

        elif op_type == "update_collection":
            coll_mod.update_collection(cfg, op["key"], op["before_name"])
            _out(ctx, op, success_msg=f"Undone: renamed collection {op['key']} back to '{op['before_name']}'")

        elif op_type == "add_to_collection":
            coll_mod.remove_item_from_collection(cfg, op["collection_key"], op["item_key"])
            _out(ctx, op, success_msg=f"Undone: removed item from collection")

        elif op_type == "remove_from_collection":
            coll_mod.add_item_to_collection(cfg, op["collection_key"], op["item_key"])
            _out(ctx, op, success_msg=f"Undone: re-added item to collection")

        elif op_type == "add_tags":
            tags_mod.remove_tags_from_item(cfg, op["item_key"], op["tags"])
            _out(ctx, op, success_msg=f"Undone: removed tags from item")

        elif op.get("irreversible"):
            skin.warning(f"Operation '{op_type}' cannot be undone: {op.get('description', '')}")

        else:
            skin.warning(f"Undo not implemented for operation type: {op_type}")

    except Exception as e:
        skin.error(f"Undo failed: {e}")
        sys.exit(1)


@session.command("redo")
@click.pass_context
def session_redo(ctx: click.Context) -> None:
    """Redo the last undone operation (re-applies it)."""
    s = Session()
    if not s.can_redo:
        skin.warning("Nothing to redo.")
        return
    op = s.pop_redo()
    _out(ctx, op, success_msg=f"Re-applied: {op.get('description', op.get('type', '?'))}")
    skin.info("Note: redo restores the operation to the undo stack — rerun the original command to re-execute.")


@session.command("history")
@click.option("-n", default=10, show_default=True, help="Number of recent operations to show")
@click.pass_context
def session_history(ctx: click.Context, n: int) -> None:
    """Show recent operation history."""
    s = Session()
    history = s.history()[-n:]
    if not history:
        skin.info("No operation history.")
        return
    if ctx.obj.get("as_json"):
        click.echo(json.dumps(history, indent=2, default=str))
    else:
        skin.section("Operation History")
        for i, op in enumerate(reversed(history), 1):
            irreversible = " [irreversible]" if op.get("irreversible") else ""
            click.echo(f"  {i:2}. {op.get('description', op.get('type', '?'))}{irreversible}")


@session.command("status")
@click.pass_context
def session_status(ctx: click.Context) -> None:
    """Show undo/redo stack status."""
    s = Session()
    data = {
        "can_undo": s.can_undo,
        "undo_stack_size": len(s.undo_stack),
        "can_redo": s.can_redo,
        "redo_stack_size": len(s.redo_stack),
    }
    _out(ctx, data)


@session.command("clear")
@click.pass_context
def session_clear(ctx: click.Context) -> None:
    """Clear undo/redo history."""
    s = Session()
    s.clear()
    _out(ctx, {"cleared": True}, success_msg="Session history cleared")


# ── REPL ──────────────────────────────────────────────────────────────


@main.command("repl")
@click.pass_context
def repl(ctx: click.Context) -> None:
    """Start the interactive REPL (default when no subcommand given)."""
    skin.print_banner()

    # Show config status
    try:
        cfg = load_config()
        skin.info(
            f"Library: {cfg.get('library_type', 'user')} / {cfg.get('user_id', '?')} "
            f"({'local' if cfg.get('use_local') else 'cloud'})"
        )
    except RuntimeError:
        skin.warning("Not configured. Run: config setup")

    skin.info("Type 'help' to list commands, 'quit' to exit.\n")

    COMMANDS = {
        "items list": "List library items",
        "items get <key>": "Get a single item",
        "items create -t <type>": "Create a new item",
        "items update <key>": "Update item fields",
        "items trash <key>": "Move item to trash",
        "items delete <key>": "Permanently delete item",
        "collections list": "List collections",
        "collections create -n <name>": "Create a collection",
        "tags list": "List all tags",
        "tags add <key> <tag>": "Add tag to item",
        "search query <q>": "Search items",
        "export items -f bibtex": "Export to BibTeX",
        "session undo": "Undo last operation",
        "session history": "Show operation history",
        "config setup": "Configure API credentials",
        "help": "Show this help",
        "quit / exit": "Exit REPL",
    }

    pt_session = skin.create_prompt_session()

    while True:
        try:
            line = skin.get_input(pt_session).strip()
        except (KeyboardInterrupt, EOFError):
            break

        if not line:
            continue

        if line in ("quit", "exit", "q"):
            break

        if line == "help":
            skin.help(COMMANDS)
            continue

        # Parse and dispatch through Click
        args = line.split()
        try:
            standalone_mode = False
            obj = {"as_json": False}
            main.main(args=args, standalone_mode=standalone_mode, obj=obj)
        except SystemExit:
            pass
        except click.exceptions.UsageError as e:
            skin.error(str(e))
        except Exception as e:
            skin.error(str(e))

    skin.print_goodbye()


# ── Local (offline SQLite) commands ──────────────────────────────────


@main.group()
def local() -> None:
    """Read local Zotero library directly (no API key required, offline)."""


@local.command("list")
@click.option("-l", "--limit", default=25, show_default=True)
@click.option("-t", "--type", "item_type", default=None, help="Filter by item type")
@click.option("--tag", default=None, help="Filter by tag")
@click.option("-c", "--collection", "collection_key", default=None, help="Filter by collection key")
@click.option("-q", "--query", default=None, help="Search in any field value")
@click.pass_context
def local_list(ctx: click.Context, limit: int, item_type: str | None,
               tag: str | None, collection_key: str | None, query: str | None) -> None:
    """List items from the local Zotero database (offline)."""
    from zotero.utils.local_backend import list_items as local_list_items
    try:
        results = local_list_items(limit=limit, item_type=item_type, tag=tag,
                                   collection_key=collection_key, query=query)
        if ctx.obj.get("as_json"):
            click.echo(json.dumps(results, indent=2, default=str))
        else:
            if not results:
                skin.info("No items found.")
                return
            headers = ["key", "type", "title"]
            rows = [[r["key"], r["itemType"], (r["title"] or "")[:60]] for r in results]
            skin.table(headers, rows)
    except RuntimeError as e:
        skin.error(str(e))
        sys.exit(1)


@local.command("get")
@click.argument("key")
@click.pass_context
def local_get(ctx: click.Context, key: str) -> None:
    """Get full metadata for a local item by key."""
    from zotero.utils.local_backend import get_item_metadata
    try:
        result = get_item_metadata(key)
        if ctx.obj.get("as_json"):
            click.echo(json.dumps(result, indent=2, default=str))
        else:
            creators = ", ".join(
                f"{c['lastName']}, {c['firstName']}" for c in result.get("creators", [])
            )
            fields = {k: str(v)[:80] for k, v in result.items()
                      if k not in ("creators", "tags", "collections", "attachments", "pdf")
                      and v not in ("", [], None)}
            skin.status_block(fields, title=result.get("title", key))
            if creators:
                skin.status("Creators", creators)
            if result.get("tags"):
                skin.status("Tags", ", ".join(result["tags"]))
            if result.get("collections"):
                skin.status("Collections", ", ".join(c["name"] for c in result["collections"]))
            if result.get("attachments"):
                skin.section("Attachments")
                for att in result["attachments"]:
                    exists = "✓" if att["exists"] else "✗"
                    skin.info(f"[{exists}] {att['contentType']} — {att['filename']}")
    except (KeyError, RuntimeError) as e:
        skin.error(str(e))
        sys.exit(1)


@local.command("collections")
@click.option("-p", "--parent", "parent_key", default=None, help="List sub-collections")
@click.pass_context
def local_collections(ctx: click.Context, parent_key: str | None) -> None:
    """List collections in the local library."""
    from zotero.utils.local_backend import list_collections as local_list_colls
    try:
        results = local_list_colls(parent_key=parent_key)
        if ctx.obj.get("as_json"):
            click.echo(json.dumps(results, indent=2, default=str))
        else:
            if not results:
                skin.info("No collections found.")
                return
            headers = ["key", "name", "items"]
            rows = [[r["key"], r["name"], str(r["itemCount"])] for r in results]
            skin.table(headers, rows)
    except RuntimeError as e:
        skin.error(str(e))
        sys.exit(1)


@local.command("count")
@click.option("-t", "--type", "item_type", default=None)
@click.pass_context
def local_count(ctx: click.Context, item_type: str | None) -> None:
    """Count items in the local library."""
    from zotero.utils.local_backend import count_items as local_count_items
    try:
        n = local_count_items(item_type=item_type)
        _out(ctx, {"count": n}, success_msg=f"Local library contains {n} items")
    except RuntimeError as e:
        skin.error(str(e))
        sys.exit(1)


@local.command("pdf")
@click.argument("key")
@click.option("-p", "--pages", "max_pages", default=None, type=int,
              help="Max pages to extract (default: all)")
@click.option("--text-only", is_flag=True, help="Output only the extracted text")
@click.pass_context
def local_pdf(ctx: click.Context, key: str, max_pages: int | None, text_only: bool) -> None:
    """Extract text from a PDF attachment of a local item."""
    from zotero.utils.local_backend import get_item_with_pdf
    try:
        result = get_item_with_pdf(key, max_pages=max_pages)
        pdf = result.get("pdf")

        if pdf is None:
            skin.warning(f"No PDF attachment found for item {key}")
            return

        if "error" in pdf:
            skin.error(f"PDF read error: {pdf['error']}")
            sys.exit(1)

        if text_only:
            click.echo(pdf["full_text"])
            return

        if ctx.obj.get("as_json"):
            click.echo(json.dumps(pdf, indent=2, default=str))
        else:
            skin.status_block({
                "Item": result.get("title", key),
                "PDF": pdf["path"],
                "Pages": f"{pdf['pages_extracted']} / {pdf['page_count']}",
                "Characters": f"{pdf['char_count']:,}",
            }, title="PDF Extracted")
            print()
            click.echo(pdf["full_text"])
    except (KeyError, FileNotFoundError, RuntimeError) as e:
        skin.error(str(e))
        sys.exit(1)


@local.command("attachments")
@click.argument("key")
@click.pass_context
def local_attachments(ctx: click.Context, key: str) -> None:
    """List attachments for a local item."""
    from zotero.utils.local_backend import list_item_attachments
    try:
        results = list_item_attachments(key)
        if ctx.obj.get("as_json"):
            click.echo(json.dumps(results, indent=2, default=str))
        else:
            if not results:
                skin.info(f"No attachments for {key}")
                return
            headers = ["key", "type", "filename", "exists"]
            rows = [
                [r["key"], r["contentType"], r["filename"][:50], "yes" if r["exists"] else "no"]
                for r in results
            ]
            skin.table(headers, rows)
    except (KeyError, RuntimeError) as e:
        skin.error(str(e))
        sys.exit(1)


# ── Import ────────────────────────────────────────────────────────────


@main.group("import")
def import_group() -> None:
    """Import references into the Zotero library."""


@import_group.command("bib")
@click.argument("path", type=click.Path(exists=True, dir_okay=False))
@click.option("-c", "--collection", "collection_key", default=None,
              help="Add imported items to this collection key")
@click.option("--dry-run", is_flag=True,
              help="Parse only — show what would be imported without uploading")
@click.pass_context
def import_bib(ctx: click.Context, path: str, collection_key: str | None,
               dry_run: bool) -> None:
    """Import a BibTeX (.bib) file into the library.

    Examples:\n
      zotero import bib refs.bib\n
      zotero import bib refs.bib -c ABCD1234\n
      zotero import bib refs.bib --dry-run
    """
    from zotero.core.import_bib import import_bib as _import_bib

    if not dry_run:
        cfg = _cfg(ctx)
    else:
        cfg = {}

    try:
        result = _import_bib(cfg, path, collection_key=collection_key, dry_run=dry_run)
    except Exception as e:
        if ctx.obj.get("as_json"):
            click.echo(json.dumps({"error": str(e)}))
        else:
            skin.error(str(e))
        import sys; sys.exit(1)

    if ctx.obj.get("as_json"):
        click.echo(json.dumps(result, indent=2, default=str))
        return

    if dry_run:
        skin.info(f"Dry run — parsed {result['parsed']} entries from {path}")
        headers = ["#", "type", "title", "creators"]
        rows = []
        for i, item in enumerate(result["items"], 1):
            creators = item.get("creators", [])
            author_str = ", ".join(
                c.get("lastName", "") for c in creators if c.get("creatorType") == "author"
            )[:40]
            rows.append([
                str(i),
                item.get("itemType", ""),
                (item.get("title", "") or "")[:50],
                author_str,
            ])
        skin.table(headers, rows)
    else:
        skin.success(
            f"Imported {result['imported']} / {result['parsed']} items"
            + (f" into collection {collection_key}" if collection_key else "")
        )
        if result["failed"]:
            skin.warning(f"{result['failed']} item(s) failed — see --json for details")


# ── Backup ────────────────────────────────────────────────────────────


@main.group()
def backup() -> None:
    """Backup collections to local files."""


@backup.command("collection")
@click.argument("collection_key")
@click.option("-o", "--output", "output_dir", default=None,
              help="Output directory (default: ~/zotero-backups/<name>_<timestamp>)")
@click.option("-f", "--format", "formats", multiple=True,
              type=click.Choice(["bibtex", "ris", "csljson", "csv"]),
              default=("bibtex", "csljson"), show_default=True,
              help="Export format(s) — can be specified multiple times")
@click.option("-r", "--recursive", is_flag=True,
              help="Also back up all sub-collections into subdirectories")
@click.pass_context
def backup_collection(ctx: click.Context, collection_key: str, output_dir: str | None,
                      formats: tuple[str, ...], recursive: bool) -> None:
    """Back up a collection (and optionally sub-collections) to local files.

    Examples:\n
      zotero backup collection ABCD1234\n
      zotero backup collection ABCD1234 -r\n
      zotero backup collection ABCD1234 -f bibtex -f ris -o ~/my-backup
    """
    from zotero.core.backup import backup_collection as _backup

    cfg = _cfg(ctx)
    try:
        result = _backup(
            cfg,
            collection_key,
            output_dir=output_dir,
            formats=list(formats),
            recursive=recursive,
        )
    except Exception as e:
        if ctx.obj.get("as_json"):
            click.echo(json.dumps({"error": str(e)}))
        else:
            skin.error(str(e))
        import sys; sys.exit(1)

    if ctx.obj.get("as_json"):
        click.echo(json.dumps(result, indent=2))
        return

    skin.success(f"Backup complete: {result['path']}")
    skin.status_block({
        "Collection": result["collection"],
        "Formats": ", ".join(result["formats"]),
        "Recursive": str(result["recursive"]),
        "Collections backed up": str(result["collections_backed_up"]),
        "Files written": str(result["files_written"]),
    }, title="Backup Summary")


def main_entry() -> None:
    """Entry point for console_scripts."""
    main()
