# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Storage layer for the prototype: every store from page 2 of the design, built on SQLite + local files (standard library only).

    from storagekit import Storage
    s = Storage("<data dir>", principal="phi")      # every call is checked against storage_policy.md for this principal
    s.bus.read()  ·  s.objects.get(key)  ·  s.objects.put(key, bytes)  ·  s.bus.publish(event)  ·  s.knowledge.upsert_unit(...)

Stores (and the production equivalent in the design):
  objects   raw / normalised / scrubbed / ... zones        (S3 / Azure Blob, versioned, encrypted)
  knowledge documents, units, central human task queue     (PostgreSQL knowledge store)
  graph     facts, must-read links, merges, conflicts      (Neo4j / Neptune)
  vectors   staging + serving vectors with metadata         (pgvector / OpenSearch / Azure AI Search)
  keyword   BM25 keyword index (SQLite FTS5, Python fallback)
  cache     answer cache keyed by unit + version
  bus       event bus with consumer offsets + dead-letter   (Kafka / SQS / Service Bus)
  memory    workflow state + agent memory
  audit     append-only, hash-chained, signed (WORM)        (S3 Object Lock / immutable blob)
  logs      operational logs, metrics, answer log           (OpenTelemetry + metrics warehouse)
  registry  model / prompt / policy registry + golden sets  (Git + model registry)
  secrets   local signing key, never exported               (Vault / Key Vault)
