# Test Plan — cli-anything-pyzotero

## Test Inventory Plan

| File | Tests Planned |
|------|--------------|
| test_core.py | ~40 unit tests |
| test_full_e2e.py | ~20 E2E + subprocess tests |

---

## Unit Test Plan (test_core.py)

### core/session.py — Session
- `test_session_record_single` — record one op, undo_stack has 1 entry
- `test_session_record_clears_redo` — recording after undo clears redo stack
- `test_session_pop_undo_empty` — returns None on empty stack
- `test_session_pop_redo_empty` — returns None on empty redo stack
- `test_session_undo_redo_roundtrip` — push → undo → redo restores to stack
- `test_session_max_size` — stack capped at MAX_UNDO (50)
- `test_session_clear` — clear empties both stacks
- `test_session_can_undo_redo_properties` — boolean flags correct
- `test_session_persist_and_reload` — save/load cycle preserves state
- `test_session_history_order` — history returns oldest-first

### core/config.py — Config
- `test_show_config_masks_key_long` — long key shows first4+****+last4
- `test_show_config_masks_key_short` — short key shows ****
- `test_setup_config_returns_dict` — returns dict with all keys
- `test_setup_config_str_user_id` — user_id coerced to string

### core/items.py — Items (mocked)
- `test_list_items_no_filter` — calls zot.items()
- `test_list_items_with_collection` — calls zot.collection_items()
- `test_list_items_with_type_tag` — adds parameters before call
- `test_create_item_merges_template` — template fields updated with provided fields
- `test_create_item_records_session` — session.record called on success
- `test_update_item_records_before_state` — session stores before-state
- `test_trash_item_sets_deleted_flag` — item data["deleted"] = 1
- `test_restore_item_clears_deleted_flag` — item data["deleted"] = 0
- `test_delete_item_records_irreversible` — session op has irreversible=True
- `test_get_template_delegates` — delegates to zot.item_template()
- `test_count_items_returns_int` — returns integer

### core/collections.py — Collections (mocked)
- `test_list_collections_top_level` — calls zot.collections()
- `test_list_collections_with_parent` — calls zot.collections_sub(key)
- `test_all_collections` — calls zot.all_collections()
- `test_create_collection_no_parent` — payload has no parentCollection
- `test_create_collection_with_parent` — payload includes parentCollection
- `test_create_collection_records_session` — session.record called
- `test_update_collection_records_before_name` — stores old name
- `test_delete_collection_marks_irreversible` — session op irreversible=True
- `test_add_item_records_session` — records add_to_collection op
- `test_remove_item_records_session` — records remove_from_collection op

### core/tags.py — Tags (mocked)
- `test_list_tags_library_wide` — calls zot.tags()
- `test_list_tags_for_item` — calls zot.item_tags(key)
- `test_list_tags_for_collection` — calls zot.collection_tags(key)
- `test_add_tags_records_session` — session records add_tags op
- `test_remove_tags_from_item_keeps_others` — only removes specified tags
- `test_delete_tags_records_irreversible` — irreversible=True in session

### core/search.py — Search (mocked)
- `test_search_items_sets_params` — q and qmode parameters set
- `test_search_by_tag_sets_tag_param` — tag parameter set
- `test_search_everything_truncates` — respects limit

### core/export.py — Export
- `test_list_formats_returns_dict` — returns dict with known keys
- `test_export_formats_contains_bibtex` — bibtex key maps to "bibtex"
- `test_export_formats_contains_ris` — ris key present
- `test_export_to_file_writes_content` — output_path creates a file (mocked)

---

## E2E Test Plan (test_full_e2e.py)

These tests require a valid Zotero API key. They are skipped if `~/.cli-anything-pyzotero/config.json` is not present.

### Workflow 1: Item CRUD lifecycle
- Create a test journalArticle item
- Verify it appears in items list
- Update the title
- Verify the update
- Trash the item
- Verify it appears in trash
- Restore the item
- Verify restored
- Delete permanently

### Workflow 2: Collection management
- Create a test collection
- Add the test item to the collection
- Verify item appears in collection
- Remove item from collection
- Delete the collection

### Workflow 3: Tag operations
- Add tags to a test item
- Verify tags in item_tags()
- Remove specific tags from item
- Verify remaining tags

### Workflow 4: Search
- Search for a known term
- Verify results are a list

### Workflow 5: Export
- Export a single item as BibTeX
- Verify output contains "@" (BibTeX marker)
- Export as RIS
- Verify output contains "TY  -" (RIS marker)

### CLI Subprocess Tests
- `test_help` — --help exits 0
- `test_version` — --version prints version
- `test_items_list_json` — --json items list returns valid JSON list
- `test_items_count_json` — --json items count returns {"count": int}
- `test_collections_list_json` — --json collections list returns list
- `test_export_formats_json` — --json export formats returns dict
- `test_full_item_lifecycle_subprocess` — create → update → trash via subprocess

---

## Realistic Workflow Scenarios

### Scenario A: Research paper intake
1. `items create -t journalArticle --title "..." --author "..." --year 2024`
2. `tags add <key> "to-read" "machine-learning"`
3. `collections add-item MYLIB_KEY <key>`
4. `session history` — confirm operation recorded

### Scenario B: Library export for LaTeX
1. `search query "neural networks" --limit 50`
2. `export items -f bibtex -o refs.bib`
3. Verify file size > 0

### Scenario C: Bulk tag cleanup
1. `tags list`
2. `tags delete "old-tag" --force`
3. `session history` — confirm op marked irreversible

---

## Test Results

*(Appended after running pytest)*

## Test Results

### Run: 2026-03-15

```
platform darwin -- Python 3.14.3, pytest-9.0.2
collected 73 items

test_core.py:     48 passed
test_full_e2e.py:  5 passed, 20 skipped (API key not configured)

53 passed, 20 skipped, 0 failed in 0.76s
```

### Summary

| Category | Count |
|---|---|
| Unit tests (no network) | 48 passed |
| CLI subprocess tests | 5 passed |
| E2E tests (require API key) | 20 skipped |
| **Total** | **53 passed, 0 failed** |

### Coverage Notes
- All core modules covered with mock-based unit tests
- Subprocess tests verify --help, --version, export formats without API
- E2E tests activate after `cli-anything-zotero config setup`

### Package Note
Sub-package renamed `pyzotero` -> `zotero` to avoid namespace collision with the pyzotero library.
CLI: `cli-anything-zotero`, package: `cli_anything.zotero`
