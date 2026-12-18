"""仅使用临时目录、自制 PDF 和模拟的 OCR 返回值。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from src import book_import as importer
from src import study
from src.practice import make_quiz


def make_pdf(*texts, toc=()):
    with pymupdf.open() as doc:
        for text in texts:
            page = doc.new_page()
            if text:
                page.insert_text((60, 60), text)
        if toc:
            doc.set_toc(toc)
        return doc.tobytes()


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        paths = {name: self.root / name for name in ("BOOKS_DIR", "PROCESSED_DIR", "TEMP_DIR")}
        for path in paths.values():
            path.mkdir()
        dirs = patch.multiple(importer, **paths)
        dirs.start()
        self.addCleanup(dirs.stop)
        mineru = patch.object(importer, "_LockedMinerUParser")
        self.mineru = mineru.start()
        self.addCleanup(mineru.stop)

    def chunks(self, book):
        path = importer.PROCESSED_DIR / book / "chunks.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_two_books_survive_reload_and_stay_separate(self):
        with patch.multiple(study, BOOKS_DIR=importer.BOOKS_DIR,
                            PROCESSED_DIR=importer.PROCESSED_DIR):
            a = importer.import_pdf(make_pdf("Oranges and apples grow on trees."), "甲")
            b = importer.import_pdf(make_pdf("Stars produce heat and light."), "乙")
            books = study.library()
            self.assertEqual(set(books), {a,b})
            self.assertEqual(books[b].ask("oranges")["sources"], [])
            self.assertEqual(books[a].ask("oranges")["sources"][0]["book_name"], "甲")
            self.assertFalse(books[b].indexed)
            self.assertEqual(books[b].ask("整理复习提纲",next(iter(books[b].chapters)))["mode"],"outline")
            self.mineru.assert_not_called()

    def test_other_subject_quiz(self):
        values = [
            "气温是指用温度计测得的空气冷热程度的物理量。",
            "气压是指单位面积上承受的大气柱所施加的压力。",
            "蒸发是指液体表面的分子脱离液面而变成气体的过程。",
            "凝结是指水蒸气在一定条件下转变为液态水的过程。",
        ]
        rows = [dict(chunk_id=i, content=s) for i,s in enumerate(values)]
        questions = make_quiz(rows)
        self.assertEqual(len(questions),4)
        for q in questions:
            answer = q["choices"][q["correct"]]
            self.assertEqual(q["prompt"].replace("____",answer),values[q["chunk_id"]])
        self.assertEqual(make_quiz(rows[:2]),[])

    def test_bookmarks_page_offset_and_duplicate(self):
        data = make_pdf("cover", "Target page content " * 2, "Other page",
                        toc=[[1, "First", 2], [1, "Second", 3]])
        book = importer.import_pdf(data, "教材", first_page=2)
        a, b = self.chunks(book)
        self.assertEqual((a["book_name"], a["book_page_start"], a["pdf_page_end"]), ("教材", 1, 2))
        self.assertEqual((a["chapter"], b["chapter"]), ("First", "Second"))
        self.assertNotIn("cover", a["content"])
        self.assertEqual((importer.BOOKS_DIR / a["source_file"]).read_bytes(), data)
        self.assertEqual(importer.import_pdf(data, "重传", use_mineru=True), book)
        self.assertEqual(self.chunks(book)[0]["book_name"], "教材")
        self.mineru.assert_not_called()

    def test_fallback_and_filename(self):
        data = make_pdf(*["Ordinary text"] * 21)
        book = importer.import_pdf(data, "../任意书名")
        chunks = self.chunks(book)
        self.assertEqual(len(chunks), 21)
        self.assertNotEqual(chunks[0]["chapter"], chunks[-1]["chapter"])
        self.assertEqual(chunks[-1]["book_page_end"], 21)
        self.assertEqual(chunks[0]["source_file"], book + ".pdf")
        self.assertEqual(len({x["chunk_id"] for x in chunks}), 21)

    def test_invalid_pdf_and_no_implicit_upload(self):
        for data, first, ocr in [(b"invalid", 1, False), (make_pdf("hello"), 2, False),
                                 (make_pdf(""), 1, False), (make_pdf(""), 1, "false")]:
            with self.assertRaises(ValueError):
                importer.import_pdf(data, "测试", first, ocr)
        self.mineru.assert_not_called()
        for directory in (importer.BOOKS_DIR, importer.PROCESSED_DIR, importer.TEMP_DIR):
            self.assertFalse(list(directory.iterdir()))

    def test_explicit_ocr(self):
        blocks = [
            {"type": "header", "text": "旧页眉", "pdf_page": 2},
            {"type": "text", "text": "第一章 起点\n教材的第一段文字。", "pdf_page": 2},
            {"type": "table", "table_body": "<table><tr><td>原材料</td></tr></table>", "pdf_page": 3},
        ]
        (self.root / "content_list.json").write_text(json.dumps(blocks), encoding="utf-8")
        self.mineru.return_value.parse_book.return_value = self.root
        book = importer.import_pdf(make_pdf("", "", ""), "扫描件", 2, True)
        a, b = self.chunks(book)
        self.assertEqual(a["chapter"], "第一章 起点")
        self.assertNotIn("旧页眉", a["content"])
        self.assertIn("原材料", b["content"])
        self.assertEqual(b["book_page_start"], 2)
        self.mineru.return_value.parse_book.assert_called_once()

    def test_failed_ocr_never_publishes_pdf(self):
        self.mineru.return_value.parse_book.side_effect = RuntimeError("sensitive")
        with self.assertRaisesRegex(ValueError, "MinerU 解析失败") as failure:
            importer.import_pdf(make_pdf(""), "扫描", use_mineru=True)
        self.assertNotIn("sensitive", str(failure.exception))
        self.assertFalse(list(importer.BOOKS_DIR.iterdir()))
        self.assertFalse(list(importer.PROCESSED_DIR.iterdir()))


if __name__ == "__main__":
    unittest.main()
