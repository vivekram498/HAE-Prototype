# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""The embedding model the vector store is built with (stand-in for a multilingual embedding model such as BGE-M3).

Vectors record MODEL_ID; a query embedded with a different model is refused, so the index and the query always match.
Must stay identical to the Embed and index agent's agentkit/text.py embed().
"""
import math
import re
import unicodedata
import zlib

MODEL_ID = "feature-hash-512-v1"
DIM = 512
EN = {"the", "of", "and", "to", "a", "in", "is", "for", "on", "that", "with", "as", "by", "it", "be", "are", "or", "your", "you",
      "this", "at", "from", "an", "if", "not", "can", "will", "have", "has", "do", "does", "they", "their", "per", "after", "before"}
STOP = EN | {"el", "la", "los", "las", "de", "del", "que", "y", "en", "por", "para", "su", "con", "un", "una", "es"}


def _strip_md(text):
    text = re.sub(r"<!--.*?-->", " ", text or "", flags=re.S)
    text = re.sub(r"[*_`>#|]|^\s*[-\d]+\.\s|^\s*- \[[ x]\]\s", " ", text, flags=re.M)
    return re.sub(r"\s+", " ", text).strip()


def _norm(text):
    t = unicodedata.normalize("NFKD", _strip_md(text).lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9$% ]+", " ", t).split()


def embed(text):
    t = [x for x in _norm(text) if x not in STOP]
    feats = t + [a + "_" + b for a, b in zip(t, t[1:])]
    v = [0.0] * DIM
    for f in feats:
        h = zlib.crc32(f.encode())
        v[h % DIM] += 1.0 if (h >> 9) & 1 else -1.0
    v = [math.copysign(1 + math.log(abs(x)), x) if x else 0.0 for x in v]
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / n, 5) for x in v]
