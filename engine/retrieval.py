"""Cross-lingual lexical retrieval: section chunking + concept-normalised BM25.

No embeddings and no provider calls. Every token is mapped to (a) a normalised
surface form and (b) a concept tag from config/glossary.json when one matches.
Concept tags are what let `sauna thamel ma cha ki chhaina?` and `सौना कुन शाखामा छ?`
reach the English-only amenities table.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .text import TOKEN, nfc, normalize_digits, phonetic

ROOT = Path(__file__).resolve().parent.parent
KB_DIR = ROOT / "kb"
GLOSSARY_PATH = ROOT / "config" / "glossary.json"

DEVA_SUFFIXES = ("हरूका", "हरूको", "हरूलाई", "हरू", "हरु", "भन्दा", "सम्म", "देखि", "बाट", "लाई",
                 "को", "का", "की", "मा", "ले", "मै", "भित्र")
EN_STOP = {"the", "a", "an", "is", "are", "do", "does", "you", "your", "i", "my", "me", "of",
           "to", "and", "or", "in", "on", "at", "for", "it", "there", "have", "has", "can",
           "what", "which", "how", "any", "please", "hi", "hello", "we", "our", "be", "will",
           "with", "this", "that", "if", "not", "no", "yes", "per", "from", "by", "as", "so"}
NE_STOP_ROMAN = {phonetic(w) for w in ("ma", "cha", "chha", "ho", "ko", "ki", "ra", "pani", "ke",
                                        "hamro", "tapai", "mero", "malai", "garna", "huncha", "le",
                                        "lai", "nai", "chu", "hu", "yo", "tyo", "sir")}
NE_STOP_DEVA = {"छ", "हो", "र", "पनि", "म", "मेरो", "तपाईं", "तपाईंहरूले", "के", "कुन", "गर्न",
                "मिल्छ", "हुन्छ", "नमस्ते", "कृपया", "छन्", "थियो"}


def deva_stem(w: str) -> str:
    for suf in DEVA_SUFFIXES:
        if w.endswith(suf) and len(w) > len(suf) + 1:
            return w[: -len(suf)]
    return w


def en_stem(w: str) -> str:
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _norm(tok: str) -> str:
    if re.match(r"[ऀ-ॿ]", tok):
        return "d:" + deva_stem(tok)
    if tok.isdigit():
        return tok
    return "l:" + phonetic(en_stem(tok))


class Glossary:
    def __init__(self, path: Path = GLOSSARY_PATH, enabled: bool = True) -> None:
        self.map: dict[str, set[str]] = {}
        self.enabled = enabled
        if not enabled:
            return
        data = json.loads(path.read_text(encoding="utf-8"))
        for concept, forms in data.items():
            if concept.startswith("_"):
                continue
            for f in forms:
                for t in TOKEN.findall(nfc(f.lower())):
                    self.map.setdefault(_norm(t), set()).add("c:" + concept)

    def concepts(self, norm_tok: str) -> set[str]:
        return self.map.get(norm_tok, set()) if self.enabled else set()


def analyze(text: str, glossary: Glossary) -> list[str]:
    out = []
    for raw in TOKEN.findall(nfc(normalize_digits(text))):
        tok = raw.lower()
        if tok in EN_STOP or tok in NE_STOP_DEVA:
            continue
        n = _norm(tok)
        if n.startswith("l:") and n[2:] in NE_STOP_ROMAN:
            continue
        out.append(n)
        out.extend(sorted(glossary.concepts(n)))
    return out


@dataclass
class Chunk:
    doc: str
    idx: int
    text: str

    @property
    def cid(self) -> str:
        return f"{self.doc}#{self.idx}"


SPLIT_MIN_CHARS = 1500
TITLE_WEIGHT = 2  # title tokens counted this many extra times (BM25F-style field boost)


def load_chunks(kb_dir: Path = KB_DIR) -> list[Chunk]:
    """One chunk per '## ' section, each prefixed with the document title.

    Sections keep tables whole, which the baseline's 800-character slicing did not
    (it cut the pricing table mid-row).
    """
    chunks = []
    for path in sorted(kb_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        title = lines[0].lstrip("# ").strip() if lines else path.stem
        parts = re.split(r"\n(?=## )", text)
        # short docs stay whole: splitting a 900-char doc only dilutes its title terms
        if len(parts) == 1 or len(text) < SPLIT_MIN_CHARS:
            chunks.append(Chunk(path.name, 0, text.strip()))
            continue
        head = parts[0].strip()
        for i, part in enumerate(parts[1:]):
            body = part.strip()
            # carry the intro paragraph (e.g. "prices include VAT") on the first section
            prefix = head if i == 0 else f"# {title}"
            chunks.append(Chunk(path.name, i, f"{prefix}\n\n{body}"))
    return chunks


class BM25Index:
    def __init__(self, chunks: list[Chunk], glossary: Glossary, k1: float = 1.2, b: float = 0.75):
        self.chunks = chunks
        self.glossary = glossary
        self.doc_text = {p.name: p.read_text(encoding="utf-8").strip() for p in sorted(KB_DIR.glob("*.md"))}
        self.k1, self.b = k1, b
        self.docs = []
        for c in chunks:
            counts = Counter(analyze(c.text, glossary))
            title = c.text.splitlines()[0].lstrip("# ")
            for _ in range(TITLE_WEIGHT):
                counts.update(analyze(title, glossary))
            self.docs.append(counts)
        self.lens = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.lens) / len(self.lens)
        df = Counter(t for d in self.docs for t in d)
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 4) -> list[tuple[float, Chunk]]:
        q = analyze(query, self.glossary)
        qc = Counter(q)
        scored = []
        for i, d in enumerate(self.docs):
            s = 0.0
            for t, qtf in qc.items():
                tf = d.get(t)
                if not tf:
                    continue
                denom = tf + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avg)
                s += self.idf[t] * tf * (self.k1 + 1) / denom
            if s > 0:
                scored.append((s, self.chunks[i]))
        scored.sort(key=lambda x: -x[0])
        return scored[:k]

    def search_docs(self, query: str, k: int = 3) -> list[tuple[float, str, str]]:
        """Rank sections, then return the top-k WHOLE documents (score, doc name, text).

        Sections are the unit of scoring; documents are the unit of context. A section
        hit on the pricing doc's fee table used to hide that its plan table (the one
        with the monthly prices) was not in the context: the live run answered "the
        monthly price is not listed". KB docs are small (largest ~900 tokens). Whole docs
        put 100% of reference-answer numbers in context vs 80% for sections. k=4 keeps
        held-out doc hit at 42/45 (k=3: 39/45) for ~330 more tokens per call
        (python -m eval.retrieval_bench).
        """
        out, seen = [], set()
        for s, c in self.search(query, len(self.chunks)):
            if c.doc in seen:
                continue
            seen.add(c.doc)
            out.append((s, c.doc, self.doc_text[c.doc]))
            if len(out) == k:
                break
        return out


def build_index(glossary_enabled: bool = True) -> BM25Index:
    return BM25Index(load_chunks(), Glossary(enabled=glossary_enabled))