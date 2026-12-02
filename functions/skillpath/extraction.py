"""Skill extraction and normalization.

Two complementary extractors feed one normalizer:

1. Taxonomy matcher - fast, high-precision alias matching against the catalog
   (the O*NET-style "occupational benchmark" from the design doc).
2. BERT span tagger - Hugging Face token-classification models fine-tuned for
   skill extraction (JobBERT, Zhang et al. 2022). It finds skill phrases the
   alias list does not know about; each span is normalized back onto the
   catalog, and anything that cannot be mapped is returned as "unmapped" for
   the user to review instead of being silently dropped.

A third, lightweight source sits beside the alias matcher: per-skill phrase
patterns from the catalog ("led a team of 5" -> Leadership) for skills that are
described rather than named.

The BERT tagger is on by default (transformers and torch are in
requirements.txt). If they are missing, the models cannot be downloaded, or
SKILLPATH_NER=off, extraction falls back to the taxonomy matcher alone and the
response's "model" field says "taxonomy-only".
"""
from __future__ import annotations

import difflib
import logging
import os
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Protocol

from .catalog import Catalog, normalize_text

log = logging.getLogger(__name__)

DEFAULT_MODELS = (
    "jjzha/jobbert_skill_extraction",      # skills: "manage stakeholder expectations"
    "jjzha/jobbert_knowledge_extraction",  # knowledge: "Python", "AWS"
)
BERT_MIN_SCORE = 0.55
FUZZY_CUTOFF = 0.94  # close spellings only: "Kubernets" -> Kubernetes
MIN_FUZZY_LENGTH = 8  # shorter names are never fuzzy-matched
MAX_PIECE_LENGTH = 400  # characters per piece sent to the model
PATTERN_CONFIDENCE = 0.75  # described skills are a weaker signal than a named one
MODEL_CACHE_DIR = "/tmp/huggingface"  # the only reliably writable path on Cloud Functions

# Words that are not a skill on their own; used to tidy the "unmapped" list.
GENERIC_WORDS = frozenset(
    "a an and the of in on for to with using or by at from as is are be "
    "experience experienced skills skill knowledge ability abilities work working "
    "team teams others company environment systems system software applications "
    "application tools various new strong excellent good goals".split()
)

STRONG_CUES = re.compile(
    r"\b(expert|advanced|extensive|deep|architect(?:ed)?|led|lead|owned|designed|"
    r"mentor(?:ed|ing)?|senior|principal|certified)\b",
    re.I,
)
WEAK_CUES = re.compile(
    r"\b(basic|familiar(?:ity)?|exposure|beginner|introductory|coursework|"
    r"learning|some experience)\b",
    re.I,
)
YEARS_WINDOW = 25  # characters between "N years" and the skill name
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b", re.I)
JD_REQUIRED = re.compile(r"\b(required|must|essential|minimum|need(?:ed)?|requirements?)\b", re.I)
JD_OPTIONAL = re.compile(r"\b(nice to have|a plus|bonus|preferred|desirable|optional)\b", re.I)


# --------------------------------------------------------------------------- types


@dataclass
class Mention:
    """A single skill mention found in a resume or job description."""

    skill_id: str
    text: str
    sentence: str
    source: str          # "taxonomy" | "pattern" | "bert"
    confidence: float