"""
import array
import hashlib
import hmac
import json
import math
import os
import re
import sqlite3
import stat
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_POLICY = os.path.join(os.path.dirname(HERE), "storage_policy.md")
SCHEMA_VERSION = 1


class StorageError(Exception):
    """A storage call was refused (policy) or failed an integrity check."""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_policy(path):
    if not os.path.isfile(path):
        raise StorageError(f"storage policy missing: {path}")
    with open(path, encoding="utf-8") as f:
        m = re.search(r"```json\s*(\{.*?\})\s*```", f.read(), re.S)
    if not m:
        raise StorageError("no JSON policy block in storage_policy.md")
    return json.loads(m.group(1))


def _j(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False)


class _DB:
    def __init__(self, path):
        self.path = path
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")

    def x(self, sql, args=()):
        with self.conn:
            return self.conn.execute(sql, args)

    def q(self, sql, args=()):
        return self.conn.execute(sql, args).fetchall()

    def close(self):
        self.conn.close()


SCHEMAS = {
    "content.db": """
        CREATE TABLE IF NOT EXISTS objects (key TEXT PRIMARY KEY, zone TEXT NOT NULL, sha256 TEXT NOT NULL, size INTEGER NOT NULL,
            content_type TEXT, producer TEXT NOT NULL, restricted INTEGER NOT NULL, put_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS objects_zone ON objects(zone);""",
    "knowledge.db": """
        CREATE TABLE IF NOT EXISTS documents (item_key TEXT PRIMARY KEY, source TEXT, source_item_id TEXT, title TEXT, owner TEXT,
            stage TEXT, status TEXT, version_hash TEXT, detail TEXT, updated TEXT, updated_by TEXT);
        CREATE TABLE IF NOT EXISTS units (unit_id TEXT PRIMARY KEY, item_key TEXT, section TEXT, heading TEXT, lang TEXT, dedupe_status TEXT,
            type TEXT, intent TEXT, kb TEXT, domain TEXT, audience TEXT, plans TEXT, states TEXT, plan_year TEXT, freshness TEXT,
            review_by TEXT, effective TEXT, ready INTEGER, failed TEXT, requires_legal_regate INTEGER, indexed INTEGER, chunks INTEGER,
            version_hash TEXT, updated TEXT, updated_by TEXT);
        CREATE INDEX IF NOT EXISTS units_item ON units(item_key);
        CREATE TABLE IF NOT EXISTS tasks (task_id TEXT PRIMARY KEY, agent TEXT, subject TEXT, item_key TEXT, reason TEXT, assignee_role TEXT,
            status TEXT DEFAULT 'open', opened TEXT, run_id TEXT);""",
    "retrieval.db": """
        CREATE TABLE IF NOT EXISTS nodes (id TEXT PRIMARY KEY, kind TEXT, props TEXT, updated_by TEXT);
        CREATE TABLE IF NOT EXISTS edges (src TEXT, rel TEXT, dst TEXT, props TEXT, producer TEXT, PRIMARY KEY (src, rel, dst));
        CREATE INDEX IF NOT EXISTS edges_dst ON edges(dst);
        CREATE TABLE IF NOT EXISTS vectors (chunk_id TEXT PRIMARY KEY, item_key TEXT, unit_id TEXT, kb TEXT, intent TEXT, audience TEXT,
            lang TEXT, status TEXT, model TEXT, meta TEXT, vector BLOB);
        CREATE INDEX IF NOT EXISTS vectors_item ON vectors(item_key);
        CREATE TABLE IF NOT EXISTS keyword_plain (chunk_id TEXT PRIMARY KEY, body TEXT);
        CREATE TABLE IF NOT EXISTS answer_cache (key TEXT PRIMARY KEY, unit_id TEXT, version_hash TEXT, value TEXT, created TEXT);""",
    "workflow.db": """
        CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL, producer TEXT NOT NULL,
            item_key TEXT, ts TEXT, payload TEXT NOT NULL, digest TEXT UNIQUE);
        CREATE INDEX IF NOT EXISTS events_producer ON events(producer, seq);
        CREATE TABLE IF NOT EXISTS offsets (consumer TEXT, producer TEXT, seq INTEGER, updated TEXT, PRIMARY KEY (consumer, producer));
        CREATE TABLE IF NOT EXISTS dead_letter (id INTEGER PRIMARY KEY AUTOINCREMENT, seq INTEGER, consumer TEXT, reason TEXT, ts TEXT);
        CREATE TABLE IF NOT EXISTS memory (agent TEXT, key TEXT, value TEXT, updated TEXT, PRIMARY KEY (agent, key));""",
    "logs.db": """
        CREATE TABLE IF NOT EXISTS audit (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, action TEXT, record TEXT,
            source_hash TEXT, prev_hash TEXT, hash TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
        CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
        CREATE TABLE IF NOT EXISTS checkpoints (seq INTEGER PRIMARY KEY, head_hash TEXT, signature TEXT, ts TEXT);
        CREATE TRIGGER IF NOT EXISTS ckpt_no_update BEFORE UPDATE ON checkpoints BEGIN SELECT RAISE(ABORT, 'checkpoints are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS ckpt_no_delete BEFORE DELETE ON checkpoints BEGIN SELECT RAISE(ABORT, 'checkpoints are append-only'); END;
        CREATE TABLE IF NOT EXISTS oplog (id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT, run_id TEXT, ts TEXT, report TEXT);
        CREATE TABLE IF NOT EXISTS metrics (id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT, run_id TEXT, name TEXT, value REAL, ts TEXT);
        CREATE TABLE IF NOT EXISTS answer_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, channel TEXT, interaction_id TEXT,
            question_scrubbed TEXT, unit_id TEXT, version_hash TEXT, abstained INTEGER, latency_ms INTEGER);""",
    "platform.db": """
        CREATE TABLE IF NOT EXISTS registry (kind TEXT, name TEXT, sha256 TEXT, agent TEXT, content TEXT, registered_at TEXT,
            PRIMARY KEY (kind, name, sha256));
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);""",
}


class Storage:
    def __init__(self, data_dir, principal, policy_path=None):
        self.policy = load_policy(policy_path or DEFAULT_POLICY)
        if principal not in self.policy["principals"]:
            raise StorageError(f"unknown principal: {principal}")
        self.principal = principal
        self.p = self.policy["principals"][principal]
        self.agent = principal not in ("orchestrator", "operator", "privacy_officer")
        self.dir = os.path.realpath(data_dir)
        os.makedirs(os.path.join(self.dir, "objects"), exist_ok=True)
        self.db = {}
        for name, ddl in SCHEMAS.items():
            d = _DB(os.path.join(self.dir, name))
            d.conn.executescript(ddl)
            self.db[name] = d
        self._migrate()
        self.fts = self._init_fts()
        self.db["platform.db"].x("INSERT OR IGNORE INTO meta VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        self.db["platform.db"].x("INSERT OR IGNORE INTO meta VALUES ('created', ?)", (now(),))
        self.objects, self.bus, self.knowledge = Objects(self), Bus(self), Knowledge(self)
        self.graph, self.vectors, self.keyword, self.cache = Graph(self), Vectors(self), Keyword(self), Cache(self)
        self.memory, self.audit, self.logs, self.registry = Memory(self), Audit(self), Logs(self), Registry(self)

    def _migrate(self):
        """Add columns introduced after a data folder was created (data folders are regenerated, but old ones keep working)."""
        for dbname, tables in MIGRATIONS.items():
            d = self.db[dbname]
            for table, cols in tables.items():
                have = {r["name"] for r in d.q(f"PRAGMA table_info({table})")}
                for col in cols:
                    if col.split()[0] not in have:
                        d.x(f"ALTER TABLE {table} ADD COLUMN {col}")

    def _init_fts(self):
        d = self.db["retrieval.db"]
        try:
            d.conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS keyword_fts USING fts5(chunk_id UNINDEXED, body)")
            return True
        except sqlite3.OperationalError:
            return False  # this Python's SQLite has no FTS5: keyword search falls back to a pure-Python BM25

    def close(self):
        for d in self.db.values():
            d.close()

    # ------------------------------------------------------------------ policy checks
    def need(self, ok, what):
        if not ok:
            raise StorageError(f"{self.principal} is not allowed to {what} (storage_policy.md)")

    def can_read_zone(self, zone):
        return zone in self.p["read_zones"] or zone in self.p["write_zones"]

    def can_write_store(self, store):
        return store in self.p["write_stores"]

    def stats(self):
        out = {}
        for name, table in [("content.db", "objects"), ("knowledge.db", "documents"), ("knowledge.db", "units"), ("knowledge.db", "tasks"),
                            ("retrieval.db", "nodes"), ("retrieval.db", "edges"), ("retrieval.db", "vectors"), ("retrieval.db", "answer_cache"),
                            ("workflow.db", "events"), ("workflow.db", "dead_letter"), ("workflow.db", "memory"), ("logs.db", "audit"),
                            ("logs.db", "checkpoints"), ("logs.db", "oplog"), ("logs.db", "metrics"), ("logs.db", "answer_log"),
                            ("platform.db", "registry")]:
            out[f"{name.split('.')[0]}.{table}"] = self.db[name].q(f"SELECT COUNT(*) FROM {table}")[0][0]
        out["keyword.engine"] = "sqlite-fts5" if self.fts else "python-bm25"
        return out


# ====================================================================== objects (zones)
class Objects:
    def __init__(self, s):
        self.s, self.db = s, s.db["content.db"]

    def _path(self, key):
        if ".." in key.split("/") or key.startswith("/"):
            raise StorageError("invalid object key")
        return os.path.join(self.s.dir, "objects", key)

    def put(self, key, data, content_type=None):
        zone = key.split("/", 1)[0]
        self.s.need(zone in self.s.p["write_zones"], f"write zone '{zone}'")
        sha = hashlib.sha256(data).hexdigest()
        row = self.db.q("SELECT sha256 FROM objects WHERE key=?", (key,))
        if row and row[0][0] == sha:
            return key
        path = self._path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        restricted = int(self.s.policy["zones"].get(zone, {}).get("restricted", True))
        self.db.x("INSERT OR REPLACE INTO objects VALUES (?,?,?,?,?,?,?,?)",
                  (key, zone, sha, len(data), content_type, self.s.principal, restricted, now()))
        return key

    def get(self, key):
        zone = key.split("/", 1)[0]
        self.s.need(self.s.can_read_zone(zone), f"read zone '{zone}'")
        row = self.db.q("SELECT sha256 FROM objects WHERE key=?", (key,))
        if not row:
            raise StorageError(f"object not found: {key}")
        with open(self._path(key), "rb") as f:
            data = f.read()
        if hashlib.sha256(data).hexdigest() != row[0][0]:
            raise StorageError(f"integrity check failed for {key}")
        return data

    def get_json(self, key):
        return json.loads(self.get(key).decode("utf-8"))

    def list(self, zone):
        self.s.need(self.s.can_read_zone(zone), f"list zone '{zone}'")
        return [r["key"] for r in self.db.q("SELECT key FROM objects WHERE zone=? ORDER BY key", (zone,))]


# ====================================================================== event bus
class Bus:
    def __init__(self, s):
        self.s, self.db = s, s.db["workflow.db"]

    def publish(self, event):
        topic = event.get("event")
        self.s.need(topic in self.s.p["publish"], f"publish '{topic}'")
        payload = _j(event)
        digest = hashlib.sha256((self.s.principal + payload).encode()).hexdigest()
        cur = self.db.x("INSERT OR IGNORE INTO events (topic, producer, item_key, ts, payload, digest) VALUES (?,?,?,?,?,?)",
                        (topic, self.s.principal, event.get("item_key"), event.get("ts") or now(), payload, digest))
        return cur.lastrowid

    def read(self, producers=None, after=0):
        """Events from the producers this principal may consume from, oldest first: [(seq, event)]."""
        allowed = self.s.p["consume_from"]
        producers = producers or allowed
        for p in producers:
            self.s.need(p in allowed, f"consume events from '{p}'")
        if not producers:
            return []
        rows = self.db.q(f"SELECT seq, payload FROM events WHERE producer IN ({','.join('?' * len(producers))}) AND seq>? ORDER BY seq",
                         (*producers, after))
        return [(r["seq"], json.loads(r["payload"])) for r in rows]

    def commit(self, producer, seq):
        self.s.need(producer in self.s.p["consume_from"], f"commit offsets for '{producer}'")
        self.db.x("INSERT OR REPLACE INTO offsets VALUES (?,?,?,?)", (self.s.principal, producer, seq, now()))

    def lag(self):
        out = {}
        for r in self.db.q("SELECT consumer, producer, seq FROM offsets"):
            head = self.db.q("SELECT COALESCE(MAX(seq),0) FROM events WHERE producer=?", (r["producer"],))[0][0]
            out[r["consumer"]] = {"from": r["producer"], "offset": r["seq"], "lag": self.db.q(
                "SELECT COUNT(*) FROM events WHERE producer=? AND seq>?", (r["producer"], r["seq"]))[0][0], "head": head}
        return out

    def dead_letter(self, seq, reason):
        self.db.x("INSERT INTO dead_letter (seq, consumer, reason, ts) VALUES (?,?,?,?)", (seq, self.s.principal, reason, now()))


# ====================================================================== knowledge store
DOC_COLS = ["source", "source_item_id", "title", "owner", "stage", "status", "version_hash", "detail"]
UNIT_COLS = ["item_key", "section", "heading", "lang", "dedupe_status", "type", "intent", "kb", "domain", "audience", "plans", "states",
             "plan_year", "freshness", "review_by", "effective", "ready", "failed", "requires_legal_regate", "indexed", "chunks", "version_hash",
             "approval_status", "approved_version", "approvers", "publish_on", "serving"]
MIGRATIONS = {"knowledge.db": {"units": ["approval_status TEXT", "approved_version TEXT", "approvers TEXT", "publish_on TEXT", "serving INTEGER"]}}


class Knowledge:
    def __init__(self, s):
        self.s, self.db = s, s.db["knowledge.db"]

    def _upsert(self, table, key_col, key, cols, fields):
        bad = [k for k in fields if k not in cols]
        if bad:
            raise StorageError(f"unknown {table} fields: {bad}")
        vals = {k: (_j(v) if isinstance(v, (list, dict)) else v) for k, v in fields.items()}
        vals.update(updated=now(), updated_by=self.s.principal)
        names = [key_col] + list(vals)
        self.db.x(f"INSERT INTO {table} ({','.join(names)}) VALUES ({','.join('?' * len(names))}) "
                  f"ON CONFLICT({key_col}) DO UPDATE SET {','.join(f'{k}=excluded.{k}' for k in vals)}", (key, *vals.values()))

    def upsert_document(self, item_key, **fields):
        self.s.need(self.s.can_write_store("knowledge.documents"), "write knowledge.documents")
        self._upsert("documents", "item_key", item_key, DOC_COLS, fields)

    def upsert_unit(self, unit_id, **fields):
        self.s.need(self.s.can_write_store("knowledge.units"), "write knowledge.units")
        self._upsert("units", "unit_id", unit_id, UNIT_COLS, fields)

    def document(self, item_key):
        r = self.db.q("SELECT * FROM documents WHERE item_key=?", (item_key,))
        return dict(r[0]) if r else None

    def units(self, item_key=None, **where):
        sql, args = "SELECT * FROM units WHERE 1=1", []
        if item_key:
            sql += " AND item_key=?"
            args.append(item_key)
        for k, v in where.items():
            if k not in UNIT_COLS:
                raise StorageError(f"unknown unit field {k}")
            sql += f" AND {k}=?"
            args.append(v)
        return [dict(r) for r in self.db.q(sql + " ORDER BY unit_id", args)]

    def open_task(self, task, agent):
        self.s.need(self.s.agent, "open tasks")
        self.db.x("INSERT OR IGNORE INTO tasks (task_id, agent, subject, item_key, reason, assignee_role, opened, run_id) VALUES (?,?,?,?,?,?,?,?)",
                  (task["task_id"], agent, task.get("subject") or task.get("item_key"), task.get("item_key"), task.get("reason"),
                   task.get("assignee_role"), task.get("ts") or now(), task.get("run_id")))

    def tasks(self, role=None, status="open"):
        sql, args = "SELECT * FROM tasks WHERE status=?", [status]
        if role:
            sql += " AND assignee_role=?"
            args.append(role)
        return [dict(r) for r in self.db.q(sql + " ORDER BY opened", args)]


# ====================================================================== knowledge graph
class Graph:
    def __init__(self, s):
        self.s, self.db = s, s.db["retrieval.db"]

    def _w(self):
        self.s.need(self.s.can_write_store("graph"), "write the knowledge graph")

    def node(self, id_, kind, **props):
        self._w()
        self.db.x("INSERT INTO nodes VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET kind=excluded.kind, props=excluded.props, updated_by=excluded.updated_by",
                  (id_, kind, _j(props), self.s.principal))

    def edge(self, src, rel, dst, **props):
        self._w()
        self.db.x("INSERT OR REPLACE INTO edges VALUES (?,?,?,?,?)", (src, rel, dst, _j(props), self.s.principal))

    def clear_from(self, src_prefix, rels):
        """Remove this producer's edges for a document before re-adding them (a new version replaces the old facts)."""
        self._w()
        self.db.x(f"DELETE FROM edges WHERE src LIKE ? AND producer=? AND rel IN ({','.join('?' * len(rels))})",
                  (src_prefix + "%", self.s.principal, *rels))

    def neighbors(self, id_, rel=None, direction="out"):
        col, other = ("src", "dst") if direction == "out" else ("dst", "src")
        sql, args = f"SELECT {other} AS node, rel, props FROM edges WHERE {col}=?", [id_]
        if rel:
            sql += " AND rel=?"
            args.append(rel)
        return [{"node": r["node"], "rel": r["rel"], "props": json.loads(r["props"] or "{}")} for r in self.db.q(sql, args)]


