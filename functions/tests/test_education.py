"""Tests for degree detection and education extraction (skillpath/education.py)."""

import unittest

from skillpath.education import detect_education, extract_education


class DetectEducationTests(unittest.TestCase):
    """detect_education() finds real degrees and ignores look-alike words."""
    def test_bachelor_of_science_with_microsoft_products(self):
        """"MS" in a software list is not read as a Master's degree."""
        text = (
            "Databases: Oracle, SQL Server, MS Access\n"
            "Office Tools: Microsoft (MS) Word, Excel\n"
            "Bachelor of Science in Computer Science, August 2016"
        )
        self.assertEqual(detect_education(text), ["Bachelor's Degree"])

    def test_degree_names_and_abbreviations(self):
        """Full names and common abbreviations map to the right degree level."""
        cases = {
            "Master of Business Administration": ["Master's Degree"],
            "MBA, Rice University": ["Master's Degree"],
            "M.S. in Statistics": ["Master's Degree"],
            "MS in Data Science": ["Master's Degree"],
            "Master's degree and a bachelor's degree": ["Master's Degree", "Bachelor's Degree"],
            "B.A., English": ["Bachelor's Degree"],
            "BS in Biology": ["Bachelor's Degree"],
            "BSc Computer Science": ["Bachelor's Degree"],
            "Ph.D. in Physics": ["Doctorate"],
            "PhD candidate": ["Doctorate"],
            "Associate of Applied Science": ["Associate Degree"],
            "Associate's degree in Nursing": ["Associate Degree"],
            "A.A.S., Welding": ["Associate Degree"],
        }
        for text, expected in cases.items():
            self.assertEqual(detect_education(text), expected, text)

    def test_ordinary_words_are_not_degrees(self):
        """Job titles, place names and product names are not degrees."""
        for text in (
            "Worked as a Sales Associate in Houston, TX.",
            "MS Office, MS Teams and MS Project.",
            "Boston, MA. Served as team lead.",
            "Ba Le Bakery, shift lead. AA batteries stocked.",
            "Member of Toastmasters.",
            "Scrum master for two teams.",
        ):
            self.assertEqual(detect_education(text), [], text)


def test_expected_bachelors():
    """Verify extraction of a bachelor's degree with an expected graduation date."""
    text = (
        "Bachelor of Science in Computer Science, "
        "University of Maryland, Expected December 2026"
    )
    records = extract_education(text)

    assert len(records) == 1
    assert records[0]["degree_level"] == "bachelor"
    assert records[0]["field"] == "Computer Science"
    assert records[0]["graduation_status"] == "expected"
    assert records[0]["graduation_date"] == "December 2026"


def test_masters_degree():
    """Verify extraction of a master's degree with a graduation year."""
    text = "Master of Science in Data Analytics, 2022"
    records = extract_education(text)

    assert len(records) == 1
    assert records[0]["degree_level"] == "master"
    assert records[0]["field"] == "Data Analytics"
    assert records[0]["graduation_date"] == "2022"
    assert records[0]["graduation_status"] == "unknown"


def test_no_degree():
    """Verify text without education credentials returns an empty list."""
    text = "Experienced with Python, SQL, and project management."
    assert not extract_education(text)


def test_multiple_degrees():
    """Verify extraction of multiple degrees from separate lines."""
    text = (
        "Bachelor of Science in Computer Science, 2020\n"
        "Master of Science in Cybersecurity, Expected 2027"
    )
    records = extract_education(text)

    assert len(records) == 2
    assert records[0]["degree_level"] == "bachelor"
    assert records[1]["degree_level"] == "master"
    assert records[1]["graduation_status"] == "expected"


def test_multiline_education():
    """Verify extraction of a multiline education block with institution and date."""
    resume = """
EDUCATION
University of Maryland Global Campus
Bachelor of Science in Computer Science
Expected December 2026

TECHNICAL SKILLS
Python, Java, SQL
"""
    records = extract_education(resume)

    assert len(records) == 1
    assert records[0]["degree_level"] == "bachelor"
    assert records[0]["field"] == "Computer Science"
    assert records[0]["institution"] == "University of Maryland Global Campus"
    assert records[0]["graduation_status"] == "expected"
    assert records[0]["graduation_date"] == "December 2026"


def test_two_degrees_without_blank_lines():
    """Verify consecutive degree entries without blank lines are parsed separately."""
    resume = """
EDUCATION
University of Maryland
Bachelor of Science in Computer Science
Graduated May 2020
University of Baltimore
Master of Science in Data Analytics
Expected December 2027

EXPERIENCE
Software Developer
"""
    records = extract_education(resume)

    assert len(records) == 2

    assert records[0]["institution"] == "University of Maryland"
    assert records[0]["field"] == "Computer Science"
    assert records[0]["graduation_date"] == "May 2020"
    assert records[0]["graduation_status"] == "completed"

    assert records[1]["institution"] == "University of Baltimore"
    assert records[1]["field"] == "Data Analytics"
    assert records[1]["graduation_date"] == "December 2027"
    assert records[1]["graduation_status"] == "expected"


def test_microsoft_products_are_not_degrees():
    """Verify MS product names in skills sections are not mistaken for MS degrees."""
    resume = """
TECHNICAL SKILLS
Databases: MS Access, SQL Server
Office Tools: MS Word, MS Excel, PowerPoint

EDUCATION
University of Houston-Downtown
Bachelor of Science in Computer Science, August 2016
"""

    records = extract_education(resume)

    assert len(records) == 1
    assert records[0]["degree_level"] == "bachelor"
    assert records[0]["field"] == "Computer Science"
    assert records[0]["graduation_date"] == "August 2016"


def test_ignore_degrees_outside_education():
    """Verify degree mentions in summary or experience sections are ignored."""
    resume = """
PROFESSIONAL SUMMARY
Mentored employees pursuing master's degrees.

EXPERIENCE
Managed a team of software developers.

EDUCATION
Bachelor of Science in Computer Science
University of Maryland
"""

    records = extract_education(resume)

    assert len(records) == 1
    assert records[0]["degree_level"] == "bachelor"
    assert records[0]["field"] == "Computer Science"
    assert records[0]["institution"] == "University of Maryland"


def test_university_and_expected_date_before_degree():
    """Verify institution and expected graduation on the same line are parsed."""
    resume = """
EDUCATION
UNIVERSITY OF MARYLAND GLOBAL CAMPUS    Expected Graduation: Dec 2026
Bachelor of Science in Computer Science
Relevant Coursework: Data Structures and Algorithms

TECHNICAL SKILLS
Python, Java, SQL
"""
    records = extract_education(resume)

    assert len(records) == 1
    assert records[0]["degree_level"] == "bachelor"
    assert records[0]["degree"] == "Bachelor of Science"
    assert records[0]["field"] == "Computer Science"
    assert records[0]["institution"] == "UNIVERSITY OF MARYLAND GLOBAL CAMPUS"
    assert records[0]["graduation_status"] == "expected"
    assert records[0]["graduation_date"] == "Dec 2026"


if __name__ == "__main__":
    unittest.main()
