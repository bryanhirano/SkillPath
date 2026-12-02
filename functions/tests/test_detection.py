"""Skill detection: catalog coverage, phrase patterns and the BERT path.

The real JobBERT models are not loaded here. A fake tagger stands in for them,
and a fake ``transformers`` module stands in for the Hugging Face pipeline.
"""
import sys
import types
import unittest
from unittest.mock import patch

from skillpath import extraction
from skillpath.catalog import Catalog, Skill, load_catalog
from skillpath.extraction import (
    BertSpanTagger,
    explain_level,
    extract_skills,
    get_default_tagger,
    is_useful_phrase,
    split_sentences,
)

# Skill lines in the style of a computer-science graduate's resume, with the
# hard line wraps a PDF produces. Some lines are long on purpose: they are what
# a PDF extractor returns.
# pylint: disable=line-too-long
RESUME = """SUMMARY
Hardworking software developer. Excellent programming skills in C++,
Java, and accomplished in database management systems using Microsoft SQL Server. Highly determined to
work with others in a team environment.
TECHNICAL SKILLS
Programming: Java (J2EE, EJB, JQuery); C; C++; Visual Basic; PHP; Ruby; Python; SharePoint; .Net; MySQL; HTML
Source Code Control: Visual SourceSafe
Design Tools: Rational Rose, UML
Office Tools: Microsoft (MS) Word, Excel, PowerPoint, Outlook
EXPERIENCE
Software Developer
• Lead various teams in the company to find and implement a new solution.
• Create applications for migrating data between systems using C#, XML and Excel
Macros.
Software Quality Assurance Technician
• Tested new software releases for the kiosk
• Designed and executed test procedures, reported incidents, and worked with Rational
software
• Organized and led meetings of project leaders and developers
"""
# pylint: enable=line-too-long


class FakeTagger:  # pylint: disable=too-few-public-methods
    """Returns fixed (span, score) pairs for sentences containing a trigger word."""

    name = "fake-jobbert"

    def __init__(self, spans):
        self.spans = spans  # {trigger substring: [(span, score), ...]}
        self.seen = []

    def tag(self, sentences):
        """Return the configured spans for every sentence that contains a trigger."""
        self.seen = list(sentences)
        return [
            [pair for trigger, pairs in self.spans.items() if trigger in s for pair in pairs]
            for s in sentences
        ]


def found(result):
    """Skills from an extract_skills() result, keyed by skill id."""
    return {s["skillId"]: s for s in result["skills"]}


class CatalogDetectionTests(unittest.TestCase):
    """Skills found by the catalog's aliases and phrase patterns alone."""
    def setUp(self):
        """Load the real catalog."""
        self.catalog = load_catalog()

    def test_resume_skills_are_found_without_the_model(self):
        """Every skill named in the sample resume is found without BERT."""
        skills = found(extract_skills(RESUME, self.catalog))
        expected = {
            "java", "c-cpp", "csharp-dotnet", "php", "ruby", "python", "visual-basic",
            "sql", "html-css", "javascript", "git", "software-design", "software-testing",
            "apis", "excel", "microsoft-365", "leadership", "teamwork",
        }
        self.assertEqual(expected - set(skills), set())

    def test_described_skills_come_from_patterns(self):
        """Skills described in words ("led meetings") come from phrase patterns."""
        skills = found(extract_skills(RESUME, self.catalog))
        self.assertIn("pattern", skills["leadership"]["sources"])
        self.assertIn("pattern", skills["software-testing"]["sources"])

    def test_similar_names_are_not_confused(self):
        """JavaScript is not read as Java, and a bare "rest" is not REST APIs."""
        text = "Built pages in JavaScript. Fixed the rest of the bugs."
        skills = found(extract_skills(text, self.catalog))
        self.assertIn("javascript", skills)
        self.assertNotIn("java", skills)
        self.assertNotIn("apis", skills)  # "rest" alone is not REST

    def test_skill_name_is_not_read_as_a_wording_cue(self):
        """The "Basic" in Visual Basic is part of the name, not beginner wording."""
        level, reasons = explain_level([("Visual Basic;", "Visual Basic")])
        self.assertEqual(level, 2)
        self.assertFalse(any("wording" in r for r in reasons))
        _, reasons = explain_level([("Basic knowledge of Visual Basic.", "Visual Basic")])
        self.assertTrue(any("Beginner wording" in r for r in reasons))

    def test_invalid_pattern_is_rejected(self):
        """A skill with a broken regex pattern makes the catalog fail to build."""
        bad = Skill("x", "X", "c", (), (), 10, patterns=("(unclosed",))
        with self.assertRaises(ValueError):
            Catalog({"c": "C"}, {"x": bad}, {}, [])


