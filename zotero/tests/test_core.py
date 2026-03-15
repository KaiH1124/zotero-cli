"""Unit tests for cli-anything-pyzotero core modules.

All tests use synthetic data and mock pyzotero calls — no network required.
Patches target the import site (where the name is used), not the definition.
"""

import json
import os
from unittest.mock import MagicMock, patch

import pytest

# Pre-import all modules so mock.patch can resolve dotted paths
import zotero.core.config
import zotero.core.collections
import zotero.core.export
import zotero.core.items
import zotero.core.search
import zotero.core.session
import zotero.core.tags
import zotero.utils.zotero_backend

# ── Session ───────────────────────────────────────────────────────────


class TestSession:
    def test_session_record_single(self, tmp_path):
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            s = Session()
            s.record({"type": "create_item", "key": "ABC"})
            assert len(s.undo_stack) == 1
            assert s.undo_stack[0]["key"] == "ABC"
        finally:
            session_mod.SESSION_FILE = orig

    def test_session_record_clears_redo(self, tmp_path):
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            s = Session()
            s.record({"type": "op1"})
            s.pop_undo()
            assert s.can_redo
            s.record({"type": "op2"})
            assert not s.can_redo
        finally:
            session_mod.SESSION_FILE = orig

    def test_session_pop_undo_empty(self, tmp_path):
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            assert Session().pop_undo() is None
        finally:
            session_mod.SESSION_FILE = orig

    def test_session_pop_redo_empty(self, tmp_path):
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            assert Session().pop_redo() is None
        finally:
            session_mod.SESSION_FILE = orig

    def test_session_undo_redo_roundtrip(self, tmp_path):
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            s = Session()
            op = {"type": "create_item", "key": "X1"}
            s.record(op)
            assert s.pop_undo() == op
            assert s.can_redo
            assert s.pop_redo() == op
            assert s.can_undo
        finally:
            session_mod.SESSION_FILE = orig

    def test_session_max_size(self, tmp_path):
        from zotero.core import session as session_mod
        orig_file = session_mod.SESSION_FILE
        orig_max = session_mod.MAX_UNDO
        session_mod.SESSION_FILE = tmp_path / "s.json"
        session_mod.MAX_UNDO = 5
        try:
            from zotero.core.session import Session
            s = Session()
            for i in range(10):
                s.record({"type": "op", "i": i})
            assert len(s.undo_stack) <= 5
        finally:
            session_mod.SESSION_FILE = orig_file
            session_mod.MAX_UNDO = orig_max

    def test_session_clear(self, tmp_path):
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            s = Session()
            s.record({"type": "op"})
            s.pop_undo()
            s.clear()
            assert not s.can_undo
            assert not s.can_redo
        finally:
            session_mod.SESSION_FILE = orig

    def test_session_can_undo_redo_properties(self, tmp_path):
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            s = Session()
            assert not s.can_undo
            assert not s.can_redo
            s.record({"type": "op"})
            assert s.can_undo
            assert not s.can_redo
        finally:
            session_mod.SESSION_FILE = orig

    def test_session_persist_and_reload(self, tmp_path):
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            s1 = Session()
            s1.record({"type": "create_item", "key": "PERSIST"})
            s2 = Session()
            assert s2.can_undo
            assert s2.undo_stack[-1]["key"] == "PERSIST"
        finally:
            session_mod.SESSION_FILE = orig

    def test_session_history_order(self, tmp_path):
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            s = Session()
            for i in range(3):
                s.record({"type": "op", "i": i})
            assert [h["i"] for h in s.history()] == [0, 1, 2]
        finally:
            session_mod.SESSION_FILE = orig


# ── Config ────────────────────────────────────────────────────────────


