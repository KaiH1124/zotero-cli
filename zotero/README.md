# cli-anything-pyzotero

Zotero CLI — manage your Zotero library from the command line, with full read/write support.

## Prerequisites

- Python 3.10+
- A Zotero account with an API key ([zotero.org/settings/keys](https://www.zotero.org/settings/keys))
- Your numeric Zotero user ID (visible in your profile URL)

## Installation

```bash
cd pyzotero/agent-harness
pip install -e .
```

## Configuration

```bash
cli-anything-pyzotero config setup
# Enter your API key and user ID when prompted
```

Test the connection:

```bash
cli-anything-pyzotero config test
```

## Usage

### Interactive REPL (default)

```bash
cli-anything-pyzotero
```

### One-shot commands

```bash
# List recent items
cli-anything-pyzotero items list --limit 10

# Search
cli-anything-pyzotero search query "machine learning"

# Create a journal article
cli-anything-pyzotero items create -t journalArticle \
  --title "My Paper" --author "Smith, John" --year 2024

# Update an item
cli-anything-pyzotero items update ABCD1234 --title "New Title"

# Trash an item (soft delete, undoable)
cli-anything-pyzotero items trash ABCD1234

# Undo last operation
cli-anything-pyzotero session undo

# Export to BibTeX
cli-anything-pyzotero export items -f bibtex -o refs.bib

# Collections
cli-anything-pyzotero collections list
cli-anything-pyzotero collections create -n "My Collection"
cli-anything-pyzotero collections add-item COLL_KEY ITEM_KEY

# Tags
cli-anything-pyzotero tags list
cli-anything-pyzotero tags add ITEM_KEY "read" "important"
```

### JSON output (machine-readable)

```bash
cli-anything-pyzotero --json items list --limit 5
```

## Running Tests

```bash
cd pyzotero/agent-harness
pytest cli_anything/pyzotero/tests/ -v
```

Note: E2E tests require a valid Zotero API key configured via `config setup`.
