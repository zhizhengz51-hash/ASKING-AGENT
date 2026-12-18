
import re
import json
from collections import Counter
from html.parser import HTMLParser

from src.config import ROOT_DIR, PROCESSED_DIR
from src.mineru_parser import load_json, save_json


# =====================================
# 1. 基础配置
# =====================================

CONFIG_PATH = ROOT_DIR / "configs" / "book_configs.json"

EXCLUDED_TYPES = {
    "header",
    "footer",
    "page_number"
}

SECTION_PATTERN = re.compile(
    r"^(\d+(?:\s*[.．]\s*\d+){1,2})\s*(\S.*)$"
)

LIST_PATTERN = re.compile(
    r"^(?:\d+[.、)）]|[（(]\d+[）)]|[一二三四五六七八九十]+、|[A-D][.．、])"
)

SPECIAL_HEADINGS = {
    "学习目标": "learning_objective",
    "导入案例": "case",
    "习题": "exercise",
    "延展阅读": "extended_reading",
    "拓展阅读": "extended_reading",
    "参考答案": "answer"
}


# =====================================
# 2. HTML表格转换工具
# =====================================

class TableTextParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):

        if tag == "tr":
            self.parts.append("\n")

        elif tag in ("td", "th"):
            self.parts.append(" | ")

        elif tag == "br":
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)

    def get_text(self):

        lines = "".join(self.parts).splitlines()

        return "\n".join(
            line.strip(" |")
            for line in lines
            if line.strip(" |")
        )


def table_to_text(html):

    parser = TableTextParser()
    parser.feed(html)

    return parser.get_text()


# =====================================
# 3. 文本基础清洗
# =====================================

def clean_text(text):

    if not isinstance(text, str):
        return ""

    text = text.replace("\u200b", "")
    text = text.replace("\ufeff", "")
    text = text.replace("\u3000", " ")

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def join_fields(*fields):

    result = []

    for field in fields:

        if isinstance(field, list):
            result.extend(
                clean_text(item)
                for item in field
                if isinstance(item, str)
            )

        elif isinstance(field, str):
            result.append(clean_text(field))

    return "\n".join(
        item for item in result if item
    )


# =====================================
# 4. 教材区域识别
# =====================================

def get_region(page, config):

    ranges = [
        ("toc", "toc_start", "toc_end"),
        ("body", "body_start", "body_end"),
        ("appendix", "appendix_start", "appendix_end"),
        ("reference", "reference_start", "reference_end")
    ]

    for region, start, end in ranges:

        if config[start] <= page <= config[end]:
            return region

    return "excluded"


# =====================================
# 5. 根据页码确定所属章节
# =====================================

def find_chapter(page, config):

    chapters = sorted(
        config["chapters"],
        key=lambda item: item["pdf_page"]
    )

    current = None

    for chapter in chapters:

        if page >= chapter["pdf_page"]:
            current = chapter
        else:
            break

    return current


# =====================================
# 6. 提取教材目录
# =====================================

def extract_toc(blocks, config):

    entries = []
    seen = set()

    pattern = re.compile(
        r"^(.+?)\s*[.…·]{2,}\s*(\d+)\s*$"
    )

    pending = ""

    for block in blocks:

        page = block["pdf_page"]

        if get_region(page, config) != "toc":
            continue

        if block["type"] != "text":
            continue

        for line in block.get("text", "").splitlines():

            line = clean_text(line)

            if not line or line == "目录":
                continue

            if pending:
                line = pending + line
                pending = ""

            match = pattern.match(line)

            if not match:

                if SECTION_PATTERN.match(line):
                    pending = line

                continue

            title = match.group(1).strip()
            book_page = int(match.group(2))

            key = (title, book_page)

            if key in seen:
                continue

            seen.add(key)

            entries.append({
                "title": title,
                "book_page": book_page,
                "pdf_page": (
                    book_page + config["page_offset"]
                )
            })

    return entries


# =====================================
# 7. 构建章节导航结构
# =====================================

def build_chapter_tree(toc, config):

    tree = []

    for chapter in config["chapters"]:

        number = chapter["number"]

        node = {
            "number": number,
            "title": chapter["title"],
            "pdf_page": chapter["pdf_page"],
            "book_page": (
                chapter["pdf_page"]
                - config["page_offset"]
            ),
            "sections": []
        }

        sections = {}

        for entry in toc:

            match = SECTION_PATTERN.match(
                entry["title"]
            )

            if not match:
                continue

            code = re.sub(
                r"\s+", "", match.group(1)
            ).replace("．", ".")

            parts = code.split(".")

            if int(parts[0]) != number:
                continue

            item = {
                "code": code,
                "title": match.group(2),
                "pdf_page": entry["pdf_page"],
                "book_page": entry["book_page"]
            }

            if len(parts) == 2:

                item["subsections"] = []
                sections[code] = item

                node["sections"].append(item)

            elif len(parts) == 3:

                parent = ".".join(parts[:2])

                if parent in sections:

                    sections[parent][
                        "subsections"
                    ].append(item)

        tree.append(node)

    return tree


