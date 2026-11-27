# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Deterministic text tools (standard library only) used by jobs 3-7.

These stand in for the models named in the design (fastText lid.176, LaBSE / BGE-M3, MinHash/LSH, embeddings, BM25)
so the prototype runs without installs. Each function names the production model it replaces.
"""
import math
import re
import unicodedata
import zlib

WORD = re.compile(r"[a-záéíóúñü0-9$%]+(?:[.,][0-9]+)?", re.I)
ES_WORDS = {"el", "la", "los", "las", "de", "del", "que", "y", "en", "por", "para", "su", "sus", "con", "un", "una", "es", "se", "no",
            "al", "lo", "como", "más", "pero", "sus", "le", "ya", "o", "este", "esta", "cuando", "usted", "puede", "cuesta", "cuestan",
            "nivel", "días", "afiliado", "afiliados", "médico", "llame", "hay", "también", "siga", "sobre", "precios", "aviso"}
EN_WORDS = {"the", "of", "and", "to", "a", "in", "is", "for", "on", "that", "with", "as", "by", "it", "be", "are", "or", "your", "you",
            "this", "at", "from", "an", "if", "not", "can", "will", "have", "has", "do", "does", "they", "their", "per", "after", "before"}


def tokens(text):
    return [t.lower() for t in WORD.findall(text or "")]


# ------------------------------------------------------------------ language ID (stands in for fastText lid.176)
def line_lang(line):
    toks = tokens(line)
    es = sum(1 for t in toks if t in ES_WORDS) + 2 * len(re.findall(r"[ñ¿¡]|ción\b|ámos\b", line.lower()))
    en = sum(1 for t in toks if t in EN_WORDS)
    if es == en == 0:
        return None
    return "es" if es > en else "en"


def detect_lang(text):
    """Returns ('en' | 'es' | 'mixed', share_es)."""
    votes = [l for l in (line_lang(x) for x in re.split(r"\n+|(?<=[.!?])\s+", text or "")) if l]
    if not votes:
        return "en", 0.0
    es = votes.count("es") / len(votes)
    if votes.count("es") >= 1 and votes.count("en") >= 1 and 0.2 <= es <= 0.8:
        return "mixed", round(es, 2)
    return ("es" if es > 0.5 else "en"), round(es, 2)


# ------------------------------------------------------------------ normalisation, shingles (stands in for MinHash / LSH)
def strip_md(text):
    text = re.sub(r"<!--.*?-->", " ", text or "", flags=re.S)
    text = re.sub(r"[*_`>#|]|^\s*[-\d]+\.\s|^\s*- \[[ x]\]\s", " ", text, flags=re.M)
    return re.sub(r"\s+", " ", text).strip()


def norm(text):
    t = unicodedata.normalize("NFKD", strip_md(text).lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9$% ]+", " ", t).split()


def norm_hash(text):
    return format(zlib.crc32(" ".join(norm(text)).encode()), "08x") + format(len(norm(text)), "x")


def shingles(text, n=2):
    w = norm(text)
    return {zlib.crc32(" ".join(w[i:i + n]).encode()) for i in range(max(1, len(w) - n + 1))} if w else set()


def content_words(text):
    """Hashed content words (no stop words, 3+ letters): the near-duplicate fingerprint."""
    return {zlib.crc32(w.encode()) for w in norm(text) if len(w) > 2 and w not in STOP}


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a and b else 0.0


# ------------------------------------------------------------------ facts (numbers that must agree)
MONEY = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?")
PCT = re.compile(r"\d+(?:\.\d+)?\s?%")


def numeric_facts(text):
    """Dollar amounts and percentages, normalised. Used to check EN/ES pairs and near-duplicates."""
    t = text or ""
    money = {m.replace(" ", "").replace(",", "") for m in MONEY.findall(t)}
    pct = {p.replace(" ", "") for p in PCT.findall(t)}
    return money | pct


FACT_RULES = [
    # (fact name, regex with one capture group, normaliser)
    ("mail_order_multiplier", r"(\d+(?:\.\d+)?)\s*(?:times|x)\s*(?:the\s*)?(?:30-day\s*|retail\s*)?copay", float),
    ("mail_order_delivery_days", r"(\d+\s*to\s*\d+)\s*business days", lambda s: re.sub(r"\s+", " ", s)),
]


def topic_facts(text):
    out = {}
    low = (text or "").lower()
    if "mail" not in low:
        return out
    for name, rx, fn in FACT_RULES:
        m = re.search(rx, low)
        if m:
            out[name] = fn(m.group(1))
    return out


# ------------------------------------------------------------------ vectors + BM25 (stand in for BGE-M3 embeddings and a BM25 index)
DIM = 512
STOP = EN_WORDS | {"el", "la", "los", "las", "de", "del", "que", "y", "en", "por", "para", "su", "con", "un", "una", "es"}


def features(text):
    t = [x for x in norm(text) if x not in STOP]
    return t + [a + "_" + b for a, b in zip(t, t[1:])]


def embed(text):
    """Feature-hashing vector, sublinear tf, L2-normalised. Production: a multilingual embedding model."""
    v = [0.0] * DIM
    for f in features(text):
        h = zlib.crc32(f.encode())
        v[h % DIM] += 1.0 if (h >> 9) & 1 else -1.0
    v = [math.copysign(1 + math.log(abs(x)), x) if x else 0.0 for x in v]
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / n, 5) for x in v]


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b))


class BM25:
    def __init__(self, docs, k1=1.4, b=0.75):
        self.docs = [features(d) for d in docs]
        self.k1, self.b = k1, b
        self.avg = sum(len(d) for d in self.docs) / max(1, len(self.docs))
        self.df = {}
        for d in self.docs:
            for t in set(d):
                self.df[t] = self.df.get(t, 0) + 1
        self.n = len(self.docs)

    def scores(self, query):
        q = features(query)
        out = []
        for d in self.docs:
            tf, s = {}, 0.0
            for t in d:
                tf[t] = tf.get(t, 0) + 1
            for t in q:
                if t in tf:
                    idf = math.log(1 + (self.n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                    s += idf * tf[t] * (self.k1 + 1) / (tf[t] + self.k1 * (1 - self.b + self.b * len(d) / self.avg))
            out.append(s)
        return out


def rrf(*rankings, k=60):
    """Reciprocal rank fusion of several ranked lists of ids."""
    score = {}
    for r in rankings:
        for i, x in enumerate(r):
            score[x] = score.get(x, 0) + 1 / (k + i + 1)
    return sorted(score, key=lambda x: -score[x])


# ------------------------------------------------------------------ markdown sections
def sections_from_md(md):
    """Split a normalised/scrubbed Markdown file on its '<!-- section sN -->' markers -> [(sid, heading, body)]."""
    parts = re.split(r"<!-- section (s\d+) -->\n", md)
    out = []
    for i in range(1, len(parts), 2):
        block = parts[i + 1]
        m = re.match(r"## (.*)\n?", block)
        heading = m.group(1).strip() if m else ""
        body = block[m.end():].strip() if m else block.strip()
        out.append((parts[i], heading, body))
    return out