class TestConfig:
    def test_show_config_masks_key_long(self, tmp_path):
        import zotero.utils.zotero_backend as backend
        orig = backend.CONFIG_PATH
        cfg_path = tmp_path / "config.json"
        backend.CONFIG_PATH = cfg_path
        cfg_path.write_text(json.dumps({
            "api_key": "abcd1234efgh5678",
            "user_id": "99999",
            "library_type": "user",
            "use_local": False,
        }))
        try:
            import importlib
            import zotero.core.config as cfg_mod
            importlib.reload(cfg_mod)
            result = cfg_mod.show_config()
            assert result["api_key"] == "abcd****5678"
        finally:
            backend.CONFIG_PATH = orig

    def test_show_config_masks_key_short(self, tmp_path):
        import zotero.utils.zotero_backend as backend
        orig = backend.CONFIG_PATH
        cfg_path = tmp_path / "config.json"
        backend.CONFIG_PATH = cfg_path
        cfg_path.write_text(json.dumps({
            "api_key": "abc",
            "user_id": "99999",
            "library_type": "user",
            "use_local": False,
        }))
        try:
            import importlib
            import zotero.core.config as cfg_mod
            importlib.reload(cfg_mod)
            result = cfg_mod.show_config()
            assert result["api_key"] == "****"
        finally:
            backend.CONFIG_PATH = orig

    def test_setup_config_returns_dict(self, tmp_path):
        import zotero.utils.zotero_backend as backend
        orig = backend.CONFIG_PATH
        backend.CONFIG_PATH = tmp_path / "config.json"
        try:
            import importlib
            import zotero.core.config as cfg_mod
            importlib.reload(cfg_mod)
            result = cfg_mod.setup_config("mykey", "12345", "user", False)
            assert result["api_key"] == "mykey"
            assert result["user_id"] == "12345"
            assert result["library_type"] == "user"
        finally:
            backend.CONFIG_PATH = orig

    def test_setup_config_str_user_id(self, tmp_path):
        import zotero.utils.zotero_backend as backend
        orig = backend.CONFIG_PATH
        backend.CONFIG_PATH = tmp_path / "config.json"
        try:
            import importlib
            import zotero.core.config as cfg_mod
            importlib.reload(cfg_mod)
            result = cfg_mod.setup_config("key", 12345, "user", False)
            assert isinstance(result["user_id"], str)
        finally:
            backend.CONFIG_PATH = orig


# ── Items (mocked) ────────────────────────────────────────────────────

FAKE_CONFIG = {"api_key": "test", "user_id": "1", "library_type": "user", "use_local": False}

FAKE_ITEM = {
    "key": "ITEM0001",
    "version": 1,
    "data": {
        "key": "ITEM0001",
        "version": 1,
        "itemType": "journalArticle",
        "title": "Test Paper",
        "creators": [],
        "tags": [],
        "collections": [],
        "deleted": 0,
    },
}


def _make_zot_mock():
    zot = MagicMock()
    zot.items.return_value = [FAKE_ITEM]
    zot.item.return_value = {
        "key": "ITEM0001", "version": 1,
        "data": dict(FAKE_ITEM["data"]),
    }
    zot.item_template.return_value = {
        "itemType": "journalArticle",
        "title": "",
        "creators": [],
        "tags": [],
        "collections": [],
    }
    zot.create_items.return_value = {
        "successful": {"0": {"key": "NEW001", "version": 2, "data": {"key": "NEW001"}}},
        "unchanged": {},
        "failed": {},
    }
    zot.update_item.return_value = True
    zot.delete_item.return_value = True
    zot.item_types.return_value = [{"itemType": "journalArticle", "localized": "Journal Article"}]
    zot.item_type_fields.return_value = [{"field": "title"}, {"field": "date"}]
    zot.count_items.return_value = 42
    zot.children.return_value = []
    zot.trash.return_value = []
    return zot


