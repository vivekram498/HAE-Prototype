# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""PHI recognisers, context check, masking and residual scan. Standard library only.

Design mapping: presidio.scan() -> pattern recognisers · deid_ner() -> context-cued name recogniser ·
llm_context_check() -> sentence-level context check (deterministic stand-in for the BAA-gateway LLM pass) · mask() -> typed tokens.
"""
import re
from dataclasses import dataclass

DATE_RX = (r"(?:\d{1,2}/\d{1,2}(?:/\d{2,4})?|\d{4}-\d{2}-\d{2}|"
           r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4})")
NAME_RX = r"[A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+){0,2}"
NOT_NAMES = {"ID", "Services", "Service", "Communications", "Portal", "Profile", "Handbook", "Experience", "Support", "Id"}
STATES = {"Florida", "Texas", "Arizona", "California", "Georgia", "Mexico", "Spanish", "English"}
ABBREV = {"mr", "mrs", "ms", "dr", "e.g", "i.e", "ext", "st", "no", "vs", "etc"}

RECOGNISERS = [
    # (type, regex, base confidence, context regex looked for just before the match, confidence with context, strong identifier?)
    ("MEMBER_ID", r"\b(?:SMP-\d{4}-\d{4}|H\d{8})\b", 0.99, None, None, True),
    ("SSN", r"\b\d{3}-\d{2}-\d{4}\b", 0.6, r"(?i)(ssn|social security|social)\W{0,4}$", 0.97, True),
    ("EMAIL", r"\b[\w.+-]+@[\w-]+\.[a-z]{2,}\b", 0.95, None, None, True),
    ("DOB", r"\b" + DATE_RX + r"\b", 0.3, r"(?i)(dob|d\.o\.b\.|date of birth|born( on)?)\W{0,4}$", 0.97, True),
    ("PHONE", r"(?<![\d-])(?:\(\d{3}\)\s?\d{3}[-.\s]\d{4}|\d{3}[-.]\d{3}[-.]\d{4})(?![\d-])", 0.6,
     r"(?i)(phone|callback|call back|cell|tel|mobile)\W{0,4}$", 0.9, False),
    ("ADDRESS", r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s){1,3}(?:Street|St|Lane|Ln|Avenue|Ave|Road|Rd|Drive|Blvd|Boulevard|Court|Ct|Way)\b\.?",
     0.6, None, None, False),
]


@dataclass
class Finding:
    type: str
    start: int
    end: int
    confidence: float
    strong: bool = False

    def value(self, text):
        return text[self.start:self.end]


def _sentences(text):
    """Sentence spans that respect abbreviations like Mrs. and e.g.; newlines and table rows also end a sentence."""
    spans, start = [], 0
    for m in re.finditer(r"[.!?](?=\s)|\n", text):
        if m.group(0) != "\n":
            word = re.search(r"([\w.]+)$", text[start:m.start()])
            if word and word.group(1).lower().rstrip(".") in ABBREV:
                continue
        spans.append((start, m.end()))
        start = m.end()
    spans.append((start, len(text)))
    return [s for s in spans if s[1] > s[0]]


def _protected(text):
    """Spans that are never PHI: merge fields and bracketed placeholders/tokens."""
    return [(m.start(), m.end()) for m in re.finditer(r"\{\{[^}]*\}\}|\[[^\]\n]{1,40}\]", text)]


def scan(text, not_phi=()):
    found = []
    for typ, rx, base, ctx, ctx_conf, strong in RECOGNISERS:
        for m in re.finditer(rx, text):
            conf = base
            if ctx and re.search(ctx, text[max(0, m.start() - 25):m.start()]):
                conf = ctx_conf
            if m.group(0) in not_phi:
                continue
            found.append(Finding(typ, m.start(), m.end(), conf, strong and conf >= 0.9))
    # names: a name just before a member ID is near-certain; a name after a cue word is likely
    for m in re.finditer(r"(" + NAME_RX + r"),?[ \t]+(?:Member ID|SMP-\d)", text):
        found.append(Finding("NAME", m.start(1), m.end(1), 0.95, True))
    for m in re.finditer(r"\b(?:(?i:member|caller|patient)|Mr\.|Mrs\.|Ms\.|Miss)[ \t]+(" + NAME_RX + ")", text):
        name = m.group(1)
        words = name.split()
        while words and words[-1] in NOT_NAMES:
            words.pop()
        if not words or words[0] in NOT_NAMES:
            continue
        found.append(Finding("NAME", m.start(1), m.start(1) + len(" ".join(words)), 0.7))
    prot = _protected(text)
    found = [f for f in found if not any(a <= f.start and f.end <= b for a, b in prot)]
    return _dedupe(found)


def _dedupe(found):
    found.sort(key=lambda f: (f.start, -(f.end - f.start), -f.confidence))
    out = []
    for f in found:
        if out and f.start < out[-1].end:  # overlap: keep the wider span, the higher confidence and strength
            last = out[-1]
            last.end = max(last.end, f.end)
            if f.confidence > last.confidence:
                last.confidence, last.type = f.confidence, f.type
            last.strong = last.strong or f.strong
            continue
        out.append(f)
    return out


def context_check(text, findings):
    """Within a sentence that has a strong identifier, everything personal becomes high-confidence (including dates and
    places linked to the person). Dates without that context are not PHI and are dropped."""
    out = list(findings)
    for s, e in _sentences(text):
        in_s = [f for f in out if s <= f.start < e]
        named = [f for f in in_s if f.type == "NAME"]
        if named:  # a town or city linked to a named person
            for m in re.finditer(r"\b(?:in|from)\s+(" + NAME_RX + r")", text[s:e]):
                place = m.group(1)
                if place.split()[0] not in STATES:
                    out.append(Finding("LOCATION", s + m.start(1), s + m.end(1), max(f.confidence for f in named)))
            for m in re.finditer(r"\b" + DATE_RX + r"\b", text[s:e]):
                if not any(f.start <= s + m.start() < f.end for f in out):
                    out.append(Finding("DATE", s + m.start(), s + m.end(), 0.3))
        in_s = [f for f in out if s <= f.start < e]
        if any(f.strong for f in in_s):
            for f in in_s:
                f.confidence = max(f.confidence, 0.92)
                if f.type == "DATE" or (f.type == "DOB" and f.confidence < 0.97):
                    f.type = "DATE" if f.type == "DATE" or f.confidence < 0.97 else f.type
    return [f for f in _dedupe(out) if f.confidence >= 0.5]


def mask(text, findings, tokens):
    out, last = [], 0
    for f in sorted(findings, key=lambda f: f.start):
        if f.start < last:
            continue
        out.append(text[last:f.start])
        out.append(tokens.get(f.type, "[PHI]"))
        last = f.end
    out.append(text[last:])
    return "".join(out)


def detect(text, threshold, not_phi=()):
    """Full pipeline: scan -> context check -> (high, low) split."""
    findings = context_check(text, scan(text, not_phi))
    high = [f for f in findings if f.confidence >= threshold]
    low = [f for f in findings if f.confidence < threshold]
    return high, low