# =====================================
# 8. 内容转换
# =====================================

def convert_content(block):

    kind = block["type"]

    if kind == "table":

        return join_fields(
            block.get("table_caption", []),
            table_to_text(
                block.get("table_body", "")
            ),
            block.get("table_footnote", [])
        )

    if kind == "image":

        return join_fields(
            block.get("image_caption", []),
            block.get("content", ""),
            block.get("image_footnote", [])
        )

    if kind == "equation":

        return block.get("text", "").strip()

    return clean_text(block.get("text", ""))


# =====================================
# 9. 判断是否为跨页续接段落
# =====================================

def can_merge(previous, current):

    if previous["block_type"] != "text":
        return False

    if current["block_type"] != "text":
        return False

    if previous["is_heading"] or current["is_heading"]:
        return False

    if previous["content_type"] != "body":
        return False

    if current["content_type"] != "body":
        return False

    if previous["pdf_page_end"] + 1 != current["pdf_page_start"]:
        return False

    for key in [
        "chapter",
        "section",
        "subsection",
        "topic"
    ]:

        if previous[key] != current[key]:
            return False

    left = previous["content"].rstrip()
    right = current["content"].lstrip()

    if not left or not right:
        return False

    if left.endswith(tuple("。！？；.!?;：:")):
        return False

    if LIST_PATTERN.match(right):
        return False

    if len(left) < 30:
        return False

    return True


# =====================================
# 10. 核心清洗程序
# =====================================