class TestItems:
    # Patch where get_client is USED (items module's local name)
    @patch("zotero.core.items.get_client")
    def test_list_items_no_filter(self, mock_get):
        mock_get.return_value = _make_zot_mock()
        from zotero.core.items import list_items
        list_items(FAKE_CONFIG)
        mock_get.return_value.items.assert_called_once()

    @patch("zotero.core.items.get_client")
    def test_list_items_with_collection(self, mock_get):
        mock_get.return_value = _make_zot_mock()
        from zotero.core.items import list_items
        list_items(FAKE_CONFIG, collection_key="COLL1")
        mock_get.return_value.collection_items.assert_called_once_with("COLL1", limit=25)

    @patch("zotero.core.items.get_client")
    def test_list_items_with_type_tag(self, mock_get):
        zot = _make_zot_mock()
        mock_get.return_value = zot
        from zotero.core.items import list_items
        list_items(FAKE_CONFIG, item_type="journalArticle", tag="read")
        zot.add_parameters.assert_called()

    @patch("zotero.core.items.get_client")
    def test_create_item_merges_template(self, mock_get):
        zot = _make_zot_mock()
        mock_get.return_value = zot
        from zotero.core.items import create_item
        create_item(FAKE_CONFIG, "journalArticle", {"title": "My Paper"})
        call_args = zot.create_items.call_args[0][0]
        assert call_args[0]["title"] == "My Paper"
        assert call_args[0]["itemType"] == "journalArticle"

    @patch("zotero.core.items.get_client")
    def test_create_item_records_session(self, mock_get, tmp_path):
        mock_get.return_value = _make_zot_mock()
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.items import create_item
            from zotero.core.session import Session
            s = Session()
            create_item(FAKE_CONFIG, "journalArticle", {"title": "X"}, session=s)
            assert s.can_undo
        finally:
            session_mod.SESSION_FILE = orig

    @patch("zotero.core.items.get_client")
    def test_update_item_records_before_state(self, mock_get, tmp_path):
        mock_get.return_value = _make_zot_mock()
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.items import update_item
            from zotero.core.session import Session
            s = Session()
            update_item(FAKE_CONFIG, "ITEM0001", {"title": "New"}, session=s)
            assert s.can_undo
            op = s.undo_stack[-1]
            assert op["type"] == "update_item"
            assert "before" in op
            assert op["before"]["title"] == "Test Paper"
        finally:
            session_mod.SESSION_FILE = orig

    @patch("zotero.core.items.httpx.patch")
    @patch("zotero.core.items.get_client")
    def test_trash_item_sets_deleted_flag(self, mock_get, mock_patch):
        zot = _make_zot_mock()
        item = {"key": "X", "version": 1, "data": {"key": "X", "title": "T", "deleted": 0}}
        zot.item.return_value = item
        mock_get.return_value = zot
        mock_patch.return_value.raise_for_status = lambda: None
        from zotero.core.items import trash_item
        trash_item(FAKE_CONFIG, "X")
        _, kwargs = mock_patch.call_args
        assert kwargs["json"]["deleted"] == 1

    @patch("zotero.core.items.httpx.patch")
    @patch("zotero.core.items.get_client")
    def test_restore_item_clears_deleted_flag(self, mock_get, mock_patch):
        zot = _make_zot_mock()
        item = {"key": "X", "version": 1, "data": {"key": "X", "title": "T", "deleted": 1}}
        zot.item.return_value = item
        mock_get.return_value = zot
        mock_patch.return_value.raise_for_status = lambda: None
        from zotero.core.items import restore_item
        restore_item(FAKE_CONFIG, "X")
        _, kwargs = mock_patch.call_args
        assert kwargs["json"]["deleted"] == 0

    @patch("zotero.core.items.get_client")
    def test_delete_item_records_irreversible(self, mock_get, tmp_path):
        mock_get.return_value = _make_zot_mock()
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.items import delete_item
            from zotero.core.session import Session
            s = Session()
            delete_item(FAKE_CONFIG, "ITEM0001", session=s)
            assert s.undo_stack[-1].get("irreversible") is True
        finally:
            session_mod.SESSION_FILE = orig

    @patch("zotero.core.items.get_client")
    def test_get_template_delegates(self, mock_get):
        zot = _make_zot_mock()
        mock_get.return_value = zot
        from zotero.core.items import get_template
        get_template(FAKE_CONFIG, "journalArticle")
        zot.item_template.assert_called_once_with("journalArticle")

    @patch("zotero.core.items.get_client")
    def test_count_items_returns_int(self, mock_get):
        mock_get.return_value = _make_zot_mock()
        from zotero.core.items import count_items
        assert count_items(FAKE_CONFIG) == 42