class SentenceTests(unittest.TestCase):
    """Splitting resume text into sentences and bullet points."""
    def test_wrapped_lines_are_rejoined(self):
        """Lines a PDF wrapped mid-sentence are joined back into one sentence."""
        pieces = split_sentences(RESUME)
        self.assertIn(
            "Excellent programming skills in C++, Java, and accomplished in database "
            "management systems using Microsoft SQL Server.",
            pieces,
        )
        self.assertTrue(any(p.endswith("worked with Rational software") for p in pieces))

    def test_bullets_and_headings_stay_separate(self):
        """Bullets and section headings are kept as their own pieces."""
        pieces = split_sentences(RESUME)
        self.assertIn("Tested new software releases for the kiosk", pieces)
        self.assertIn("TECHNICAL SKILLS", pieces)


class BertPathTests(unittest.TestCase):
    """Skill detection with a (fake) BERT tagger added to the catalog matcher."""
    def setUp(self):
        """Load the real catalog."""
        self.catalog = load_catalog()

    def test_model_spans_are_mapped_filtered_and_reported(self):
        """Model spans map to catalog skills; junk is dropped; unknown phrases are reported."""
        tagger = FakeTagger({
            "SQL Server": [("SQL Server", 0.95)],                    # agrees with the catalog
            "migrating data": [("migrating data between systems", 0.9)],  # not in the catalog
            "Hardworking": [("experience", 0.9), ("software developer", 0.3)],  # junk, low score
            "Design Tools": [("Pyhton scripting", 0.8)],               # typo: no catalog match
        })
        result = extract_skills(RESUME, self.catalog, tagger)
        skills = found(result)
        self.assertEqual(result["model"], "fake-jobbert")
        self.assertEqual(skills["sql"]["sources"], ["bert", "taxonomy"])
        self.assertGreater(skills["sql"]["confidence"], 0.9)  # agreement bonus
        unmapped = {u["text"] for u in result["unmapped"]}
        self.assertIn("migrating data between systems", unmapped)
        self.assertNotIn("experience", unmapped)
        self.assertNotIn("software developer", unmapped)
        self.assertTrue(tagger.seen)  # the model saw whole, rejoined sentences
        self.assertTrue(any("C++, Java, and accomplished" in s for s in tagger.seen))

    def test_model_finds_a_skill_the_aliases_miss(self):
        """A phrase the model tags can add a skill the alias list doesn't know."""
        text = "Did statistical work for the finance group."
        self.assertNotIn("statistics", found(extract_skills(text, self.catalog)))
        tagger = FakeTagger({"statistical": [("regression analysis", 0.9)]})
        skills = found(extract_skills(text, self.catalog, tagger))
        self.assertEqual(skills["statistics"]["sources"], ["bert"])

    def test_model_failure_falls_back_to_catalog(self):
        """If the tagger raises, the catalog matcher's results are still returned."""
        class Broken:  # pylint: disable=too-few-public-methods
            """A tagger that always fails."""
            name = "broken"

            def tag(self, sentences):  # pylint: disable=unused-argument
                """Fail the way an out-of-memory model would."""
                raise RuntimeError("out of memory")

        skills = found(extract_skills(RESUME, self.catalog, Broken()))
        self.assertIn("java", skills)

    def test_useful_phrase_filter(self):
        """Generic words, numbers and very long phrases are not reported as skills."""
        for good in ("data migration", "Kubernetes", "C++ templates"):
            self.assertTrue(is_useful_phrase(good), good)
        for bad in ("experience", "the team", "12", "a", "strong skills", "x " * 40):
            self.assertFalse(is_useful_phrase(bad), bad)


