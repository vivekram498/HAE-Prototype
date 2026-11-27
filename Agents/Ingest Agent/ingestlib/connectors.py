# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Read-only connectors for the three systems of record, working against the local Data Sources export."""
import glob
import json
import os
from dataclasses import dataclass, field


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@dataclass
class Item:
    source: str
    source_item_id: str
    path: str                      # file whose bytes are parsed
    fmt: str                       # html | xhtml | docx | pdf | xlsx | csv
    title: str
    version: str
    modified: str
    owner: str
    state: str                     # published | current | draft | retired | superseded | restricted
    readers: list = field(default_factory=list)
    restricted: bool = False
    meta: dict = field(default_factory=dict)

    @property
    def key(self):
        return f"{self.source}:{self.source_item_id}"


def _servicenow(root, b):
    for path in sorted(glob.glob(os.path.join(root, "ServiceNow", "*", "*.json"))):
        b.read_source(path)  # access check only; content is read again in fetch
        rec = _load(path)["result"]
        lang = rec.get("language", "en")
        yield Item(
            source="ServiceNow", source_item_id=rec["number"] + ("" if lang == "en" else f"_{lang}"), path=path, fmt="html",
            title=rec["short_description"], version=rec.get("version", ""), modified=rec["sys_updated_on"],
            owner=rec["author"]["display_value"], state=rec["workflow_state"], readers=rec.get("can_read_user_criteria", []),
            meta={"knowledge_base": rec["kb_knowledge_base"]["display_value"], "category": rec["kb_category"]["display_value"],
                  "language": lang, "valid_to": rec.get("valid_to", ""), "created": rec["sys_created_on"], "url": rec.get("url", ""),
                  "folder": os.path.basename(os.path.dirname(path))})


def _sharepoint(root, b):
    for lib in sorted(glob.glob(os.path.join(root, "SharePoint", "*"))):
        mpath = os.path.join(lib, "_library_metadata.json")
        meta = {}
        if os.path.isfile(mpath):
            b.read_source(mpath)
            meta = {i["name"]: i for i in _load(mpath)["value"]}
        for path in sorted(glob.glob(os.path.join(lib, "*"))):
            name = os.path.basename(path)
            ext = os.path.splitext(name)[1].lower()
            if name.startswith((".", "_")) or ext not in (".docx", ".pdf", ".xlsx", ".csv"):
                continue
            m = meta.get(name, {})
            f = m.get("listItem", {}).get("fields", {})
            groups = [p["grantedToV2"]["group"]["displayName"] for p in m.get("permissions", [])]
            yield Item(
                source="SharePoint", source_item_id=f"{os.path.basename(lib)}/{name}", path=path, fmt=ext[1:], title=name,
                version=m.get("lastModifiedDateTime", ""), modified=m.get("lastModifiedDateTime", ""), owner=f.get("Owner", ""),
                state=f.get("Status", "Published").lower(), readers=groups,
                meta={"library": os.path.basename(lib), "content_type": m.get("listItem", {}).get("contentType", {}).get("name", ""),
                      "review_date": f.get("ReviewDate", ""), "effective_date": f.get("EffectiveDate", ""), "plan_year": f.get("PlanYear", ""),
                      "plans": f.get("Plans", []), "states": f.get("States", []), "language": f.get("Language", ""),
                      "audience_hint": f.get("Audience", ""), "url": m.get("webUrl", ""), "metadata_found": bool(m)})


def _confluence(root, b):
    for mpath in sorted(glob.glob(os.path.join(root, "Confluence", "*", "*.json"))):
        b.read_source(mpath)
        p = _load(mpath)
        body = os.path.join(os.path.dirname(mpath), p["body"]["storage"]["file"])
        restrictions = p.get("restrictions", {}).get("read", [])
        yield Item(
            source="Confluence", source_item_id=f"{p['space']['key']}/{p['id']}", path=body, fmt="xhtml", title=p["title"],
            version=str(p["version"]["number"]), modified=p["version"]["when"], owner=p["history"]["createdBy"]["displayName"],
            state=p.get("status", "current"), readers=[r.get("group", "") for r in restrictions], restricted=bool(restrictions),
            meta={"space": p["space"]["key"], "labels": [l["name"] for l in p["metadata"]["labels"]["results"]],
                  "folder": os.path.basename(os.path.dirname(mpath)), "url": p["_links"]["base"] + p["_links"]["webui"]})


CONNECTORS = {"ServiceNow": _servicenow, "SharePoint": _sharepoint, "Confluence": _confluence}


def list_items(boundary, sources=None):
    boundary.use("connector.list_items")
    for name, fn in CONNECTORS.items():
        if sources and name not in sources:
            continue
        yield from fn(boundary.data_root, boundary)


def fetch_item(boundary, item):
    boundary.use("connector.fetch_item")
    data = boundary.read_source(item.path)
    if item.fmt == "html":  # ServiceNow: the article body lives inside the JSON record
        return json.loads(data.decode("utf-8"))["result"]["text"].encode("utf-8"), data
    return data, data
