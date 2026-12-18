"""ASKING 本机网站。仅提供白名单中的页面、书籍和操作。"""
import argparse
import json
import logging
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import urlopen

import pymupdf

from src.book_import import import_pdf, MAX_PDF_BYTES, PDF_LOCK
from src.config import ROOT_DIR, DASHSCOPE_API_KEY, MINERU_API_TOKEN
from src.study import library, source
from src.practice import make_quiz

WEB = ROOT_DIR / "web"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/styles.css": ("styles.css", "text/css; charset=utf-8"),
          "/books.svg": ("books.svg", "image/svg+xml"),
          "/mark.svg": ("mark.svg", "image/svg+xml")}


def render_page(book, page):
    if not book.path.is_file():
        raise ValueError("没有找到原始 PDF。")
    with PDF_LOCK, pymupdf.open(book.path) as pdf:
        if not 1 <= page <= len(pdf):
            raise ValueError(f"页码范围为 1 至 {len(pdf)}。")
        p = pdf[page-1]
        scale = min(3, 1480 / max(p.rect.width, 1), 2200 / max(p.rect.height, 1))
        pix = p.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        return pix.tobytes("jpeg", jpg_quality=88), len(pdf)


class Server(ThreadingHTTPServer):
    def __init__(self, address):
        self.books = library()
        self.upload = threading.Lock()
        self.status = ""
        self.generation = threading.Lock()
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, data, status=200, mime=None, headers=None):
        if mime is None:
            data = json.dumps(data, ensure_ascii=False).encode()
            mime = "application/json; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for key, value in (headers or {}).items():
            self.send_header(key, str(value))
        self.end_headers()
        self.wfile.write(data)

    def get_book(self, book_id):
        book = self.server.books.get(book_id) if isinstance(book_id, str) else None
        if not book:
            raise ValueError("请先选择已导入的教材。")
        return book

    def dispatch(self):
        url = urlsplit(self.path)
        port = self.server.server_port
        host = self.headers.get("Host", "")
        if (host not in (f"127.0.0.1:{port}", f"localhost:{port}")
                or self.headers.get("Origin", "http://" + host) != "http://" + host
                or (self.headers.get("Sec-Fetch-Site") == "cross-site" and url.path != "/")):
            return self.respond({"error": "仅允许本机页面访问。"}, 403)
        if self.command == "GET":
            if url.path in STATIC:
                path, mime = STATIC[url.path]
                return self.respond((WEB / path).read_bytes(), mime=mime)
            if url.path == "/api/library":
                return self.respond(dict(app="ASKING", books=[b.info() for b in self.server.books.values()],
                                         ai=bool(DASHSCOPE_API_KEY), ocr=bool(MINERU_API_TOKEN)))
            if url.path == "/api/progress":
                return self.respond({"message": self.server.status})
            if url.path == "/api/page":
                args = parse_qs(url.query)
                book = self.get_book(args.get("book", [""])[0])
                page = args.get("page", [""])[0]
                if not page.isdecimal() or len(page) > 7:
                    raise ValueError("请输入有效的 PDF 页码。")
                image, count = render_page(book, int(page))
                return self.respond(image, mime="image/jpeg", headers={"X-Pages": count})
        elif self.headers.get("X-Asking") != "1":
            return self.respond({"error": "请求来源无效。"}, 403)
        elif url.path == "/api/import":
            return self.upload()
        elif url.path in ("/api/ask", "/api/quiz"):
            try:
                body = json.loads(self.read_body(24000))
            except (json.JSONDecodeError, UnicodeError):
                raise ValueError("请求格式不正确。") from None
            if not isinstance(body, dict):
                raise ValueError("请检查输入。")
            book = self.get_book(body.get("book"))
            chapter = body.get("chapter", "")
            if not isinstance(chapter, str):
                raise ValueError("请检查所选章节。")
            if url.path == "/api/quiz":
                questions = make_quiz(book.rows_in(chapter))
                for item in questions:
                    item["source"] = source(book.rows[book.positions[item["chunk_id"]]])
                return self.respond({"questions": questions})
            question = body.get("question", "")
            previous = body.get("previous", "")
            if (not isinstance(question, str) or not isinstance(previous, str)
                    or not 1 <= len(question.strip()) <= 1000 or len(previous) > 1000):
                raise ValueError("请输入 1–1000 字的问题。")
            if body.get("ai") is True:
                if not self.server.generation.acquire(False):
                    return self.respond({"error": "正在生成上一条回答，请稍后再试。"}, 429)
                try:
                    value = book.ask(question.strip(), chapter, True, previous)
                finally:
                    self.server.generation.release()
            else:
                value = book.ask(question.strip(), chapter, False, previous)
            return self.respond(value)
        self.respond({"error": "未找到资源。"}, 404)

    def read_body(self, limit):
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or len(length) > 10 or not 0 < int(length) <= limit:
            raise ValueError("请求过大或内容为空。")
        data = self.rfile.read(int(length))
        if len(data) != int(length):
            raise ValueError("上传中断，请重试。")
        return data

    def upload(self):
        if not self.server.upload.acquire(False):
            return self.respond({"error": "另一本教材正在导入，请稍等。"}, 409)
        try:
            self.server.status = "正在接收教材"
            title = unquote(self.headers.get("X-Title", ""))
            start = self.headers.get("X-First-Page", "1")
            if not start.isdecimal() or len(start) > 7:
                raise ValueError("请输入正确的正文起始页。")
            book_id = import_pdf(self.read_body(MAX_PDF_BYTES), title, int(start),
                                 self.headers.get("X-MinerU") == "1",
                                 lambda message: setattr(self.server, "status", message))
            duplicate = book_id in self.server.books
            self.server.books = library()
            self.get_book(book_id)
            self.respond({"id": book_id, "duplicate": duplicate})
        finally:
            self.server.status = ""
            self.server.upload.release()

    def do_GET(self):
        try:
            self.dispatch()
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass
        except ValueError as exc:
            self.respond({"error": str(exc)[:250]}, 400)
        except Exception as exc:
            logging.warning("处理失败 (%s)", type(exc).__name__)
            self.respond({"error": "处理失败，请检查文件与服务状态。"}, 500)

    do_POST = do_GET


def main():
    parser = argparse.ArgumentParser(description="ASKING 教材复习网站")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="启动后打开浏览器")
    options = parser.parse_args()
    url = f"http://127.0.0.1:{options.port}/"
    try:
        server = Server(("127.0.0.1", options.port))
    except OSError:
        try:
            with urlopen(url + "api/library", timeout=2) as response:
                if json.load(response).get("app") == "ASKING":
                    webbrowser.open(url)
                    return
        except Exception:
            pass
        parser.error("端口已占用，请用 --port 指定另一个端口。")
    print(f"ASKING 已启动  {url}  按 Ctrl+C 停止", flush=True)
    if options.open:
        webbrowser.open(url)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