# ====================================================================== vectors + keyword + hybrid search
class Vectors:
    def __init__(self, s):
        self.s, self.db = s, s.db["retrieval.db"]

    def upsert(self, chunk_id, vector, model, status="staging", **meta):
        self.s.need(self.s.can_write_store("vectors"), "write vectors")
        self.s.need(status == "staging", "write anything but staging vectors (promotion needs governance.approved)")
        blob = array.array("f", vector).tobytes()
        self.db.x("INSERT OR REPLACE INTO vectors VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (chunk_id, meta.get("item_key"), meta.get("unit_id"), meta.get("kb"), meta.get("intent"), meta.get("audience"),
                   meta.get("lang"), status, model, _j(meta), blob))

    def delete_item(self, item_key, keep_serving=False):
        self.s.need(self.s.can_write_store("vectors"), "delete vectors")
        if keep_serving:
            self.db.x("DELETE FROM vectors WHERE item_key=? AND status='staging'", (item_key,))
        else:
            self.db.x("DELETE FROM vectors WHERE item_key=?", (item_key,))

    def _approval(self, topic, unit_or_item, version_hash, as_of, key="unit_id"):
        """Find a governance event for this exact unit (or item) and version on the bus. The storage layer checks it itself."""
        rows = self.s.db["workflow.db"].q("SELECT payload FROM events WHERE producer='governance' AND topic=? ORDER BY seq DESC", (topic,))
        for r in rows:
            ev = json.loads(r[0])
            if ev.get(key) == unit_or_item and (version_hash is None or ev.get("version_hash") == version_hash):
                if (ev.get("publish_on") or "") <= as_of:
                    return ev
                return None
        return None

    def promote(self, unit_id, version_hash, as_of):
        """Staging -> serving for one unit, only with a matching governance.approved event whose publish date has arrived."""
        self.s.need(self.s.can_write_store("vectors"), "promote vectors")
        if not self._approval("governance.approved", unit_id, version_hash, as_of):
            raise StorageError(f"no governance.approved event for {unit_id} at this version with a publish date on or before {as_of}")
        n = self.db.x("UPDATE vectors SET status='serving' WHERE unit_id=? AND json_extract(meta, '$.version_hash')=?",
                      (unit_id, version_hash)).rowcount
        self.db.x("DELETE FROM vectors WHERE unit_id=? AND status='serving' AND json_extract(meta, '$.version_hash')<>?", (unit_id, version_hash))
        return n

    def retire(self, item_key, as_of):
        self.s.need(self.s.can_write_store("vectors"), "retire vectors")
        if not self._approval("governance.retire_approved", item_key, None, as_of, key="item_key"):
            raise StorageError(f"no governance.retire_approved event for {item_key}")
        return self.db.x("DELETE FROM vectors WHERE item_key=?", (item_key,)).rowcount

    def search(self, vector, k=5, model=None, **filters):
        sql, args = "SELECT chunk_id, model, vector, meta FROM vectors WHERE 1=1", []
        for col, v in filters.items():
            if col not in ("kb", "intent", "audience", "lang", "status"):
                raise StorageError(f"cannot filter vectors on {col}")
            sql += f" AND {col}=?"
            args.append(v)
        out = []
        for r in self.db.q(sql, args):
            if model and r["model"] != model:
                raise StorageError(f"embedding model mismatch: index has {r['model']}, query uses {model}")
            v = array.array("f")
            v.frombytes(r["vector"])
            out.append((sum(a * b for a, b in zip(vector, v)), r["chunk_id"], json.loads(r["meta"])))
        return sorted(out, key=lambda x: -x[0])[:k]


