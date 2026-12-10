"""Text search: find mechanisms for a need written in plain language.

The ranking adds four kinds of evidence, each reported in the answer:

1. Words. BM25F over five fields of each record (names, summary, functions,
   typical uses, the rest of the text): a word counts more when it is rare in
   the library, when it sits in a heavier field and, with diminishing returns,
   when it recurs; long texts do not win by length. A word of the query also
   finds the words of its synonym group (``data/search_words.yaml``) at
   reduced weight. Adjacent query words that appear side by side in a name or
   summary add a phrase bonus.
2. Names. A query that contains a name or alias of a mechanism, or is
   contained in one, adds a name bonus.
3. Functions. A phrase of the function vocabulary found in the query adds a
   bonus in proportion to how specific its words are.
4. Motions. Words such as "rotation", "swing" or "straight" are read as
   motions; with "into", "to" or "from" they become the input and the output
   ("turn rotation into a straight push"). A record whose declared motions
   agree gains a bonus.

``match`` says how much of the query a result accounts for: the share of the
query's weight (rarity of its words, words unknown to the library counting
fully) found in the record. It lets a caller tell a strong answer from the
nearest of several weak ones. Everything is deterministic.
"""

from __future__ import annotations

import functools
import itertools
import math
import operator
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_DATA = Path(__file__).parent / "data" / "search_words.yaml"
_WORD = re.compile(r"[a-z0-9]+")

#: Field weights and length normalisation for BM25F.
FIELDS = ("name", "summary", "function", "uses", "body")
WEIGHT = {"name": 3.0, "summary": 2.0, "function": 1.5, "uses": 1.2, "body": 0.5}
LENGTH_B = {"name": 0.3, "summary": 0.6, "function": 0.3, "uses": 0.6, "body": 0.75}
K1 = 1.2
#: A synonym counts this much of the word itself.
SYNONYM = 0.6
#: Bonus for a motion that agrees with an input or output read in the query,
#: and for one mentioned without saying which side it is on.
MOTION_SIDED = 2.5
MOTION_UNSIDED = 1.5
#: Weight, in the match share, of a word found only in the body text.
BODY_ONLY = 0.5
#: Shares of the query's weight a result must account for.
STRONG, PARTIAL = 0.7, 0.4

#: Words that put a motion named before them on the input side and one after on the output side.
_CONNECTORS = frozenset(["into", "to", "onto", "toward", "towards"])


def stem(word: str) -> str:
    """A light, deterministic stemmer: 'rotating', 'rotation' and 'rotate' meet."""
    w = word
    if len(w) <= 3:
        return w
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("sses"):
        w = w[:-2]
    elif w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    if w.endswith("ation") and len(w) - 5 >= 3:
        w = w[:-3]  # rotation -> rotat, as rotate -> rotat below
    else:
        for suffix in ("ing", "ed"):
            rest = w[: -len(suffix)]
            if (
                w.endswith(suffix)
                and len(rest) >= 3
                and not w.endswith("eed")  # speed, feed
                and any(v in rest for v in "aeiouy")  # spring, string keep their ending
            ):
                w = rest
                if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "lsz":
                    w = w[:-1]  # stopping -> stop
                break
    if w.endswith("e") and len(w) >= 4:
        w = w[:-1]  # move, moving, moved -> mov
    return w


@dataclass
class Words:
    """The word lists of ``data/search_words.yaml``, stemmed."""

    stop: frozenset[str]
    groups: dict[str, frozenset[str]]  # stem -> stems of its synonym groups
    motion_phrases: list[tuple[tuple[str, ...], str]]  # (stems, class), longest first
    motion_classes: dict[str, frozenset[str]]  # class -> motion ids

    @classmethod
    def load(cls, path: Path = _DATA) -> Words:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        stop = frozenset(str(w).lower() for w in data["stop_words"])
        groups: dict[str, set[str]] = {}
        for group in data["synonyms"]:
            stems = {stem(t) for g in group for t in _WORD.findall(str(g).lower())}
            for s in stems:
                groups.setdefault(s, set()).update(stems)
        phrases = []
        classes = {}
        for name, entry in data["motion_words"].items():
            classes[name] = frozenset(entry["motions"])
            for phrase in entry["words"]:
                phrases.append((tuple(stem(t) for t in _WORD.findall(str(phrase).lower())), name))
        phrases.sort(key=lambda p: (-len(p[0]), p[0]))
        return cls(stop, {k: frozenset(v) for k, v in groups.items()}, phrases, classes)

    def tokens(self, text: str) -> list[str]:
        return [stem(w) for w in _WORD.findall(text.lower()) if w not in self.stop]


@functools.cache
def words() -> Words:
    return Words.load()


@dataclass
class _Doc:
    fields: dict[str, list[str]]
    counts: dict[str, dict[str, int]] = field(default_factory=dict)
    vocabulary: set[str] = field(default_factory=set)
    pairs: dict[str, set[tuple[str, str]]] = field(default_factory=dict)
    names: list[str] = field(default_factory=list)