class TextProcessor:

    def __init__(self):

        self.configs = load_json(CONFIG_PATH)

    def process_book(self, book_dir):

        metadata = load_json(
            book_dir / "metadata.json"
        )

        blocks = load_json(
            book_dir / "content_list.json"
        )

        book_id = metadata["book_id"]

        if book_id not in self.configs:

            raise ValueError(
                f"教材尚未配置：{book_id}"
            )

        config = self.configs[book_id]

        if metadata.get("status") != "completed":

            raise ValueError("教材尚未完成解析")

        output_dir = PROCESSED_DIR / book_id

        output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        print(f"\n正在处理：{config['book_name']}")

        toc = extract_toc(blocks, config)

        chapter_tree = build_chapter_tree(
            toc, config
        )

        cleaned = []
        excluded = []

        chapter = ""
        section = ""
        subsection = ""
        topic = ""
        content_type = "body"

        current_region = None

        merge_count = 0

        for index, block in enumerate(blocks):

            page = block["pdf_page"]
            kind = block["type"]

            region = get_region(page, config)

            # 保留被过滤的数据，便于复查
            if (
                kind in EXCLUDED_TYPES
                or region in {
                    "excluded", "toc", "reference"
                }
            ):

                excluded.append({
                    "source_index": index,
                    "reason": (
                        kind
                        if kind in EXCLUDED_TYPES
                        else region
                    ),
                    "raw": block
                })

                continue

            content = convert_content(block)

            # 图片即使没有图注也保留
            if not content and kind != "image":

                excluded.append({
                    "source_index": index,
                    "reason": "empty_content",
                    "raw": block
                })

                continue

            if region != current_region:

                chapter = ""
                section = ""
                subsection = ""
                topic = ""

                content_type = (
                    "appendix"
                    if region == "appendix"
                    else "body"
                )

                current_region = region

            # 根据教材配置恢复章节
            if region == "body":

                chapter_info = find_chapter(
                    page, config
                )

                if chapter_info:

                    new_chapter = (
                        f"第{chapter_info['number']}章 "
                        f"{chapter_info['title']}"
                    )

                    if new_chapter != chapter:

                        chapter = new_chapter
                        section = ""
                        subsection = ""
                        topic = ""
                        content_type = "body"

            is_heading = (
                kind == "text"
                and bool(block.get("text_level"))
            )

            # 标题层级识别
            if is_heading:

                normalized = re.sub(
                    r"\s+", "", content
                )

                # 跳过重复的章标题
                if region == "body" and chapter_info:

                    number = chapter_info["number"]
                    title = chapter_info["title"]

                    chapter_names = {
                        f"第{number}章",
                        re.sub(r"\s+", "", title),
                        re.sub(
                            r"\s+", "", chapter
                        )
                    }

                    if normalized in chapter_names:

                        excluded.append({
                            "source_index": index,
                            "reason": "chapter_heading",
                            "raw": block
                        })

                        continue

                # 附录标题
                if (
                    region == "appendix"
                    and re.match(
                        r"^附录\s*[A-Z]", content
                    )
                ):

                    chapter = content
                    section = ""
                    subsection = ""
                    topic = ""

                elif normalized in SPECIAL_HEADINGS:

                    content_type = SPECIAL_HEADINGS[
                        normalized
                    ]

                    section = ""
                    subsection = ""
                    topic = content

                else:

                    match = SECTION_PATTERN.match(
                        content
                    )

                    if match and region == "body":

                        code = re.sub(
                            r"\s+", "", match.group(1)
                        ).replace("．", ".")

                        parts = code.split(".")

                        valid_chapter = (
                            chapter_info
                            and int(parts[0])
                            == chapter_info["number"]
                        )

                        if valid_chapter:

                            if len(parts) == 2:

                                section = content
                                subsection = ""

                            elif len(parts) == 3:

                                subsection = content

                            topic = ""
                            content_type = "body"

                        else:

                            topic = content

                    elif re.match(
                        r"^[【\[]案例", content
                    ):

                        topic = content
                        content_type = "case"

                    else:

                        topic = content

            # 生成结构化知识记录
            record = {
                "block_id": (
                    f"{book_id}_{index:06d}"
                ),
                "book_id": book_id,
                "book_name": config["book_name"],
                "course_name": config["course_name"],
                "edition": config["edition"],
                "source_file": metadata["source_file"],
                "region": region,
                "chapter": chapter,
                "section": section,
                "subsection": subsection,
                "topic": topic,
                "block_type": kind,
                "content_type": content_type,
                "is_heading": is_heading,
                "pdf_page_start": page,
                "pdf_page_end": page,
                "book_page_start": (
                    page - config["page_offset"]
                ),
                "book_page_end": (
                    page - config["page_offset"]
                ),
                "content": content,
                "source_indices": [index]
            }

            # 保留图片及表格原始信息
            if block.get("img_path"):

                record["img_path"] = block["img_path"]

            if kind == "table":

                record["table_html"] = block.get(
                    "table_body", ""
                )

            if kind == "equation":

                record["text_format"] = block.get(
                    "text_format", "latex"
                )

            # 尝试合并跨页续接段落
            if cleaned and can_merge(
                cleaned[-1], record
            ):

                previous = cleaned[-1]

                previous["content"] += record["content"]

                previous["pdf_page_end"] = page

                previous["book_page_end"] = (
                    record["book_page_end"]
                )

                previous["source_indices"].extend(
                    record["source_indices"]
                )

                merge_count += 1

            else:

                cleaned.append(record)

        # =================================
        # 11. 保存处理结果
        # =================================

        save_json(
            cleaned,
            output_dir / "cleaned_blocks.json"
        )

        save_json(
            chapter_tree,
            output_dir / "chapter_tree.json"
        )

        save_json(
            toc,
            output_dir / "toc.json"
        )

        save_json(
            excluded,
            output_dir / "excluded_blocks.json"
        )

        # =================================
        # 12. 生成统计报告
        # =================================

        report = {
            "book_id": book_id,
            "book_name": config["book_name"],
            "original_blocks": len(blocks),
            "cleaned_blocks": len(cleaned),
            "excluded_blocks": len(excluded),
            "merged_blocks": merge_count,
            "chapter_count": len(chapter_tree),
            "toc_entries": len(toc),
            "block_types": dict(Counter(
                item["block_type"]
                for item in cleaned
            )),
            "content_types": dict(Counter(
                item["content_type"]
                for item in cleaned
            )),
            "chapter_distribution": dict(Counter(
                item["chapter"]
                for item in cleaned
            )),
            "excluded_reasons": dict(Counter(
                item["reason"]
                for item in excluded
            )),
            "total_characters": sum(
                len(item["content"])
                for item in cleaned
            ),
            "block_accounting_ok": (
                len(blocks)
                == len(cleaned)
                + len(excluded)
                + merge_count
            )
        }

        save_json(
            report,
            output_dir / "processing_report.json"
        )

        print(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2
            )
        )

        print("\n教材数据清洗完成！")
        print(f"输出目录：{output_dir}")

        return output_dir
