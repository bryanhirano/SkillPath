"""Detecting degrees in resume text."""
import unittest

from skillpath.education import detect_education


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


if __name__ == "__main__":
    unittest.main()