class Keyword:
    def __init__(self, s):
        self.s, self.db = s, s.db["retrieval.db"]

    def upsert(self, chunk_id, body):
        self.s.need(self.s.can_write_store("keyword"), "write the keyword index")
        self.db.x("INSERT OR REPLACE INTO keyword_plain VALUES (?,?)", (chunk_id, body))
        if self.s.fts:
            self.db.x("DELETE FROM keyword_fts WHERE chunk_id=?", (chunk_id,))
            self.db.x("INSERT INTO keyword_fts (chunk_id, body) VALUES (?,?)", (chunk_id, body))

    def delete_prefix(self, prefix):
        self.s.need(self.s.can_write_store("keyword"), "delete from the keyword index")
        self.db.x("DELETE FROM keyword_plain WHERE chunk_id LIKE ?", (prefix + "%",))
        if self.s.fts:
            self.db.x("DELETE FROM keyword_fts WHERE chunk_id LIKE ?", (prefix + "%",))

    def search(self, query, k=5):
        from .embed import STOP
        extra = {"how", "what", "when", "where", "who", "why", "which", "much", "many", "my", "me", "i", "we", "our", "get", "about",
                 "cuánto", "cuanto", "cómo", "como", "qué", "mi", "mis", "puedo"}
        words = [w for w in re.findall(r"[\wáéíóúñü]+", query.lower()) if len(w) > 1 and w not in STOP and w not in extra]
        if not words:
            return []
        if self.s.fts:
            match = " OR ".join('"' + w.replace('"', "") + '"' for w in words)
            rows = self.db.q("SELECT chunk_id, bm25(keyword_fts) AS s FROM keyword_fts WHERE keyword_fts MATCH ? ORDER BY s LIMIT ?", (match, k))
            return [(-r["s"], r["chunk_id"]) for r in rows]
        docs = self.db.q("SELECT chunk_id, body FROM keyword_plain")          # pure-Python BM25 fallback
        toks = [(d["chunk_id"], re.findall(r"[\wáéíóúñü]+", d["body"].lower())) for d in docs]
        n, avg = len(toks), (sum(len(t) for _, t in toks) / max(1, len(toks)))
        df = {w: sum(1 for _, t in toks if w in t) for w in words}
        scored = []
        for cid, t in toks:
            s = 0.0
            for w in words:
                tf = t.count(w)
                if tf:
                    idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                    s += idf * tf * 2.4 / (tf + 1.4 * (0.25 + 0.75 * len(t) / avg))
            if s:
                scored.append((s, cid))
        return sorted(scored, reverse=True)[:k]


