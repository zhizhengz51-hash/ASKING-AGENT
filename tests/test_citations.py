import unittest

from src.citations import check_citations, grounded, normalize_citations


class CitationTests(unittest.TestCase):
    sources = [{"content": "自2025年3月1日起，须在28 天内交20万元。"},
               {"content": "比例为2.5％，期限128天。"}]

    def test_formats(self):
        self.assertEqual(normalize_citations("[资料1–资料3]【资料 4】[资料5、6，资料7]"),
                         "".join(f"[资料{i}]" for i in range(1, 8)))
        self.assertEqual(check_citations("[资料3、1][资料0][资料3]", 2),
                         {"cited_ids": [0, 1, 3], "invalid_ids": [0, 3], "citation_ok": False})

    def test_bad_range(self):
        for bad in ("2-1", "1–999999999", "X", "9" * 5000):
            self.assertFalse(check_citations("[资料1][资料" + bad + "]", 2)["citation_ok"])

    def test_local_evidence(self):
        self.assertTrue(grounded("自2025年3月1日起，28天内交20万元，比例2.5%。[资料1、2]\n\n比例2.5%【资料2】", self.sources))
        for answer in ("", "[资料1]", "缺少引文。\n有引文。[资料1]", "28天。[资料2]",
                       "比例2.5%[资料1]\n交20万元[资料2]", "30万元[资料1]", "28日[资料1]",
                       "2025年3月2日[资料1]", "三十天[资料1]", "2.5%[资料3]"):
            self.assertFalse(grounded(answer, self.sources), answer)
        self.assertFalse(grounded("无依据。[资料1]", [{}]))
        self.assertFalse(grounded("30,000元[资料1]", [{"content": "20,000元"}]))
        self.assertTrue(grounded("20,000元[资料1]", [{"content": "20000 元"}]))