# ── Collections (mocked) ──────────────────────────────────────────────

FAKE_COLL = {
    "key": "COLL0001",
    "version": 1,
    "data": {"key": "COLL0001", "name": "My Collection", "parentCollection": False},
}


def _make_coll_mock():
    zot = MagicMock()
    zot.collections.return_value = [FAKE_COLL]
    zot.collections_sub.return_value = []
    zot.all_collections.return_value = [FAKE_COLL]
    zot.collection.return_value = {"key": "COLL0001", "version": 1, "data": dict(FAKE_COLL["data"])}
    zot.create_collections.return_value = {
        "successful": {"0": {"key": "NEW_COLL", "version": 1, "data": {"key": "NEW_COLL"}}},
        "unchanged": {},
        "failed": {},
    }
    zot.update_collection.return_value = True
    zot.delete_collection.return_value = True
    zot.addto_collection.return_value = True
    zot.deletefrom_collection.return_value = True
    zot.num_collectionitems.return_value = 5
    zot.item.return_value = {"key": "ITEM1", "version": 1, "data": {"key": "ITEM1"}}
    return zot


class TestCollections:
    @patch("zotero.core.collections.get_client")
    def test_list_collections_top_level(self, mock_get):
        mock_get.return_value = _make_coll_mock()
        from zotero.core.collections import list_collections
        list_collections(FAKE_CONFIG)
        mock_get.return_value.collections.assert_called_once()

    @patch("zotero.core.collections.get_client")
    def test_list_collections_with_parent(self, mock_get):
        mock_get.return_value = _make_coll_mock()
        from zotero.core.collections import list_collections
        list_collections(FAKE_CONFIG, parent_key="PARENT1")
        mock_get.return_value.collections_sub.assert_called_once_with("PARENT1")

    @patch("zotero.core.collections.get_client")
    def test_all_collections(self, mock_get):
        mock_get.return_value = _make_coll_mock()
        from zotero.core.collections import all_collections
        all_collections(FAKE_CONFIG)
        mock_get.return_value.all_collections.assert_called_once()

    @patch("zotero.core.collections.get_client")
    def test_create_collection_no_parent(self, mock_get):
        zot = _make_coll_mock()
        mock_get.return_value = zot
        from zotero.core.collections import create_collection
        create_collection(FAKE_CONFIG, "New Coll")
        payload = zot.create_collections.call_args[0][0][0]
        assert payload["name"] == "New Coll"
        assert "parentCollection" not in payload

    @patch("zotero.core.collections.get_client")
    def test_create_collection_with_parent(self, mock_get):
        zot = _make_coll_mock()
        mock_get.return_value = zot
        from zotero.core.collections import create_collection
        create_collection(FAKE_CONFIG, "Sub Coll", parent_key="PARENT1")
        payload = zot.create_collections.call_args[0][0][0]
        assert payload["parentCollection"] == "PARENT1"

    @patch("zotero.core.collections.get_client")
    def test_create_collection_records_session(self, mock_get, tmp_path):
        mock_get.return_value = _make_coll_mock()
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.collections import create_collection
            from zotero.core.session import Session
            s = Session()
            create_collection(FAKE_CONFIG, "Test", session=s)
            assert s.can_undo
        finally:
            session_mod.SESSION_FILE = orig

    @patch("zotero.core.collections.get_client")
    def test_update_collection_records_before_name(self, mock_get, tmp_path):
        mock_get.return_value = _make_coll_mock()
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.collections import update_collection
            from zotero.core.session import Session
            s = Session()
            update_collection(FAKE_CONFIG, "COLL0001", "New Name", session=s)
            op = s.undo_stack[-1]
            assert op["before_name"] == "My Collection"
        finally:
            session_mod.SESSION_FILE = orig

    @patch("zotero.core.collections.get_client")
    def test_delete_collection_marks_irreversible(self, mock_get, tmp_path):
        mock_get.return_value = _make_coll_mock()
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.collections import delete_collection
            from zotero.core.session import Session
            s = Session()
            delete_collection(FAKE_CONFIG, "COLL0001", session=s)
            assert s.undo_stack[-1].get("irreversible") is True
        finally:
            session_mod.SESSION_FILE = orig

    @patch("zotero.core.collections.get_client")
    def test_add_item_records_session(self, mock_get, tmp_path):
        mock_get.return_value = _make_coll_mock()
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.collections import add_item_to_collection
            from zotero.core.session import Session
            s = Session()
            add_item_to_collection(FAKE_CONFIG, "COLL1", "ITEM1", session=s)
            assert s.undo_stack[-1]["type"] == "add_to_collection"
        finally:
            session_mod.SESSION_FILE = orig

    @patch("zotero.core.collections.get_client")
    def test_remove_item_records_session(self, mock_get, tmp_path):
        mock_get.return_value = _make_coll_mock()
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.collections import remove_item_from_collection
            from zotero.core.session import Session
            s = Session()
            remove_item_from_collection(FAKE_CONFIG, "COLL1", "ITEM1", session=s)
            assert s.undo_stack[-1]["type"] == "remove_from_collection"
        finally:
            session_mod.SESSION_FILE = orig