class Cache:
    def __init__(self, s):
        self.s, self.db = s, s.db["retrieval.db"]

    def put(self, key, unit_id, version_hash, value):
        self.s.need(self.s.can_write_store("cache"), "write the answer cache")
        self.db.x("INSERT OR REPLACE INTO answer_cache VALUES (?,?,?,?,?)", (key, unit_id, version_hash, _j(value), now()))

    def get(self, key):
        r = self.db.q("SELECT value FROM answer_cache WHERE key=?", (key,))
        return json.loads(r[0][0]) if r else None

    def purge_item(self, item_key):
        self.s.need(self.s.can_write_store("cache"), "purge the answer cache")
        return self.db.x("DELETE FROM answer_cache WHERE unit_id LIKE ?", (item_key + "#%",)).rowcount


# ====================================================================== workflow state / agent memory
class Memory:
    def __init__(self, s):
        self.s, self.db = s, s.db["workflow.db"]

    def put(self, key, value, agent=None):
        agent = agent or self.s.principal
        self.s.need(self.s.agent and agent == self.s.principal, f"write memory for '{agent}'")
        self.db.x("INSERT OR REPLACE INTO memory VALUES (?,?,?,?)", (agent, key, _j(value), now()))

    def get(self, key, agent=None, default=None):
        r = self.db.q("SELECT value FROM memory WHERE agent=? AND key=?", (agent or self.s.principal, key))
        return json.loads(r[0][0]) if r else default


