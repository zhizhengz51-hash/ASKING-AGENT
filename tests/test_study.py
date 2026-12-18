"""运行 python -m unittest discover -s tests 。默认测试不会发送网络请求到外部服务。"""
import json
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from run_web import Server
from src import study
from src.citations import check_citations
from src.config import ROOT_DIR


def cases():
    return json.loads((ROOT_DIR / "evaluation/test_cases.json").read_text(encoding="utf-8"))


class StudyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server(("127.0.0.1", 0))
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/"
        cls.book = cls.server.books.get("课本_88b6ed09f38e")
        if cls.book is None:
            cls.server.server_close()
            raise unittest.SkipTest("原评测教材未安装")
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_15_questions(self):
        for item in cases():
            with self.subTest(q=item["id"]):
                result = self.book.ask(item["question"])
                sources = result["sources"]
                if not item["expected_chapters"]:
                    self.assertEqual((result["mode"], sources), ("empty", []))
                    continue
                self.assertTrue(check_citations(result["answer"], len(sources))["citation_ok"])
                self.assertTrue(all(study.useful(r) for r in sources))
                self.assertIn(study.chapter_no(sources[0]["chapter"]), item["expected_chapters"])
                if item["category"] == "chapter_summary":
                    self.assertEqual(result["mode"], "outline")
                    chapter = sources[0]["chapter"]
                    sections = {r["section"] for r in self.book.rows_in(chapter) if r["section"]}
                    self.assertTrue(sections)
                    self.assertTrue(sections.issubset({r["section"] for r in sources}))
                    self.assertTrue(all(r["chapter"] == chapter for r in sources))
                if "expected_page" in item:
                    self.assertEqual(sources[0]["book_page_start"],item["expected_page"])
                    self.assertTrue(all(k in sources[0]["content"] for k in item["expected_keywords"]))
                if item["id"] == "Q006":
                    self.assertIn("完整",result["notice"])

    def test_scope(self):
        chapter = self.book.info()["chapters"][1]["name"]
        sources = self.book.ask("资格预审",chapter)["sources"]
        self.assertTrue(sources)
        for row in sources:
            self.assertEqual(row["chapter"], chapter)
        for q in ("总结第七章的重点知识", "总结第一百章的重点"):
            self.assertEqual(self.book.ask(q, chapter)["mode"], "empty")
        with self.assertRaises(ValueError):
            self.book.ask("工程招标","不存在的章")

    def test_outline_pages(self):
        result = self.book.ask("帮我梳理第七章的重点知识。")
        self.assertEqual(len(result["sections"]), 6)
        self.assertEqual(len(result["sections"]), len(result["sources"]))
        topics = [t for s in result["sections"] for t in s["topics"]]
        self.assertEqual(len(topics), 32)
        for t in topics:
            self.assertEqual(t["page"] + 9, t["pdf"])
            self.assertTrue(157 <= t["pdf"] < 200)

    def test_ordinary_definition(self):
        result = self.book.ask("招标人是什么意思？")
        self.assertIn("招标人是",result["sources"][0]["content"])

    def test_ai(self):
        with patch.object(self.book,"indexed",False), patch.object(study,"DASHSCOPE_API_KEY","fake"), patch.object(study,"generate") as generate:
            generate.return_value="必须在28天内提出申请。[资料1]"
            self.assertEqual(self.book.ask("工程索赔成立的条件有哪些？",ai=True)["mode"],"local")
            generate.return_value="索赔需有实际损失。[资料1]"
            self.assertEqual(self.book.ask("工程索赔成立的条件有哪些？",ai=True)["mode"],"ai")
            generate.side_effect = RuntimeError("敏感信息")
            result = self.book.ask("什么是工程招投标？",ai=True)
            self.assertEqual(result["mode"],"local")
            self.assertNotIn("敏感信息",str(result))

    def test_http(self):
        books=json.load(urlopen(self.url+"api/library"))
        self.assertEqual(books["app"],"ASKING")
        body = json.dumps(dict(question="工程索赔成立的条件有哪些？",book=self.book.id,ai=False)).encode()
        response=json.load(urlopen(Request(self.url+"api/ask",body,{"X-Asking":"1"})))
        self.assertEqual(response["sources"][0]["pdf_page_start"],235)
        for route in ("api/ask","api/quiz"):
            with self.assertRaises(HTTPError) as cm:
                urlopen(Request(self.url+route,body,{"Origin":"http://untrusted.invalid","X-Asking":"1"}))
            self.assertEqual(cm.exception.code,403)
        for path in (".env", "../.env","src/config.py","api/page?book=../.env&page=1"):
            with self.assertRaises(HTTPError):
                urlopen(self.url+path)

    def test_quiz(self):
        for c in self.book.info()["chapters"]:
            if c["region"] != "body":
                continue
            with self.subTest(chapter=c["name"]):
                body=json.dumps(dict(book=self.book.id,chapter=c["name"])).encode()
                qs=json.load(urlopen(Request(self.url+"api/quiz",body,{"X-Asking":"1"})))["questions"]
                self.assertEqual(len(qs),5)
                for q in qs:
                    self.assertEqual(len(set(q["choices"])),4)
                    self.assertEqual(q["prompt"].count("____"),1)
                    self.assertIn(q["choices"][q["correct"]],q["source"]["content"])
                    self.assertEqual(q["source"]["chapter"], c["name"])