class FakePipeline:  # pylint: disable=too-few-public-methods
    """Mimics transformers' token-classification pipeline with aggregation 'none'."""

    def __init__(self, word):
        self.word = word

    def __call__(self, sentences, batch_size=16):  # pylint: disable=unused-argument
        """Tag ``self.word`` as one B token wherever it appears."""
        out = []
        for s in sentences:
            i = s.find(self.word)
            token = {
                "entity": "B",
                "score": 0.9,
                "word": self.word.lower(),
                "start": i,
                "end": i + len(self.word),
            }
            out.append([token] if i >= 0 else [])
        return out


def fake_transformers(fail=()):
    """A stand-in ``transformers`` module whose pipeline() returns FakePipeline.

    Models named in ``fail`` raise OSError, as a failed download would.
    """
    module = types.ModuleType("transformers")

    def pipeline(task, model, aggregation_strategy, device):
        assert task == "token-classification" and aggregation_strategy == "none" and device == -1
        if model in fail:
            raise OSError(f"cannot download {model}")
        return FakePipeline("Python" if "knowledge" in model else "mentoring")

    module.pipeline = pipeline
    return module


# These tests reset the module's private tagger cache on purpose.
# pylint: disable=protected-access
class TaggerLoadingTests(unittest.TestCase):
    """Loading the JobBERT wrapper and the retry-after-failure behaviour."""
    def setUp(self):
        """Remember and clear the module's cached tagger."""
        self._saved = dict(extraction._tagger_state)
        extraction._tagger_state.update(tagger=None, failed_at=None)

    def tearDown(self):
        """Restore the module's cached tagger."""
        extraction._tagger_state.update(self._saved)

    def test_wrapper_runs_both_models(self):
        """Both models run and their spans are merged."""
        with patch.dict(sys.modules, {"transformers": fake_transformers()}):
            tagger = BertSpanTagger()
        self.assertEqual(tagger.name, "jobbert_skill_extraction+jobbert_knowledge_extraction")
        self.assertEqual(tagger.tag([]), [])
        spans = tagger.tag(["Python and mentoring juniors."])
        self.assertEqual({s for s, _ in spans[0]}, {"Python", "mentoring"})

    def test_one_model_failing_keeps_the_other(self):
        """If one model can't load, the other is still used."""
        fake = fake_transformers(fail={"jjzha/jobbert_skill_extraction"})
        with patch.dict(sys.modules, {"transformers": fake}):
            tagger = BertSpanTagger()
        self.assertEqual(tagger.name, "jobbert_knowledge_extraction")
        self.assertEqual(tagger.tag(["Python."])[0][0][0], "Python")

    def test_switched_off_by_environment(self):
        """SKILLPATH_NER=off means no tagger at all."""
        with patch.dict("os.environ", {"SKILLPATH_NER": "off"}):
            self.assertIsNone(get_default_tagger())

    def test_failed_load_is_retried_after_the_wait_not_before(self):
        """A failed load is retried only after TAGGER_RETRY_SECONDS, then reused."""
        calls = []

        def loader(models):
            calls.append(models)
            if len(calls) == 1:
                raise ImportError("No module named 'transformers'")
            return FakeTagger({})

        clock = [1000.0]
        with patch.dict("os.environ", {"SKILLPATH_NER": "bert"}), \
                patch.object(extraction, "BertSpanTagger", loader), \
                patch.object(extraction.time, "monotonic", lambda: clock[0]):
            self.assertIsNone(get_default_tagger())          # first load fails
            clock[0] += 10
            self.assertIsNone(get_default_tagger())          # still waiting: no retry
            self.assertEqual(len(calls), 1)
            clock[0] += extraction.TAGGER_RETRY_SECONDS
            tagger = get_default_tagger()                    # retried, succeeds
            self.assertIsNotNone(tagger)
            self.assertIs(get_default_tagger(), tagger)      # and is reused
            self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