# ====================================================================== audit (WORM, hash-chained, signed checkpoints)
class Audit:
    def __init__(self, s):
        self.s, self.db = s, s.db["logs.db"]

    def _key(self):
        kdir = os.path.join(self.s.dir, "secrets")
        path = os.path.join(kdir, "audit_signing.key")
        if not os.path.isfile(path):
            os.makedirs(kdir, exist_ok=True)
            with open(path, "wb") as f:
                f.write(os.urandom(32))
            os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
        with open(path, "rb") as f:
            return f.read()

    def append(self, actor, action, record, source_hash=None):
        self.s.need(self.s.agent and actor.startswith(self.s.principal), f"append audit records as '{actor}'")
        last = self.db.q("SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1")
        prev = last[0]["hash"] if last else "0" * 64
        ts = now()
        body = _j({"ts": ts, "actor": actor, "action": action, "record": record, "source_hash": source_hash, "prev_hash": prev})
        h = hashlib.sha256(body.encode()).hexdigest()
        cur = self.db.x("INSERT INTO audit (ts, actor, action, record, source_hash, prev_hash, hash) VALUES (?,?,?,?,?,?,?)",
                        (ts, actor, action, _j(record), source_hash, prev, h))
        if cur.lastrowid % int(self.s.policy["audit_checkpoint_every"]) == 0:
            self.checkpoint()
        return cur.lastrowid

    def checkpoint(self):
        last = self.db.q("SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1")
        if not last:
            return None
        sig = hmac.new(self._key(), last[0]["hash"].encode(), hashlib.sha256).hexdigest()
        self.db.x("INSERT OR IGNORE INTO checkpoints VALUES (?,?,?,?)", (last[0]["seq"], last[0]["hash"], sig, now()))
        return last[0]["seq"]

    def verify(self):
        prev, n = "0" * 64, 0
        for r in self.db.q("SELECT * FROM audit ORDER BY seq"):
            body = _j({"ts": r["ts"], "actor": r["actor"], "action": r["action"], "record": json.loads(r["record"]),
                       "source_hash": r["source_hash"], "prev_hash": r["prev_hash"]})
            if r["prev_hash"] != prev or hashlib.sha256(body.encode()).hexdigest() != r["hash"]:
                return False, n, r["seq"]
            prev, n = r["hash"], n + 1
        key = self._key()
        for c in self.db.q("SELECT * FROM checkpoints"):
            row = self.db.q("SELECT hash FROM audit WHERE seq=?", (c["seq"],))
            if not row or row[0][0] != c["head_hash"] or \
                    not hmac.compare_digest(hmac.new(key, c["head_hash"].encode(), hashlib.sha256).hexdigest(), c["signature"]):
                return False, n, c["seq"]
        return True, n, None