def _phrase(text: str) -> str:
    return " ".join(_WORD.findall(text.lower()))


def _joined(raw: list[str]) -> set[str]:
    """Adjacent words written together, so 'four bar' also meets 'fourbar'."""
    return {stem(a + b) for a, b in itertools.pairwise(raw)}


class TextIndex:
    """BM25F index of the records, built once per opened library."""

    def __init__(self, documents: dict[str, dict], vocab) -> None:
        self.w = words()
        self.vocab = vocab
        self.docs: dict[str, _Doc] = {}
        df: dict[str, int] = {}
        for mid, doc in documents.items():
            names = [
                doc["canonical_name"],
                *functools.reduce(operator.iadd, doc["aliases"].values(), []),
            ]
            slug_words = mid.split(".", 1)[1].replace("_", " ")
            readme = doc["readme"]
            fn_text = []
            for fid in doc["functions"]:
                term = vocab.functions[fid]
                fn_text += [fid.replace("_", " "), term.label, *term.aliases]
            raw_names = _WORD.findall(" ".join([*names, slug_words]).lower())
            texts = {
                "name": " ".join([*names, slug_words]),
                "summary": doc["summary"] + " " + readme.get("What it does", ""),
                "function": " ".join(fn_text),
                "uses": readme.get("Typical uses", ""),
                "body": " ".join(
                    v for k, v in readme.items() if k not in ("What it does", "Typical uses")
                ),
            }
            fields = {f: self.w.tokens(t) for f, t in texts.items()}
            fields["name"] += sorted(_joined(raw_names) | _joined(_WORD.findall(slug_words)))
            d = _Doc(fields, names=[_phrase(n) for n in [*names, slug_words]])
            for f, toks in fields.items():
                c: dict[str, int] = {}
                for t in toks:
                    c[t] = c.get(t, 0) + 1
                d.counts[f] = c
                d.vocabulary.update(c)
            for f in ("name", "summary"):
                toks = fields[f]
                d.pairs[f] = set(itertools.pairwise(toks))
            self.docs[mid] = d
            for t in d.vocabulary:
                df[t] = df.get(t, 0) + 1
        n = max(len(self.docs), 1)
        self.n = n
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.idf_unknown = math.log(1 + (n + 0.5) / 0.5)
        self.avg = {
            f: max(sum(len(d.fields[f]) for d in self.docs.values()) / n, 1.0) for f in FIELDS
        }
        self.name_vocabulary = {t for d in self.docs.values() for t in d.counts["name"]}

    # -- reading the query ---------------------------------------------------
    def motions(self, query: str) -> dict:
        """Motion classes named in the query, as input, output or either.

        Phrases are compared stem by stem, so 'pushes' and 'push' read alike.
        "A into B" (or "to", "onto", "towards"): A is the input, B the output.
        "B from A": A is the input, B the output.
        """
        raw = _WORD.findall(query.lower().replace("->", " to ").replace("→", " to "))
        stems = [stem(w) for w in raw]
        taken = [False] * len(stems)
        found: list[tuple[int, str]] = []
        for phrase, cls in self.w.motion_phrases:
            n = len(phrase)
            for i in range(len(stems) - n + 1):
                if tuple(stems[i : i + n]) == phrase and not any(taken[i : i + n]):
                    taken[i : i + n] = [True] * n
                    found.append((i, cls))
        found.sort()
        sided: dict[str, list[str]] = {"input": [], "output": [], "either": []}

        def put(side: str, cls: str) -> None:
            if cls not in sided[side]:
                sided[side].append(cls)

        def splits(word_set: frozenset[str]) -> int | None:
            """First such word with a motion named on each side of it."""
            return next(
                (
                    i
                    for i, w in enumerate(raw)
                    if w in word_set
                    and any(p < i for p, _ in found)
                    and any(p > i for p, _ in found)
                ),
                None,
            )

        into = splits(_CONNECTORS)
        source = splits(frozenset(["from"])) if into is None else None
        trailing_from = next((i for i, w in enumerate(raw) if w == "from"), None)
        for pos, cls in found:
            if into is not None:
                put("input" if pos < into else "output", cls)
            elif source is not None:
                put("output" if pos < source else "input", cls)
            elif trailing_from is not None and pos > trailing_from:
                put("input", cls)  # "lift a rod from a turning shaft"
            else:
                put("either", cls)
        return {k: v for k, v in sided.items() if v}

    def functions(self, query: str) -> list[tuple[str, str]]:
        """Functions of the vocabulary whose label, id or alias appears in the query."""
        text = " " + _phrase(query) + " "
        out: list[tuple[str, str]] = []
        seen = set()
        for phrase, fid in sorted(self.vocab.phrases.items(), key=lambda kv: (-len(kv[0]), kv[0])):
            p = _phrase(phrase)
            if p and f" {p} " in text and fid not in seen:
                seen.add(fid)
                out.append((fid, p))
        for fid in self.vocab.functions:
            p = _phrase(fid.replace("_", " "))
            if f" {p} " in text and fid not in seen:
                seen.add(fid)
                out.append((fid, p))
        return out

    def _query_terms(self, query: str) -> list[tuple[str, float, bool]]:
        """Distinct stems of the query: (stem, weight, required).

        Words written apart in the query but together in a name ('contra
        parallelogram') are added as optional terms: they add evidence when a
        record has them and do not count against the others.
        """
        terms = [
            (t, self.idf.get(t, self.idf_unknown), True)
            for t in dict.fromkeys(self.w.tokens(query))
        ]
        have = {t for t, _, _ in terms}
        content = [w for w in _WORD.findall(query.lower()) if w not in self.w.stop]
        for joined in sorted(_joined(content)):
            if joined in self.name_vocabulary and joined not in have:
                terms.append((joined, self.idf[joined], False))
        return terms

    # -- scoring ---------------------------------------------------------------
    def _bm25(self, d: _Doc, term: str) -> float:
        tf = 0.0
        for f in FIELDS:
            c = d.counts[f].get(term)
            if c:
                norm = 1 - LENGTH_B[f] + LENGTH_B[f] * len(d.fields[f]) / self.avg[f]
                tf += WEIGHT[f] * c / norm
        return 0.0 if tf == 0 else self.idf.get(term, 0.0) * tf / (K1 + tf)

    def score(
        self, mid: str, doc: dict, query: str, reading: dict
    ) -> tuple[float, list[str], float]:
        """Score, evidence and match share of one record."""
        d = self.docs[mid]
        terms = reading["terms"]
        total = sum(w for _, w, required in terms if required)
        score = 0.0
        matched: list[str] = []
        covered = 0.0
        for term, weight, required in terms:
            exact = self._bm25(d, term)
            best, via = exact, term
            for other in sorted(self.w.groups.get(term, ())):
                if other != term:
                    s = SYNONYM * self._bm25(d, other)
                    if s > best + 1e-12:
                        best, via = s, other
            if best > 0:
                score += best
                if required:
                    # The word itself is in the record: covered, even when a synonym
                    # happened to score higher. A word found only in the body text,
                    # or only as a synonym, is weaker evidence and counts less.
                    found_in = term if exact > 0 else via
                    share = 1.0 if exact > 0 else SYNONYM
                    if not any(d.counts[f].get(found_in) for f in FIELDS if f != "body"):
                        share *= BODY_ONLY
                    covered += share * weight
                matched.append(f"word {term}" if exact > 0 else f"word {term} (as {via})")
        # Adjacent query words side by side in a name or summary.
        stems = [t for t, _, required in terms if required]
        for a, b in itertools.pairwise(stems):
            for f, factor in (("name", 1.0), ("summary", 0.6)):
                if (a, b) in d.pairs[f]:
                    score += factor * 0.5 * (self.idf.get(a, 0) + self.idf.get(b, 0))
                    matched.append(f"phrase '{a} {b}' in {f}")
                    break
        # Names: the query is a name, holds one, or is held by one. Only the words
        # that meet count, so a long name gains nothing from its length.
        text = _phrase(query)
        query_weight = sum(self.idf.get(t, 0) for t in self.w.tokens(query))
        best_name = 0.0
        for name in d.names:
            name_terms = self.w.tokens(name)
            if not name_terms:
                continue
            if text == name:
                best_name = max(best_name, 8.0 + query_weight)
            elif f" {name} " in f" {text} " and (
                len(name_terms) > 1 or self.idf.get(name_terms[0], 0) > 2.0
            ):
                best_name = max(best_name, 4.0 + sum(self.idf.get(t, 0) for t in name_terms))
            elif len(text) >= 4 and f" {text} " in f" {name} ":
                best_name = max(best_name, 4.0 + query_weight)
        if best_name:
            score += best_name
            matched.append("name")
        # Functions named in the query.
        own = {a for f in doc["functions"] for a in self.vocab.function_ancestors(f)}
        for fid, phrase in reading["functions"]:
            weight = sum(self.idf.get(t, self.idf_unknown) for t in self.w.tokens(phrase))
            if fid in doc["functions"]:
                score += weight
                matched.append(f"function {fid}")
            elif fid in own:
                score += 0.4 * weight
                matched.append(f"function {fid} (parent)")
        # Motions read in the query.
        motions = reading["motions"]
        classes = self.w.motion_classes
        for side, key in (("input", "input_motion"), ("output", "output_motion")):
            for cls in motions.get(side, []):
                if doc[key] in classes[cls]:
                    score += MOTION_SIDED
                    matched.append(f"{side} motion {cls}")
                    break
        for cls in motions.get("either", []):
            if doc["input_motion"] in classes[cls] or doc["output_motion"] in classes[cls]:
                score += MOTION_UNSIDED
                matched.append(f"motion {cls}")
        share = covered / total if total > 0 else 0.0
        return score, matched, share

    def read(self, query: str) -> dict:
        return {
            "terms": self._query_terms(query),
            "functions": self.functions(query),
            "motions": self.motions(query),
        }


def match_label(share: float) -> str:
    return "strong" if share >= STRONG else "partial" if share >= PARTIAL else "weak"
