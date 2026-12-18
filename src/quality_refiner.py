
import re
from copy import deepcopy
from collections import Counter

from src.config import PROCESSED_DIR
from src.mineru_parser import load_json, save_json


HEADING_PATTERN = re.compile(
    r"^(\d+(?:\s*[.．]\s*\d+){1,2})\s+(.+)$"
)


def parse_heading(text):

    match = HEADING_PATTERN.match(text.strip())

    if not match:
        return None

    code = re.sub(
        r"\s+", "", match.group(1)
    ).replace("．", ".")

    return code, match.group(2).strip()


class QualityRefiner:

    def refine_book(self, book_dir):

        blocks = load_json(
            book_dir / "cleaned_blocks.json"
        )

        excluded = load_json(
            book_dir / "excluded_blocks.json"
        )

        tree = load_json(
            book_dir / "chapter_tree.json"
        )

        blocks = deepcopy(blocks)
        tree = deepcopy(tree)

        stats = Counter()

        # 1. 建立正文标题索引

        headings = {}

        for block in blocks:

            if block["region"] != "body":
                continue

            if not block["is_heading"]:
                continue

            result = parse_heading(
                block["content"]
            )

            if result:

                code, title = result

                chapter_number = code.split(".")[0]

                if not block["chapter"].startswith(
                    f"第{chapter_number}章 "
                ):
                    continue

                headings.setdefault(code, {
                    "code": code,
                    "title": title,
                    "pdf_page": block["pdf_page_start"],
                    "book_page": block["book_page_start"]
                })

        # 2. 利用正文修复目录

        for chapter in tree:

            number = str(chapter["number"])

            sections = {
                s["code"]: s
                for s in chapter["sections"]
            }

            for code, heading in headings.items():

                parts = code.split(".")

                if parts[0] != number:
                    continue

                if len(parts) == 2:

                    if code not in sections:

                        section = deepcopy(heading)
                        section["subsections"] = []

                        chapter["sections"].append(
                            section
                        )

                        sections[code] = section

                        stats["sections_added"] += 1

                    elif (
                        sections[code]["title"]
                        != heading["title"]
                    ):

                        sections[code]["title"] = (
                            heading["title"]
                        )

                        stats["section_titles_updated"] += 1

            for code, heading in headings.items():

                parts = code.split(".")

                if parts[0] != number:
                    continue

                if len(parts) != 3:
                    continue

                parent = ".".join(parts[:2])

                if parent not in sections:
                    continue

                children = sections[parent][
                    "subsections"
                ]

                existing = {
                    s["code"]: s for s in children
                }

                if code not in existing:

                    children.append(deepcopy(heading))

                    stats["subsections_added"] += 1

                elif existing[code]["title"] != heading["title"]:

                    existing[code]["title"] = (
                        heading["title"]
                    )

                    stats["subsection_titles_updated"] += 1

            chapter["sections"].sort(
                key=lambda s: tuple(
                    map(int, s["code"].split("."))
                )
            )

            for section in chapter["sections"]:

                section["subsections"].sort(
                    key=lambda s: tuple(
                        map(int, s["code"].split("."))
                    )
                )

        # 3. 建立目录索引

        section_map = {}

        for chapter in tree:

            for section in chapter["sections"]:

                section_map[section["code"]] = (
                    section["code"] + " " + section["title"]
                )

        # 4. 补全上级章节

        for block in blocks:

            if block["region"] != "body":
                continue

            subsection = parse_heading(
                block["subsection"]
            )

            if subsection:

                code = subsection[0]
                parent = ".".join(
                    code.split(".")[:2]
                )

                if parent in section_map:

                    correct_section = section_map[parent]

                    if block["section"] != correct_section:

                        block["section"] = correct_section

                        stats["section_metadata_fixed"] += 1

        # 5. 恢复被过滤的图片型表格

        pending_tables = []

        for item in excluded:

            raw = item["raw"]

            if raw.get("type") != "table":
                continue

            if item["reason"] != "empty_content":
                continue

            if not raw.get("img_path"):
                continue

            pending_tables.append({
                "source_index": item["source_index"],
                "pdf_page": raw["pdf_page"],
                "img_path": raw["img_path"],
                "bbox": raw.get("bbox"),
                "status": "pending_vision_ocr"
            })

            stats["image_tables_preserved"] += 1

        # 6. 标记知识分类的不确定性
        # 不直接将延展阅读全部改成正文

        for block in blocks:

            block["classification_review"] = (
                block["content_type"] in {
                    "extended_reading",
                    "case"
                }
            )

            if block["classification_review"]:

                stats["classification_review_blocks"] += 1

        # 7. 保存优化结果

        save_json(
            blocks,
            book_dir / "refined_blocks.json"
        )

        save_json(
            tree,
            book_dir / "refined_chapter_tree.json"
        )

        save_json(
            pending_tables,
            book_dir / "pending_tables.json"
        )

        report = {
            "total_blocks": len(blocks),
            "chapter_count": len(tree),
            "section_count": sum(
                len(c["sections"]) for c in tree
            ),
            "subsection_count": sum(
                len(s["subsections"])
                for c in tree
                for s in c["sections"]
            ),
            "refinement_stats": dict(stats)
        }

        save_json(
            report,
            book_dir / "refinement_report.json"
        )

        return report