# ====================================================================== logs, metrics, answer log
class Logs:
    def __init__(self, s):
        self.s, self.db = s, s.db["logs.db"]

    def run_report(self, agent, run_id, report):
        self.s.need(self.s.agent and agent == self.s.principal, "write run reports for another agent")
        self.db.x("INSERT INTO oplog (agent, run_id, ts, report) VALUES (?,?,?,?)", (agent, run_id, now(), _j(report)))
        for name, value in (report.get("counts") or {}).items():
            self.db.x("INSERT INTO metrics (agent, run_id, name, value, ts) VALUES (?,?,?,?,?)", (agent, run_id, name, value, now()))

    def answer(self, channel, interaction_id, question_scrubbed, unit_id, version_hash, abstained, latency_ms):
        self.s.need(self.s.can_write_store("answer_log"), "write the answer log")
        self.db.x("INSERT INTO answer_log (ts, channel, interaction_id, question_scrubbed, unit_id, version_hash, abstained, latency_ms) "
                  "VALUES (?,?,?,?,?,?,?,?)", (now(), channel, interaction_id, question_scrubbed, unit_id, version_hash, int(abstained), latency_ms))

    def metrics(self, agent=None):
        sql = "SELECT agent, name, value, run_id FROM metrics WHERE id IN (SELECT MAX(id) FROM metrics GROUP BY agent, name)"
        rows = [dict(r) for r in self.db.q(sql)]
        return [r for r in rows if not agent or r["agent"] == agent]


# ====================================================================== model / prompt / policy registry
class Registry:
    def __init__(self, s):
        self.s, self.db = s, s.db["platform.db"]

    def register(self, kind, name, content):
        self.s.need(self.s.agent, "register artifacts")
        sha = hashlib.sha256(content).hexdigest()
        self.db.x("INSERT OR IGNORE INTO registry VALUES (?,?,?,?,?,?)",
                  (kind, name, sha, self.s.principal, content.decode("utf-8", errors="replace"), now()))
        return sha

    def latest(self, kind, name):
        r = self.db.q("SELECT sha256, content, registered_at FROM registry WHERE kind=? AND name=? ORDER BY registered_at DESC LIMIT 1", (kind, name))
        return dict(r[0]) if r else None

    def list(self):
        return [dict(r) for r in self.db.q("SELECT kind, name, agent, substr(sha256,1,12) AS version, registered_at FROM registry ORDER BY kind, name, registered_at")]