# ── Tags (mocked) ─────────────────────────────────────────────────────

FAKE_TAGS = [{"tag": "read", "type": 0}, {"tag": "important", "type": 0}]


def _make_tags_mock():
    zot = MagicMock()
    zot.tags.return_value = FAKE_TAGS
    zot.item_tags.return_value = FAKE_TAGS
    zot.collection_tags.return_value = FAKE_TAGS
    zot.add_tags.return_value = True
    zot.delete_tags.return_value = True
    zot.item.return_value = {
        "key": "ITEM1", "version": 1,
        "data": {"key": "ITEM1", "title": "T", "tags": [{"tag": "read"}, {"tag": "important"}]},
    }
    zot.update_item.return_value = True
    return zot


class TestTags:
    @patch("zotero.core.tags.get_client")
    def test_list_tags_library_wide(self, mock_get):
        mock_get.return_value = _make_tags_mock()
        from zotero.core.tags import list_tags
        list_tags(FAKE_CONFIG)
        mock_get.return_value.tags.assert_called_once()

    @patch("zotero.core.tags.get_client")
    def test_list_tags_for_item(self, mock_get):
        mock_get.return_value = _make_tags_mock()
        from zotero.core.tags import list_tags
        list_tags(FAKE_CONFIG, item_key="ITEM1")
        mock_get.return_value.item_tags.assert_called_once_with("ITEM1")

    @patch("zotero.core.tags.get_client")
    def test_list_tags_for_collection(self, mock_get):
        mock_get.return_value = _make_tags_mock()
        from zotero.core.tags import list_tags
        list_tags(FAKE_CONFIG, collection_key="COLL1")
        mock_get.return_value.collection_tags.assert_called_once_with("COLL1")

    @patch("zotero.core.tags.get_client")
    def test_add_tags_records_session(self, mock_get, tmp_path):
        mock_get.return_value = _make_tags_mock()
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            from zotero.core.tags import add_tags
            s = Session()
            add_tags(FAKE_CONFIG, "ITEM1", ["new-tag"], session=s)
            assert s.undo_stack[-1]["type"] == "add_tags"
            assert "new-tag" in s.undo_stack[-1]["tags"]
        finally:
            session_mod.SESSION_FILE = orig

    @patch("zotero.core.tags.get_client")
    def test_remove_tags_from_item_keeps_others(self, mock_get):
        zot = _make_tags_mock()
        mock_get.return_value = zot
        from zotero.core.tags import remove_tags_from_item
        remove_tags_from_item(FAKE_CONFIG, "ITEM1", ["read"])
        updated = zot.update_item.call_args[0][0]
        remaining = [t["tag"] for t in updated["data"]["tags"]]
        assert "read" not in remaining
        assert "important" in remaining

    @patch("zotero.core.tags.get_client")
    def test_delete_tags_records_irreversible(self, mock_get, tmp_path):
        mock_get.return_value = _make_tags_mock()
        from zotero.core import session as session_mod
        orig = session_mod.SESSION_FILE
        session_mod.SESSION_FILE = tmp_path / "s.json"
        try:
            from zotero.core.session import Session
            from zotero.core.tags import delete_tags
            s = Session()
            delete_tags(FAKE_CONFIG, ["old-tag"], session=s)
            assert s.undo_stack[-1].get("irreversible") is True
        finally:
            session_mod.SESSION_FILE = orig


