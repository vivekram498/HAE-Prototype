# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Simulated source-system editing for authors (the systems of record are ServiceNow, SharePoint and Confluence).

The Answer Engine never writes back to the sources. In the prototype, an author applying a correction ticket edits the
local Data Sources copy of the record exactly as they would in ServiceNow or Confluence; the next pipeline run picks the
change up. SharePoint files (Word/PDF/Excel) are binary and must be edited in SharePoint, so they are not editable here.
Every edit keeps a backup in UI/workspace/source_backups/, and originals.json there remembers each file's pre-edit copy so
`python3 run_prototype.py --reset-sources` (restore_all) can put the shared Data Sources back exactly as they were shipped.
"""
import glob
import json
import os
import re
import shutil
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "Data Sources")
BACKUPS = os.path.join(HERE, "workspace", "source_backups")
ORIGINALS = os.path.join(BACKUPS, "originals.json")


class SourceError(Exception):
    pass


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def locate(item_key):
    system, _, ident = (item_key or "").partition(":")
    if system == "ServiceNow":
        hits = glob.glob(os.path.join(DATA, "ServiceNow", "*", f"{ident}.json"))
        if hits:
            return system, hits[0], hits[0]
    elif system == "Confluence":
        page_id = ident.split("/")[-1]
        for meta in glob.glob(os.path.join(DATA, "Confluence", "*", "*.json")):
            with open(meta, encoding="utf-8") as f:
                p = json.load(f)
            if p.get("id") == page_id:
                return system, meta, os.path.join(os.path.dirname(meta), p["body"]["storage"]["file"])
    elif system == "SharePoint":
        raise SourceError("SharePoint documents are Word, PDF or Excel files: edit them in SharePoint (not editable in this prototype)")
    raise SourceError(f"source item not found: {item_key}")


def get(item_key):
    system, meta, body = locate(item_key)
    if system == "ServiceNow":
        with open(meta, encoding="utf-8") as f:
            rec = json.load(f)["result"]
        return {"system": system, "item_key": item_key, "title": rec["short_description"], "format": "html", "text": rec["text"],
                "version": rec.get("version"), "updated": rec.get("sys_updated_on")}
    with open(meta, encoding="utf-8") as f:
        p = json.load(f)
    with open(body, encoding="utf-8") as f:
        return {"system": system, "item_key": item_key, "title": p["title"], "format": "confluence storage XHTML", "text": f.read(),
                "version": p["version"]["number"], "updated": p["version"]["when"]}


def apply(item_key, new_text, editor, guard):
    """Write the author's edit into the source record (after the input guard), bumping its version. Returns the backup path."""
    if not new_text or len(new_text) > 200_000:
        raise SourceError("empty or too large")
    if any(p.search(re.sub(r"<[^>]+>", " ", new_text)) for p in guard):
        raise SourceError("input guard: the text looks like it contains PHI or personal information")
    system, meta, body = locate(item_key)
    os.makedirs(BACKUPS, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    originals = _originals()
    for path in {meta, body}:
        name = f"{stamp}__{os.path.basename(path)}"
        shutil.copy(path, os.path.join(BACKUPS, name))
        originals.setdefault(os.path.relpath(path, DATA).replace(os.sep, "/"), name)      # first backup of a file = the shipped original
    with open(ORIGINALS, "w", encoding="utf-8") as f:
        json.dump(originals, f, indent=1)
    if system == "ServiceNow":
        with open(meta, encoding="utf-8") as f:
            doc = json.load(f)
        rec = doc["result"]
        rec["text"] = new_text
        rec["sys_updated_on"] = _now()
        rec["sys_updated_by"] = editor
        try:
            rec["version"] = f"{float(rec.get('version') or 1) + 0.1:.1f}"
        except ValueError:
            rec["version"] = "2.0"
        if rec.get("workflow_state") == "draft":
            rec["workflow_state"] = "published"
        with open(meta, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2, ensure_ascii=False)
    else:
        with open(body, "w", encoding="utf-8") as f:
            f.write(new_text)
        with open(meta, encoding="utf-8") as f:
            p = json.load(f)
        p["version"]["number"] = int(p["version"]["number"]) + 1
        p["version"]["when"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        p["version"]["by"] = {"displayName": editor}
        with open(meta, "w", encoding="utf-8") as f:
            json.dump(p, f, indent=2, ensure_ascii=False)
    return stamp


def _originals():
    if os.path.isfile(ORIGINALS):
        with open(ORIGINALS, encoding="utf-8") as f:
            return json.load(f)
    return {}


def restore_all():
    """Put every edited Data Sources file back to its original and remove the backups. Returns the restored paths."""
    originals = _originals()
    # backups made before originals.json existed: map them back by file name, earliest backup wins
    for name in sorted(os.listdir(BACKUPS)) if os.path.isdir(BACKUPS) else []:
        if "__" not in name or name in originals.values():
            continue
        base = name.split("__", 1)[1]
        hits = [h for h in glob.glob(os.path.join(DATA, "**", base), recursive=True)]
        if len(hits) == 1:
            originals.setdefault(os.path.relpath(hits[0], DATA).replace(os.sep, "/"), name)
    restored = []
    for rel, name in sorted(originals.items()):
        src, dst = os.path.join(BACKUPS, name), os.path.join(DATA, *rel.split("/"))
        if os.path.isfile(src):
            shutil.copy(src, dst)
            restored.append(rel)
    shutil.rmtree(BACKUPS, ignore_errors=True)
    return restored


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--restore-all"]:
        done = restore_all()
        print(f"restored {len(done)} source file(s) to their original version" + "".join(f"\n  {r}" for r in done))
    else:
        print("usage: python3 sources.py --restore-all")
