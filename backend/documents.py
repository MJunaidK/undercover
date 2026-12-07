"""The policy wording and the claims manual, split into sections for lookup."""

import math
import re
from dataclasses import dataclass
from functools import cache

from backend.db import DATA_DIR
from backend.models import SectionHit, SectionRef

DOCUMENTS = {
    "policy_wording": ("Policy wording", "policy_wording.md"),
    "claims_manual": ("Claims manual", "claims_manual.md"),
}
HEADING = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)
STOP_WORDS = {"a", "an", "and", "in", "is", "of", "on", "or", "the", "to", "with"}
RESULTS = 5
EXCERPT_LENGTH = 200
SHORTEST_PLURAL = 4
TITLE_BONUS = 3
MOST_COUNTED = 3


@dataclass(frozen=True)
class Section:
    document: str
    number: str
    title: str
    text: str

    def ref(self) -> SectionRef:
        return SectionRef(
            document=self.document,
            document_title=DOCUMENTS[self.document][0],
            number=self.number,
            title=self.title,
        )


@cache
def sections(document: str) -> list[Section]:
    """Split a document at its numbered headings."""
    text = (DATA_DIR / DOCUMENTS[document][1]).read_text(encoding="utf-8")
    found = list(HEADING.finditer(text))
    ends = [match.start() for match in found[1:]] + [len(text)]
    return [
        Section(document, m.group(1), m.group(2), text[m.end() : end].strip())
        for m, end in zip(found, ends, strict=True)
    ]


def words(text: str) -> list[str]:
    """Lowercase words with a plural s taken off, so "months" finds "month"."""
    found = re.findall(r"[a-z0-9]+", text.lower())
    return [
        w[:-1] if len(w) >= SHORTEST_PLURAL and w.endswith("s") else w for w in found
    ]


@cache
def index() -> list[tuple[Section, set[str], list[str]]]:
    """Return every section with the words of its title and of its text."""
    return [
        (section, set(words(section.title)), words(section.text))
        for document in DOCUMENTS
        for section in sections(document)
    ]


def excerpt(section: Section, query_words: set[str]) -> str:
    """Return the line of a section with the most query words, shortened."""
    lines = [line for line in section.text.splitlines() if line.strip()]
    best = max(lines, key=lambda line: len(query_words & set(words(line))), default="")
    return best.strip()[:EXCERPT_LENGTH]


def search(query: str) -> list[SectionHit]:
    """Return the sections that best match a query, most relevant first.

    A word counts for more the fewer sections hold it, and for more again in a title.
    """
    query_words = set(words(query)) - STOP_WORDS
    entries = index()
    holders = {
        word: sum(word in title or word in body for _, title, body in entries)
        for word in query_words
    }

    def score(title: set[str], body: list[str]) -> float:
        return sum(
            math.log(1 + len(entries) / holders[word])
            * (
                (TITLE_BONUS if word in title else 0)
                + min(body.count(word), MOST_COUNTED)
            )
            for word in query_words
            if holders[word]
        )

    scored = [(score(title, body), section) for section, title, body in entries]
    best = sorted((pair for pair in scored if pair[0] > 0), key=lambda p: -p[0])
    return [
        SectionHit(**section.ref().model_dump(), excerpt=excerpt(section, query_words))
        for _, section in best[:RESULTS]
    ]
