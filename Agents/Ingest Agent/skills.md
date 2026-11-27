# Ingest agent · Skills

*The only tools this agent may use. Any tool not listed here is refused at run time and the refusal is audited.*

| Skill | What it does | Side effect |
|---|---|---|
| `connector.list_items` | List items in a source (ServiceNow records, SharePoint library files, Confluence pages) with their metadata | Reads `Data Sources` |
| `connector.fetch_item` | Read one item's bytes, read-only | Reads `Data Sources` |
| `parse_layout` | Turn HTML, Confluence storage XHTML, Word, PDF, Excel or CSV into structured blocks (headings, paragraphs, lists, tables, panels, tasks) | None |
| `split_by_structure` | Split blocks into sections at headings; one section per sheet for spreadsheets | None |
| `detect_signals` | Deterministic checks: hidden text, HTML comments, page footers, editor notes, template placeholders, instruction-like text | None |
| `save_raw` | Store the original bytes and source metadata, versioned by content hash | Writes workspace (raw zone) |
| `save_normalized` | Store the sectioned Markdown and its metadata | Writes workspace (normalised zone) |
| `update_knowledge_store` | Record the item's version, hash and status so the next run can skip unchanged items | Writes workspace |
| `emit_event` | Append an event to the outbox for the next job | Writes workspace |
| `quarantine` | Park an item with a reason; the rest of the run continues | Writes workspace |
| `open_human_task` | Create a task for the role named in `constitution.md` | Writes workspace |
| `write_run_report` | Write counts, IDs and pointers for the run | Writes workspace |
| `storage.publish` | Publish the run into the storage layer: raw and normalised objects, events on the bus, tasks, audit records, run report, and document records in the knowledge store | Writes storage layer (`raw`, `normalized`, `quarantine` zones only) |

## Supported formats

| Source | Item | Parsed as |
|---|---|---|
| ServiceNow | `*.json` record (Table API shape) | Article HTML in `result.text` |
| SharePoint | `.docx`, `.pdf`, `.xlsx`, `.csv` (+ `_library_metadata.json` for metadata) | Word XML, PDF text operators, Excel sheets, CSV rows |
| Confluence | `*.json` page metadata + `*.xhtml` storage-format body | Storage XHTML including `ac:` macros |

## Machine-readable policy

```json
{
  "agent": "ingest",
  "skills": {
    "connector.list_items": {"side_effect": "read_source"},
    "connector.fetch_item": {"side_effect": "read_source"},
    "parse_layout": {"side_effect": "none"},
    "split_by_structure": {"side_effect": "none"},
    "detect_signals": {"side_effect": "none"},
    "save_raw": {"side_effect": "write_workspace"},
    "save_normalized": {"side_effect": "write_workspace"},
    "update_knowledge_store": {"side_effect": "write_workspace"},
    "emit_event": {"side_effect": "write_workspace"},
    "quarantine": {"side_effect": "write_workspace"},
    "open_human_task": {"side_effect": "write_workspace"},
    "write_run_report": {"side_effect": "write_workspace"},
    "storage.publish": {"side_effect": "write_workspace"}
  },
  "formats": {
    "ServiceNow": [".json"],
    "SharePoint": [".docx", ".pdf", ".xlsx", ".csv"],
    "Confluence": [".xhtml", ".json"]
  }
}
```
