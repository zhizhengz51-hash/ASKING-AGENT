"""网页教材导入。每页独立切分，只有明确选择 MinerU 才调用云端 OCR。"""

import hashlib
import re
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, RLock

import pymupdf

from src.config import BOOKS_DIR, PROCESSED_DIR, TEMP_DIR
from src.mineru_parser import MinerUParser, get_file_hash, load_json, save_json
from src.text_processor import EXCLUDED_TYPES, clean_text, convert_content

MAX_PDF_BYTES = 200 * 1024 * 1024
_IMPORT_LOCK = Lock()
PDF_LOCK = RLock()
_CHAPTER = re.compile(r"^(?:第\s*[一二三四五六七八九十百零〇两\d]+\s*章|chapter\s+\d+\b)", re.I)


def _existing(digest):
    """兼容旧版 <文件名>_<12 位指纹>，也检查原始 PDF，防止误用同名文件。"""
    new_id = f"web_{digest[:24]}"
    candidates = [(new_id, new_id)]
    for folder in PROCESSED_DIR.glob(f"*_{digest[:12]}"):
        candidates.append((folder.name, folder.name[:-13]))
    for book_id, stem in candidates:
        source = BOOKS_DIR / f"{stem}.pdf"
        if (PROCESSED_DIR / book_id / "chunks.json").is_file() and source.is_file():
            if get_file_hash(source) == digest:
                return book_id
    return None


def _read_pdf(path, first_page, use_mineru, progress):
    try:
        doc = pymupdf.open(path)
    except Exception:
        raise ValueError("无法打开 PDF，请确认文件完整。") from None
    with doc:
        if not doc.is_pdf or doc.needs_pass:
            raise ValueError("请使用未加密的 PDF。")
        total = len(doc)
        if not 1 <= first_page <= total:
            raise ValueError(f"正文起始页应在 PDF 第 1 至 {total} 页之间。")
        try:
            toc = doc.get_toc()
        except Exception:  # 部分旧扫描件的书签损坏，仍可按页导入
            toc = []
        pages = {}
        if not use_mineru:
            scanned = 0
            for number in range(first_page, total + 1):
                if number == first_page or number % 25 == 0:
                    progress(f"正在本机读取 PDF 第 {number} / {total} 页")
                page = doc[number - 1]
                content = clean_text(page.get_text("text", sort=True))
                if any(c.isalpha() for c in content):
                    pages[number] = content
                elif page.get_images():
                    scanned += 1
            if not pages or scanned > len(pages):
                raise ValueError("未提取到足够正文，可能是扫描件。可选择 MinerU 识别后重新导入。")
    return total, toc, pages


class _LockedMinerUParser(MinerUParser):
    def split_pdf(self, pdf_path, work_dir):
        # 与网页原书预览共享锁。拆分完成立即释放，网络等待不持锁。
        with PDF_LOCK:
            return super().split_pdf(pdf_path, work_dir)


def _ocr(path, first_page, total, progress):
    progress("正在使用 MinerU 识别扫描件，整本解析可能需要几分钟")
    try:
        parser = _LockedMinerUParser()
    except ValueError:
        raise ValueError("请先在 .env 中配置 MINERU_API_TOKEN 并重启。") from None
    try:
        parsed = parser.parse_book(path)
        lines = defaultdict(list)
        for block in load_json(parsed / "content_list.json"):
            number = block["pdf_page"]
            if first_page <= number <= total and block["type"] not in EXCLUDED_TYPES:
                content = convert_content(block)
                if content:
                    lines[number].append(content)
    except Exception:
        raise ValueError("MinerU 解析失败，请检查网络、令牌和服务额度后重试。") from None
    if not lines:
        raise ValueError("MinerU 未识别到正文，请核对文件与正文起始页。")
    return {number: "\n".join(parts) for number, parts in lines.items()}