@dataclass
class ExtractedSkill:  # pylint: disable=too-many-instance-attributes
    """A normalized skill with proficiency estimate and supporting evidence."""

    skill_id: str
    name: str
    category: str
    level: int
    confidence: float
    sources: list[str]
    mentions: int
    evidence: list[str] = field(default_factory=list)
    level_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Return the skill in the callable API representation."""
        return {
            "skillId": self.skill_id,
            "name": self.name,
            "category": self.category,
            "level": self.level,
            "confidence": round(self.confidence, 2),
            "sources": self.sources,
            "mentions": self.mentions,
            "evidence": self.evidence,
            "levelReasons": self.level_reasons,
        }


class SpanTagger(Protocol):  # pylint: disable=too-few-public-methods
    """Interface implemented by optional skill span taggers."""

    name: str

    def tag(self, sentences: list[str]) -> list[list[tuple[str, float]]]:
        """Return, for each sentence, the (span_text, score) pairs the model found."""


# ------------------------------------------------------------------ BERT tagger


class BertSpanTagger:  # pylint: disable=too-few-public-methods
    """Wraps one or more Hugging Face BIO token-classification models."""

    def __init__(self, model_ids: tuple[str, ...] = DEFAULT_MODELS, batch_size: int = 16):
        """Load each Hugging Face model; models that fail to load are skipped."""
        # Model files are downloaded on first use; keep them somewhere writable.
        os.environ.setdefault("HF_HOME", MODEL_CACHE_DIR)
        # Heavyweight dependency; imported only when BERT tagging is enabled.
        from transformers import pipeline  # pylint: disable=import-error,import-outside-toplevel

        self.batch_size = batch_size
        self._pipes = []
        loaded = []
        for model_id in model_ids:
            try:
                self._pipes.append(
                    pipeline(
                        "token-classification",
                        model=model_id,
                        aggregation_strategy="none",
                        device=-1,
                    )
                )
                loaded.append(model_id)
            except Exception as exc:  # pylint: disable=broad-exception-caught
                # One model failing to load should not disable the other.
                log.warning("Could not load skill model %s: %s", model_id, exc)
        if not self._pipes:
            raise RuntimeError("No skill extraction model could be loaded.")
        self.name = "+".join(m.rsplit("/", maxsplit=1)[-1] for m in loaded)

    def tag(self, sentences: list[str]) -> list[list[tuple[str, float]]]:
        """Return candidate skill spans and confidence scores per sentence."""
        results: list[list[tuple[str, float]]] = [[] for _ in sentences]
        if not sentences:
            return results
        failures = 0
        for pipe in self._pipes:
            try:
                outputs = pipe(sentences, batch_size=self.batch_size)
            except Exception as exc:  # pylint: disable=broad-exception-caught
                failures += 1
                log.warning("A skill model failed on this text: %s", exc)
                continue
            for i, (sentence, tokens) in enumerate(zip(sentences, outputs)):
                results[i].extend(decode_bio(sentence, tokens))
        if failures == len(self._pipes):
            raise RuntimeError("Every skill extraction model failed.")
        return results


def decode_bio(sentence: str, tokens: list[dict]) -> list[tuple[str, float]]:
    """Combine BERT token predictions into complete skill phrases."""
    results = []
    current_start = None
    current_end = None
    current_scores = []

    def save_span():
        """Add the phrase being built, if any, to the results."""
        if current_start is None or current_end is None:
            return

        phrase = sentence[current_start:current_end].strip(" ,.;:()")
        if phrase:
            confidence = sum(current_scores) / len(current_scores)
            results.append((phrase, confidence))

    for token in sorted(tokens, key=lambda t: t.get("start") or 0):
        label = str(token.get("entity", "O")).upper().split("-", 1)[0]
        start = token.get("start")
        end = token.get("end")

        if start is None or end is None:
            continue

        if not 0 <= start < end <= len(sentence):
            continue

        if label not in ("B", "I"):
            save_span()
            current_start = None
            current_end = None
            current_scores = []
            continue

        score = float(token.get("score", 0.0))

        if current_start is None:
            current_start = start
            current_end = end
            current_scores = [score]
            continue

        # Join subword tokens even when BERT incorrectly labels them B.
        # Examples: S + ##QL = SQL, Re + ##act = React.
        same_word = (
            start == current_end
            and (
                str(token.get("word", "")).startswith("##")
                or sentence[start:end] in ("+", "#")
            )
        )

        if same_word:
            current_end = end
            current_scores.append(score)
            continue

        # Continue multiword phrases when BERT uses the I label.
        gap = sentence[current_end:start]

        if label == "I" and start >= current_end and not gap.strip():
            current_end = end
            current_scores.append(score)
            continue

        # Otherwise, start a new entity.
        save_span()
        current_start = start
        current_end = end
        current_scores = [score]

    save_span()
    return results


TAGGER_RETRY_SECONDS = 300  # after a failed load, wait this long before trying again
_tagger_state: dict = {"tagger": None, "failed_at": None}


def get_default_tagger() -> SpanTagger | None:
    """Return the BERT tagger, loading it once per warm instance.

    Returns None when BERT is switched off (SKILLPATH_NER=off) or cannot be
    loaded. A failed load is retried after TAGGER_RETRY_SECONDS rather than
    remembered for the life of the instance, so one bad download at start-up
    does not leave the instance on the taxonomy matcher for good.
    """
    if os.environ.get("SKILLPATH_NER", "bert").lower() in ("off", "0", "false", "none"):
        return None
    if _tagger_state["tagger"] is not None:
        return _tagger_state["tagger"]
    failed_at = _tagger_state["failed_at"]
    if failed_at is not None and time.monotonic() - failed_at < TAGGER_RETRY_SECONDS:
        return None
    models = tuple(
        model.strip()
        for model in os.environ.get("SKILLPATH_NER_MODELS", "").split(",")
        if model.strip()
    )
    try:
        _tagger_state["tagger"] = BertSpanTagger(models or DEFAULT_MODELS)
        _tagger_state["failed_at"] = None
    except Exception as exc:  # pylint: disable=broad-exception-caught
        # Missing packages, no network, out of memory: keep the taxonomy matcher working.
        _tagger_state["failed_at"] = time.monotonic()
        log.warning("BERT skill tagger unavailable, using taxonomy matcher only: %s", exc)
    return _tagger_state["tagger"]


# --------------------------------------------------------------- core pipeline


BULLETS = " \t-*•·▪●–"
LINE_END = re.compile(r"[.!?:;]$")


def _join_wrapped_lines(text: str) -> list[str]:
    """Undo hard line wraps so each piece is a whole sentence or list entry.

    PDF text breaks lines at the page width, mid-sentence. A line continues the
    previous one when that line has no closing punctuation and this one starts
    in lower case, or the previous line ends with a comma. Bullets and blank
    lines always start a new piece.
    """
    lines: list[str] = []
    fresh = True  # the next line must start a new piece
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped:
            fresh = True
            continue
        is_bullet = stripped[0] in "-*•·▪●–"
        line = stripped.strip(BULLETS)
        if not line:
            continue
        previous = lines[-1] if lines else ""
        continues = (
            not fresh
            and not is_bullet
            and previous
            and not LINE_END.search(previous)
            and (line[0].islower() or previous.endswith(","))
        )
        if continues:
            lines[-1] = f"{previous} {line}"
        else:
            lines.append(line)
        fresh = False
    return lines


def _chunks(part: str, max_length: int = MAX_PIECE_LENGTH) -> list[str]:
    """Cut a long piece into chunks of at most ``max_length``, preferring spaces.

    Nothing is dropped, so skills at the end of a long line are still read.
    """
    chunks = []
    while len(part) > max_length:
        split_at = part.rfind(" ", 0, max_length + 1)
        if split_at <= 0:  # one very long "word": cut it where it is
            split_at = max_length
        chunk = part[:split_at].strip()
        if chunk:
            chunks.append(chunk)
        part = part[split_at:].strip()
    if part:
        chunks.append(part)
    return chunks


def split_sentences(text: str) -> list[str]:
    """Split text into sentences and list entries of bounded length for skill extraction."""
    pieces: list[str] = []
    for line in _join_wrapped_lines(text):
        for part in re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9])", line):
            part = part.strip()
            if len(part) > 1:
                pieces.extend(_chunks(part))
    return pieces


# A known skill followed by one of these is still that skill ("Python programming").
GENERIC_SUFFIXES = (
    " programming",
    " development",
    " experience",
    " skills",
    " proficiency",
    " knowledge",
    " expertise",
)


def normalize_span(span: str, catalog: Catalog) -> str | None:
    """Map a model-tagged phrase to a catalog skill id, without unsafe partial matches.

    In order: an exact name or alias; a known skill plus a generic word
    ("Python programming"); a described skill from the catalog's phrase
    patterns ("led meetings"); a close spelling of a long name. Anything
    else stays unmapped so the learner can match it by hand.
    """
    phrase = span.strip()
    if not phrase:
        return None

    exact = catalog.resolve_alias(phrase)
    if exact:
        return exact

    normalized = normalize_text(phrase)
    for suffix in GENERIC_SUFFIXES:
        if normalized.endswith(suffix):
            skill_id = catalog.resolve_alias(normalized[: -len(suffix)].strip())
            if skill_id:
                return skill_id

    for pattern, skill_id in catalog.phrase_patterns:
        if pattern.search(phrase):
            return skill_id

    # Small spelling differences only, and never for short names such as
    # SQL, Java, C++ or C#, where one letter is a different technology.
    if len(normalized) >= MIN_FUZZY_LENGTH:
        close = difflib.get_close_matches(
            normalized, list(catalog.alias_index), n=1, cutoff=FUZZY_CUTOFF
        )
        if close:
            return catalog.alias_index[close[0]]
    return None


def find_mentions(
    sentences: list[str], catalog: Catalog, tagger: SpanTagger | None
) -> tuple[list[Mention], dict[str, int]]:
    """Find catalog skill aliases and optional model-tagged skill phrases."""
    mentions: list[Mention] = []
    unmapped: dict[str, int] = defaultdict(int)

    for sentence in sentences:
        for m in catalog.alias_pattern.finditer(sentence):
            sid = catalog.resolve_alias(m.group(0))
            if sid:
                mentions.append(Mention(sid, m.group(0), sentence, "taxonomy", 0.9))
        for pattern, sid in catalog.phrase_patterns:
            m = pattern.search(sentence)
            if m:
                mentions.append(Mention(sid, m.group(0), sentence, "pattern", PATTERN_CONFIDENCE))

    if tagger is not None:
        try:
            tagged = tagger.tag(sentences)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            # A failed optional model should not prevent taxonomy-based results.
            log.warning("BERT tagging failed, continuing with taxonomy matches: %s", exc)
            tagged = []
        for sentence, spans in zip(sentences, tagged):
            for span, score in spans:
                if score < BERT_MIN_SCORE or len(span) > 80:
                    continue
                sid = normalize_span(span, catalog)
                if sid:
                    mentions.append(Mention(sid, span, sentence, "bert", 0.6 + 0.35 * score))
                elif is_useful_phrase(span):
                    unmapped[normalize_text(span)] += 1
    return mentions, unmapped


def is_useful_phrase(span: str) -> bool:
    """Whether a model-tagged phrase is worth showing as a possible skill.

    Drops fragments, numbers and phrases made only of generic words
    ("experience", "team"), which the taggers produce fairly often.
    """
    text = normalize_text(span)
    words = re.findall(r"[a-z0-9+#.]+", text)
    if not 3 <= len(text) <= 60 or not 1 <= len(words) <= 6:
        return False
    if not re.search(r"[a-z]", text):
        return False
    return any(w not in GENERIC_WORDS and len(w) > 1 for w in words)


LEVEL_NAMES = {1: "Awareness", 2: "Beginner", 3: "Intermediate", 4: "Advanced", 5: "Expert"}


def _lvl(level: int) -> str:
    """Level as shown in reasons, e.g. "Intermediate (3)"."""
    return f"{LEVEL_NAMES[level]} ({level})"


def _years_near_skill(unique: list[tuple[str, str]]) -> list[tuple[int, str]]:
    """(years, phrase) pairs stated within YEARS_WINDOW characters of the skill."""
    years: list[tuple[int, str]] = []
    for sentence, text in unique:
        pos = sentence.lower().find(text.lower())
        if pos < 0:
            continue
        for match in YEARS.finditer(sentence):
            near_start = abs(match.end() - pos) <= YEARS_WINDOW
            near_end = abs(match.start() - (pos + len(text))) <= YEARS_WINDOW
            if near_start or near_end:
                years.append((int(match.group(1)), match.group(0).strip()))
    return years


def _apply_years(level: int, years: list[tuple[int, str]], reasons: list[str]) -> int:
    """Raise ``level`` to the floor implied by the most years stated, if higher."""
    if not years:
        return level
    most, phrase = max(years)
    # Under a year: Beginner; 1-2: Intermediate; 3-5: Advanced; 6+: Expert.
    floor = 2 if most < 1 else 3 if most <= 2 else 4 if most <= 5 else 5
    if floor > level:
        reasons.append(f"\u201c{phrase}\u201d stated next to it: raised to {_lvl(floor)}.")
        return floor
    reasons.append(
        f"\u201c{phrase}\u201d stated next to it: supports {_lvl(floor)}, no change."
    )
    return level


def _wording_context(sentences: list[str], unique: list[tuple[str, str]]) -> list[str]:
    """Each sentence with the skill's own matched text removed.

    Wording cues are looked for around the skill, not inside its own name: the
    "Basic" in "Visual Basic" or the "led" that matched Leadership is not a cue.
    """
    context = []
    for sentence in sentences:
        rest = sentence
        for other, text in unique:
            if other == sentence and text:
                rest = re.sub(re.escape(text), " ", rest, flags=re.I)
        context.append(rest)
    return context


def _apply_wording(level: int, around: list[str], reasons: list[str]) -> int:
    """Strong wording adds one level; only-beginner wording caps it at Beginner."""
    strong = next((m.group(0) for s in around if (m := STRONG_CUES.search(s))), None)
    if strong:
        new = min(5, level + 1)
        reasons.append(
            f"Strong wording (\u201c{strong}\u201d): +1 to {_lvl(new)}."
            if new > level
            else f"Strong wording (\u201c{strong}\u201d): already at the maximum."
        )
        level = new

    if around and all(WEAK_CUES.search(s) for s in around):
        weak = WEAK_CUES.search(around[0]).group(0)
        if level > 2:
            reasons.append(
                f"Only described with beginner wording (\u201c{weak}\u201d): "
                f"capped at {_lvl(2)}."
            )
        else:
            reasons.append(f"Beginner wording (\u201c{weak}\u201d) keeps it at {_lvl(level)}.")
        level = min(level, 2)
    return level


def explain_level(mentions: list[tuple[str, str]]) -> tuple[int, list[str]]:
    """Heuristic 1-5 proficiency estimate, plus one plain sentence per rule applied.

    ``mentions`` are (sentence, matched text) pairs. Years of experience only
    count when stated close to the skill ("4 years of SQL", "Python (6 yrs)"),
    not for a sentence's overall experience. The reasons are shown to users so
    they can judge the estimate and correct it.
    """
    unique = list(dict.fromkeys(mentions))
    sentences = list(dict.fromkeys(s for s, _ in unique))
    count = len(sentences)
    # Starting point: 3+ separate sentences suggest regular use.
    level = 3 if count >= 3 else 2
    reasons = [
        f"Mentioned in {count} sentence{'s' if count != 1 else ''}, "
        f"so it starts at {_lvl(level)}."
        + ("" if count >= 3 else f" 3 or more mentions would start at {_lvl(3)}.")
    ]
    level = _apply_years(level, _years_near_skill(unique), reasons)
    level = _apply_wording(level, _wording_context(sentences, unique), reasons)
    return max(1, min(5, level)), reasons


def estimate_level(mentions: list[tuple[str, str]]) -> int:
    """Heuristic 1-5 proficiency estimate from (sentence, matched text) pairs."""
    return explain_level(mentions)[0]


def apply_level_overrides(skills: list[dict], overrides) -> list[dict]:
    """Apply levels the user set themselves on top of the estimated ones.

    ``skills`` are ``ExtractedSkill.to_dict()`` rows; ``overrides`` maps
    skillId -> level (0-5) as stored for the user. Every row gets
    ``estimatedLevel`` (the heuristic's value) and ``userSet``. Overrides for
    skills not found in the resume, or with invalid values, are ignored.
    """
    overrides = overrides if isinstance(overrides, dict) else {}
    out = []
    for row in skills:
        row = {**row, "estimatedLevel": row["level"], "userSet": False}
        value = overrides.get(row["skillId"])
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 5:
            row["level"] = value
            row["userSet"] = True
        out.append(row)
    out.sort(key=lambda r: (-r["level"], -r.get("confidence", 0), r["name"]))
    return out


def _snippet(sentence: str, needle: str, width: int = 140) -> str:
    """The sentence, or a window of ``width`` characters around ``needle`` if longer."""
    if len(sentence) <= width:
        return sentence
    idx = max(0, sentence.lower().find(needle.lower()))
    start = max(0, idx - width // 3)
    return ("…" if start else "") + sentence[start:start + width].strip() + "…"


# One pass that gathers matches, evidence and levels; splitting it would mean
# passing the same five collections between helpers.
def extract_skills(  # pylint: disable=too-many-locals
    text: str, catalog: Catalog, tagger: SpanTagger | None = None
) -> dict:
    """Identify skills in text and return estimates with evidence and metadata."""
    sentences = split_sentences(text)
    mentions, unmapped = find_mentions(sentences, catalog, tagger)

    by_skill: dict[str, list[Mention]] = defaultdict(list)
    for m in mentions:
        by_skill[m.skill_id].append(m)

    skills: list[ExtractedSkill] = []
    for sid, ms in by_skill.items():
        skill = catalog.skills[sid]
        sents = [m.sentence for m in ms]
        pairs = [(m.sentence, m.text) for m in ms]
        evidence = list(dict.fromkeys(_snippet(m.sentence, m.text) for m in ms))[:2]
        sources = sorted({m.source for m in ms})
        level, reasons = explain_level(pairs)
        confidence = max(m.confidence for m in ms)
        if "bert" in sources and len(sources) > 1:
            confidence = min(0.99, confidence + 0.05)  # the model and the catalog agree
        skills.append(
            ExtractedSkill(
                skill_id=sid,
                name=skill.name,
                category=skill.category,
                level=level,
                confidence=confidence,
                sources=sources,
                mentions=len(set(sents)),
                evidence=evidence,
                level_reasons=reasons,
            )
        )
    skills.sort(key=lambda s: (-s.level, -s.confidence, s.name))

    return {
        "skills": [s.to_dict() for s in skills],
        "unmapped": [
            {"text": t, "count": c}
            for t, c in sorted(unmapped.items(), key=lambda kv: (-kv[1], kv[0]))[:15]
        ],
        "model": tagger.name if tagger else "taxonomy-only",
        "sentenceCount": len(sentences),
    }


# ------------------------------------------------- job description -> target role


def requirements_from_job_description(
    text: str, catalog: Catalog, tagger: SpanTagger | None = None
) -> list[dict]:
    """Build a custom target-role profile from a pasted job description."""
    sentences = split_sentences(text)
    mentions, _ = find_mentions(sentences, catalog, tagger)
    by_skill: dict[str, list[str]] = defaultdict(list)
    for m in mentions:
        by_skill[m.skill_id].append(m.sentence)

    reqs = []
    for sid, sents in by_skill.items():
        unique = list(dict.fromkeys(sents))
        level, importance = 3, 3
        years = [int(y) for s in unique for y in YEARS.findall(s)]
        if years and max(years) >= 5:
            level = 4
        if any(STRONG_CUES.search(s) for s in unique):
            level = 4
        if any(JD_REQUIRED.search(s) for s in unique):
            importance += 1
        if len(unique) >= 2:
            importance += 1
        if all(JD_OPTIONAL.search(s) or WEAK_CUES.search(s) for s in unique):
            level, importance = 2, 2
        reqs.append({"skillId": sid, "level": level, "importance": min(5, importance)})
    reqs.sort(key=lambda r: (-r["importance"], -r["level"], r["skillId"]))
    return reqs
