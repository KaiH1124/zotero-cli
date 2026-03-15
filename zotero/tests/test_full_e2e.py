"""E2E and CLI subprocess tests for cli-anything-zotero.

E2E tests that call the real Zotero API require credentials at
~/.cli-anything-pyzotero/config.json and are skipped if absent.

CLI subprocess tests use _resolve_cli() to run the installed command.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

import pytest

# ── Helpers ───────────────────────────────────────────────────────────

CONFIG_PATH = os.path.expanduser("~/.cli-anything-pyzotero/config.json")
REQUIRES_API = pytest.mark.skipif(
    not os.path.exists(CONFIG_PATH),
    reason="Zotero API credentials not configured at ~/.cli-anything-pyzotero/config.json",
)


def _resolve_cli(name: str) -> list[str]:
    """Resolve installed CLI command; falls back to python -m for dev.

    Set env CLI_ANYTHING_FORCE_INSTALLED=1 to require the installed command.
    """
    force = os.environ.get("CLI_ANYTHING_FORCE_INSTALLED", "").strip() == "1"
    path = shutil.which(name)
    if path:
        print(f"[_resolve_cli] Using installed command: {path}")
        return [path]
    if force:
        raise RuntimeError(f"{name} not found in PATH. Install with: pip install -e .")
    module = "zotero.cli"
    print(f"[_resolve_cli] Falling back to: {sys.executable} -m {module}")
    return [sys.executable, "-m", module]


@pytest.fixture(scope="session")
def loaded_config():
    """Load credentials once per session (skips if not configured)."""
    if not os.path.exists(CONFIG_PATH):
        pytest.skip("No Zotero credentials configured")
    with open(CONFIG_PATH) as f:
        return json.load(f)


@pytest.fixture(scope="session")
def zot_client(loaded_config):
    """Return a live pyzotero client."""
    from pyzotero import zotero
    return zotero.Zotero(
        library_id=loaded_config["user_id"],
        library_type=loaded_config.get("library_type", "user"),
        api_key=loaded_config.get("api_key"),
        local=loaded_config.get("use_local", False),
    )


# ── E2E: Item CRUD lifecycle ──────────────────────────────────────────


class TestItemLifecycle:
    TEST_TITLE = "cli-anything-zotero E2E Test Item"
    created_key = None

    @REQUIRES_API
    def test_01_create_item(self, zot_client):
        template = zot_client.item_template("journalArticle")
        template["title"] = self.TEST_TITLE
        template["date"] = "2024"
        result = zot_client.create_items([template])
        assert result.get("successful"), f"Create failed: {result}"
        key = list(result["successful"].values())[0]["key"]
        TestItemLifecycle.created_key = key
        print(f"\n  Created item key: {key}")
        assert key

    @REQUIRES_API
    def test_02_get_item(self, zot_client):
        key = TestItemLifecycle.created_key
        if not key:
            pytest.skip("No item created in previous test")
        item = zot_client.item(key)
        assert item["data"]["title"] == self.TEST_TITLE
        print(f"  Retrieved item: {item['key']}")

    @REQUIRES_API
    def test_03_update_item(self, zot_client):
        key = TestItemLifecycle.created_key
        if not key:
            pytest.skip("No item created")
        item = zot_client.item(key)
        updated_title = self.TEST_TITLE + " [updated]"
        item["data"]["title"] = updated_title
        zot_client.update_item(item)
        refreshed = zot_client.item(key)
        assert refreshed["data"]["title"] == updated_title
        print(f"  Updated title to: {updated_title}")

    @REQUIRES_API
    def test_04_trash_item(self, loaded_config):
        key = TestItemLifecycle.created_key
        if not key:
            pytest.skip("No item created")
        from zotero.core.items import trash_item
        result = trash_item(loaded_config, key)
        assert result["data"]["deleted"] == 1
        print(f"  Item {key} trashed")

    @REQUIRES_API
    def test_05_restore_item(self, loaded_config):
        key = TestItemLifecycle.created_key
        if not key:
            pytest.skip("No item created")
        from zotero.core.items import restore_item
        result = restore_item(loaded_config, key)
        assert result["data"].get("deleted", 0) == 0
        print(f"  Item {key} restored")

    @REQUIRES_API
    def test_06_delete_item(self, zot_client):
        key = TestItemLifecycle.created_key
        if not key:
            pytest.skip("No item created")
        item = zot_client.item(key)
        zot_client.delete_item(item)
        print(f"  Item {key} permanently deleted")
        TestItemLifecycle.created_key = None


# ── E2E: Collections ──────────────────────────────────────────────────


class TestCollectionLifecycle:
    TEST_NAME = "cli-anything-zotero E2E Test Collection"
    created_key = None

    @REQUIRES_API
    def test_01_create_collection(self, zot_client):
        result = zot_client.create_collections([{"name": self.TEST_NAME}])
        assert result.get("successful")
        key = list(result["successful"].values())[0]["key"]
        TestCollectionLifecycle.created_key = key
        print(f"\n  Created collection key: {key}")

    @REQUIRES_API
    def test_02_get_collection(self, zot_client):
        key = TestCollectionLifecycle.created_key
        if not key:
            pytest.skip("No collection created")
        coll = zot_client.collection(key)
        assert coll["data"]["name"] == self.TEST_NAME

    @REQUIRES_API
    def test_03_rename_collection(self, zot_client):
        key = TestCollectionLifecycle.created_key
        if not key:
            pytest.skip("No collection created")
        coll = zot_client.collection(key)
        coll["data"]["name"] = self.TEST_NAME + " [renamed]"
        zot_client.update_collection(coll)
        refreshed = zot_client.collection(key)
        assert "[renamed]" in refreshed["data"]["name"]
        print(f"  Collection renamed")

    @REQUIRES_API
    def test_04_delete_collection(self, zot_client):
        key = TestCollectionLifecycle.created_key
        if not key:
            pytest.skip("No collection created")
        coll = zot_client.collection(key)
        zot_client.delete_collection(coll)
        print(f"  Collection {key} deleted")
        TestCollectionLifecycle.created_key = None


# ── E2E: Export ───────────────────────────────────────────────────────


class TestExport:
    @REQUIRES_API
    def test_export_bibtex(self, loaded_config, tmp_path):
        from zotero.core.export import export_items
        result_str = export_items(loaded_config, format="bibtex", limit=1)
        print(f"\n  BibTeX output length: {len(result_str)} chars")
        assert "@" in result_str, f"Expected '@' in BibTeX output, got: {result_str[:200]}"

        out = tmp_path / "refs.bib"
        out.write_text(result_str)
        assert out.stat().st_size > 0
        print(f"  BibTeX file: {out} ({out.stat().st_size:,} bytes)")

    @REQUIRES_API
    def test_export_ris(self, loaded_config, tmp_path):
        from zotero.core.export import export_items
        result_str = export_items(loaded_config, format="ris", limit=1)
        print(f"\n  RIS output length: {len(result_str)} chars")
        assert "TY  -" in result_str, f"Expected 'TY  -' in RIS output, got: {result_str[:200]}"

        out = tmp_path / "refs.ris"
        out.write_text(result_str)
        assert out.stat().st_size > 0
        print(f"  RIS file: {out} ({out.stat().st_size:,} bytes)")


# ── E2E: Search ───────────────────────────────────────────────────────


class TestSearch:
    @REQUIRES_API
    def test_search_returns_list(self, zot_client):
        zot_client.add_parameters(q="the", qmode="titleCreatorYear")
        results = zot_client.items(limit=5)
        assert isinstance(results, list)
        print(f"\n  Search returned {len(results)} results")

    @REQUIRES_API
    def test_tags_list(self, zot_client):
        tags = zot_client.tags(limit=10)
        assert isinstance(tags, list)
        print(f"\n  Library has {len(tags)}+ tags")


# ── CLI Subprocess Tests ──────────────────────────────────────────────


CLI_BASE = _resolve_cli("zotero")


class TestCLISubprocess:
    def _run(self, args: list[str], check: bool = True, env: dict | None = None) -> subprocess.CompletedProcess:
        run_env = os.environ.copy()
        if env:
            run_env.update(env)
        return subprocess.run(
            CLI_BASE + args,
            capture_output=True,
            text=True,
            check=check,
            env=run_env,
        )

    def test_help(self):
        result = self._run(["--help"])
        assert result.returncode == 0
        assert "Zotero" in result.stdout or "zotero" in result.stdout.lower()
        print(f"\n  --help output: {len(result.stdout)} chars")

    def test_version(self):
        result = self._run(["--version"])
        assert result.returncode == 0
        assert "1.0.0" in result.stdout

    def test_items_help(self):
        result = self._run(["items", "--help"])
        assert result.returncode == 0
        assert "list" in result.stdout

    def test_collections_help(self):
        result = self._run(["collections", "--help"])
        assert result.returncode == 0

    def test_export_formats_json(self):
        result = self._run(["--json", "export", "formats"])
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert isinstance(data, dict)
        assert "bibtex" in data
        assert "ris" in data
        print(f"\n  Export formats: {list(data.keys())}")

    @REQUIRES_API
    def test_items_count_json(self):
        result = self._run(["--json", "items", "count"])
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert "count" in data
        assert isinstance(data["count"], int)
        print(f"\n  Library item count: {data['count']}")

    @REQUIRES_API
    def test_items_list_json(self):
        result = self._run(["--json", "items", "list", "--limit", "3"])
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert isinstance(data, list)
        assert len(data) <= 3
        print(f"\n  items list returned {len(data)} items")

    @REQUIRES_API
    def test_collections_list_json(self):
        result = self._run(["--json", "collections", "list"])
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert isinstance(data, list)
        print(f"\n  collections list returned {len(data)} collections")

    @REQUIRES_API
    def test_full_item_lifecycle_subprocess(self, tmp_path):
        """Full workflow: create → update → trash via subprocess."""
        # Create
        create_result = self._run([
            "--json", "items", "create",
            "-t", "journalArticle",
            "--title", "CLI E2E Subprocess Test Item",
            "--year", "2024",
        ])
        assert create_result.returncode == 0
        create_data = json.loads(create_result.stdout)
        assert "successful" in create_data, f"Create failed: {create_result.stdout}"
        key = list(create_data["successful"].values())[0]["key"]
        print(f"\n  Created item: {key}")

        try:
            # Update
            update_result = self._run([
                "--json", "items", "update", key,
                "--title", "CLI E2E Subprocess Test Item [updated]",
            ])
            assert update_result.returncode == 0
            update_data = json.loads(update_result.stdout)
            assert update_data["data"]["title"].endswith("[updated]")
            print(f"  Updated item: {key}")

            # Trash
            trash_result = self._run(["--json", "items", "trash", key])
            assert trash_result.returncode == 0
            trash_data = json.loads(trash_result.stdout)
            assert trash_data["data"]["deleted"] == 1
            print(f"  Trashed item: {key}")

        finally:
            # Cleanup: permanent delete
            cleanup = subprocess.run(
                CLI_BASE + ["items", "delete", key, "--force"],
                capture_output=True, text=True,
            )
            print(f"  Cleanup delete exit code: {cleanup.returncode}")

    @REQUIRES_API
    def test_export_bibtex_subprocess(self, tmp_path):
        """Export items to BibTeX via subprocess and verify output."""
        out = str(tmp_path / "refs.bib")
        result = self._run([
            "export", "items",
            "-f", "bibtex",
            "-l", "1",
            "-o", out,
        ])
        assert result.returncode == 0
        assert os.path.exists(out), "BibTeX file was not created"
        size = os.path.getsize(out)
        assert size > 0, "BibTeX file is empty"
        print(f"\n  BibTeX export: {out} ({size:,} bytes)")

    @REQUIRES_API
    def test_search_query_subprocess(self):
        """Search via subprocess returns JSON list."""
        result = self._run(["--json", "search", "query", "the", "--limit", "3"])
        assert result.returncode == 0
        data = json.loads(result.stdout)
        assert isinstance(data, list)
        print(f"\n  Search returned {len(data)} results")