def _headings(toc, pages, first_page, total):
    bookmarks = [(level, clean_text(name), page) for level, name, page in toc
                 if first_page <= page <= total and name and "\ufffd" not in name]
    chapters = {page: name for _, name, page in bookmarks if _CHAPTER.match(name)}
    if not chapters:
        # 没有章节书签时，只检查各页开头，避开目录行和正文中的章节引用。
        seen = set()
        for page, content in sorted(pages.items()):
            for line in content.splitlines()[:4]:
                line = line.strip()
                match = _CHAPTER.match(line)
                if match and len(line) < 64 and not re.search(r"[…。！？]|\.{2,}", line):
                    number = re.sub(r"\s+", "", match.group()).lower()
                    if number not in seen:
                        chapters[page] = line
                        seen.add(number)
                    break
    if not chapters and bookmarks:
        level = min(item[0] for item in bookmarks)
        chapters = {page: name for depth, name, page in bookmarks if depth == level and name}
    return chapters


def _split(book_id, title, first_page, total, toc, pages):
    from src.text_chunker import TextChunker

    chapters = _headings(toc, pages, first_page, total)
    chapter = ""
    chunks = []
    chunker = TextChunker()
    for number in range(first_page, total + 1):
        chapter = chapters.get(number, chapter)
        if number not in pages:
            continue
        printed = number - first_page + 1
        start = (printed - 1) // 20 * 20 + 1
        end = min(start + 19, total - first_page + 1)
        block = {
            "book_id": book_id, "book_name": title, "course_name": title,
            "source_file": f"{book_id}.pdf", "region": "body",
            "block_id": f"{book_id}_{number:06d}",
            "chapter": chapter or f"第 {start}–{end} 页",
            "pdf_page_start": number, "pdf_page_end": number,
            "book_page_start": printed, "book_page_end": printed,
            "content": pages[number],
        }
        chunker.split_text_blocks([block], chunks)
    if not chunks:
        raise ValueError("未能生成教材片段，请检查 PDF。")
    return chunks


def import_pdf(pdf_bytes: bytes, title: str, first_page: int = 1,
               use_mineru: bool = False, progress=lambda message: None) -> str:
    """first_page 是教材第 1 页在 PDF 中的位置，计数从 1 开始。"""
    if not isinstance(pdf_bytes, bytes) or b"%PDF-" not in pdf_bytes[:1024]:
        raise ValueError("请选择有效的 PDF 文件。")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise ValueError("PDF 超过 200 MB，请先拆分教材。")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
        raise ValueError("请填写书名，最多 100 个字。")
    if type(first_page) is not int or type(use_mineru) is not bool:
        raise ValueError("请检查正文起始页和识别选项。")
    digest = hashlib.sha256(pdf_bytes).hexdigest()
    book_id = f"web_{digest[:24]}"
    target = PROCESSED_DIR / book_id
    pdf = BOOKS_DIR / f"{book_id}.pdf"
    with _IMPORT_LOCK:
        existing = _existing(digest)
        if existing:
            return existing
        if target.exists() or pdf.exists():
            raise ValueError("存在同名的教材文件或不完整记录，请检查后再试。")
        with TemporaryDirectory(dir=TEMP_DIR) as staging:
            path = Path(staging) / pdf.name
            path.write_bytes(pdf_bytes)
            with PDF_LOCK:
                total, toc, pages = _read_pdf(path, first_page, use_mineru, progress)
            if use_mineru:
                pages = _ocr(path, first_page, total, progress)
            progress("正在按教材页码切分正文")
            chunks = _split(book_id, title.strip(), first_page, total, toc, pages)
            folder = Path(staging) / book_id
            save_json(chunks, folder / "chunks.json")
            # 发布顺序保证扫描 chunks.json 时已有对应 PDF。硬链接遇到同名文件会失败。
            pdf.hardlink_to(path)
            try:
                folder.rename(target)
            except OSError:
                pdf.unlink()
                raise
    return book_id