# ── Search (mocked) ───────────────────────────────────────────────────


class TestSearch:
    @patch("zotero.core.search.get_client")
    def test_search_items_sets_params(self, mock_get):
        zot = _make_zot_mock()
        mock_get.return_value = zot
        from zotero.core.search import search_items
        search_items(FAKE_CONFIG, "neural networks")
        zot.add_parameters.assert_called()
        call_kwargs = zot.add_parameters.call_args[1]
        assert call_kwargs.get("q") == "neural networks"

    @patch("zotero.core.search.get_client")
    def test_search_by_tag_sets_tag_param(self, mock_get):
        zot = _make_zot_mock()
        mock_get.return_value = zot
        from zotero.core.search import search_by_tag
        search_by_tag(FAKE_CONFIG, "read")
        call_kwargs = zot.add_parameters.call_args[1]
        assert call_kwargs.get("tag") == "read"

    @patch("zotero.core.search.get_client")
    def test_search_everything_truncates(self, mock_get):
        zot = _make_zot_mock()
        zot.everything.return_value = [FAKE_ITEM] * 200
        mock_get.return_value = zot
        from zotero.core.search import search_everything
        result = search_everything(FAKE_CONFIG, "test", limit=50)
        assert len(result) <= 50


# ── Export ────────────────────────────────────────────────────────────


class TestExport:
    def test_list_formats_returns_dict(self):
        from zotero.core.export import list_formats
        fmts = list_formats()
        assert isinstance(fmts, dict)
        assert len(fmts) > 0

    def test_export_formats_contains_bibtex(self):
        from zotero.core.export import EXPORT_FORMATS
        assert "bibtex" in EXPORT_FORMATS
        assert EXPORT_FORMATS["bibtex"] == "bibtex"

    def test_export_formats_contains_ris(self):
        from zotero.core.export import EXPORT_FORMATS
        assert "ris" in EXPORT_FORMATS

    @patch("zotero.core.export.httpx.get")
    @patch("zotero.core.export.get_client")
    def test_export_to_file_writes_content(self, mock_get, mock_http, tmp_path):
        zot = MagicMock()
        zot.endpoint = "https://api.zotero.org"
        zot.library_type = "users"
        zot.library_id = "123"
        zot.api_key = "testkey"
        mock_get.return_value = zot
        mock_http.return_value.raise_for_status = lambda: None
        mock_http.return_value.text = "@article{test, title={Test}}"
        from zotero.core.export import export_items
        out = str(tmp_path / "out.bib")
        export_items(FAKE_CONFIG, keys=["ITEM1"], format="bibtex", output_path=out)
        assert os.path.exists(out)
        assert os.path.getsize(out) > 0
