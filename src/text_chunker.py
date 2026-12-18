
import hashlib
from collections import Counter
from itertools import groupby

from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.config import CHUNK_SIZE, CHUNK_OVERLAP
from src.mineru_parser import load_json, save_json


class TextChunker:

    def __init__(self):

        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            length_function=len,
            add_start_index=True,
            separators=[
                "\n\n",
                "\n",
                "。",
                "；",
                "！",
                "？",
                "，",
                " ",
                ""
            ]
        )

    # 1. 定义知识分组依据

    def group_key(self, block):

        return (
            block.get("book_id", ""),
            block.get("region", ""),
            block.get("chapter", ""),
            block.get("section", ""),
            block.get("subsection", ""),
            block.get("topic", "")
        )

    # 2. 生成唯一Chunk ID

    def generate_chunk_id(self, book_id, index, content):

        digest = hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()[:12]

        return f"{book_id}_chunk_{index:06d}_{digest}"

    # 3. 提取页码范围

    def page_range(self, blocks, prefix):

        starts = [
            b.get(f"{prefix}_page_start")
            for b in blocks
            if isinstance(
                b.get(f"{prefix}_page_start"), int
            )
        ]

        ends = [
            b.get(f"{prefix}_page_end")
            for b in blocks
            if isinstance(
                b.get(f"{prefix}_page_end"), int
            )
        ]

        return (
            min(starts) if starts else None,
            max(ends) if ends else None
        )

    # 4. 构建单个知识片段

    def build_chunk(
        self,
        content,
        blocks,
        index,
        chunk_type="text"
    ):

        first = blocks[0]

        pdf_start, pdf_end = self.page_range(
            blocks, "pdf"
        )

        book_start, book_end = self.page_range(
            blocks, "book"
        )

        content_types = sorted({
            b.get("content_type", "body")
            for b in blocks
        })

        image_paths = list(dict.fromkeys(
            b["img_path"]
            for b in blocks
            if b.get("img_path")
        ))

        source_block_ids = list(dict.fromkeys(
            b["block_id"] for b in blocks
        ))

        # 为向量检索增加章节上下文

        context_parts = [
            first.get("book_name", ""),
            first.get("chapter", ""),
            first.get("section", ""),
            first.get("subsection", ""),
            first.get("topic", "")
        ]

        context_parts = list(dict.fromkeys(
            p for p in context_parts if p
        ))

        context = "\n".join(context_parts)

        embedding_text = (
            context + "\n\n" + content
        ).strip()

        chunk_id = self.generate_chunk_id(
            first["book_id"],
            index,
            content
        )

        return {
            "chunk_id": chunk_id,
            "book_id": first["book_id"],
            "book_name": first.get("book_name", ""),
            "course_name": first.get("course_name", ""),
            "edition": first.get("edition", ""),
            "source_file": first.get("source_file", ""),
            "region": first.get("region", ""),
            "chapter": first.get("chapter", ""),
            "section": first.get("section", ""),
            "subsection": first.get("subsection", ""),
            "topic": first.get("topic", ""),
            "chunk_type": chunk_type,
            "content_types": content_types,
            "classification_review": any(
                b.get("classification_review", False)
                for b in blocks
            ),
            "pdf_page_start": pdf_start,
            "pdf_page_end": pdf_end,
            "book_page_start": book_start,
            "book_page_end": book_end,
            "source_block_ids": source_block_ids,
            "image_paths": image_paths,
            "content": content,
            "embedding_text": embedding_text,
            "char_count": len(content)
        }

    # 5. 对连续正文进行递归切分

    def split_text_blocks(self, blocks, chunks):

        text_parts = []
        spans = []
        position = 0

        for block in blocks:

            content = block.get("content", "").strip()

            if not content:
                continue

            if text_parts:
                position += 2

            start = position
            end = start + len(content)

            text_parts.append(content)
            spans.append((start, end, block))

            position = end

        if not text_parts:
            return

        full_text = "\n\n".join(text_parts)

        documents = self.splitter.create_documents(
            [full_text]
        )

        for document in documents:

            content = document.page_content

            start = document.metadata["start_index"]

            if start < 0:
                raise ValueError("无法定位Chunk原文位置")

            end = start + len(content)

            # 找到与当前Chunk实际重叠的原始块
            # 避免直接继承整个小节的页码

            related_blocks = [
                block
                for block_start, block_end, block in spans
                if block_start < end and block_end > start
            ]

            if not related_blocks:
                raise ValueError("Chunk缺少原文来源")

            chunk = self.build_chunk(
                content,
                related_blocks,
                len(chunks) + 1
            )

            chunks.append(chunk)

    # 6. 处理一个连续知识点

    def process_group(self, blocks, chunks, assets):

        text_buffer = []

        def flush_buffer():

            if text_buffer:

                self.split_text_blocks(
                    text_buffer,
                    chunks
                )

                text_buffer.clear()

        for block in blocks:

            block_type = block.get("block_type", "text")
            content = block.get("content", "").strip()

            # 表格独立存储，避免破坏表格结构

            if block_type == "table":

                flush_buffer()

                if content:

                    chunks.append(
                        self.build_chunk(
                            content,
                            [block],
                            len(chunks) + 1,
                            chunk_type="table"
                        )
                    )

                else:
                    assets.append(block)

                continue

            # 图片路径单独保存
            # 有文字说明的图片也可参与文本检索

            if block_type == "image":

                assets.append(block)

                if not content:
                    continue

            # 公式及其解释随正文处理

            if content:
                text_buffer.append(block)

        flush_buffer()

    # 7. 处理整本教材

    def chunk_book(self, book_dir):

        blocks = load_json(
            book_dir / "refined_blocks.json"
        )

        chunks = []
        assets = []

        # groupby只合并连续且结构相同的内容块

        for _, group in groupby(
            blocks,
            key=self.group_key
        ):

            self.process_group(
                list(group),
                chunks,
                assets
            )

        if not chunks:
            raise ValueError("没有生成任何Chunk")

        # 8. 检查原文内容块覆盖情况

        expected_ids = {
            b["block_id"]
            for b in blocks
            if b.get("content", "").strip()
        }

        covered_ids = {
            block_id
            for chunk in chunks
            for block_id in chunk["source_block_ids"]
        }

        missing_ids = sorted(
            expected_ids - covered_ids
        )

        lengths = [
            c["char_count"] for c in chunks
        ]

        sorted_lengths = sorted(lengths)

        report = {
            "original_blocks": len(blocks),
            "total_chunks": len(chunks),
            "total_chunk_characters": sum(lengths),
            "average_chunk_length": round(
                sum(lengths) / len(lengths), 2
            ),
            "median_chunk_length": sorted_lengths[
                len(sorted_lengths) // 2
            ],
            "min_chunk_length": min(lengths),
            "max_chunk_length": max(lengths),
            "short_chunks_under_100": sum(
                n < 100 for n in lengths
            ),
            "long_chunks_over_1000": sum(
                n > 1000 for n in lengths
            ),
            "chunk_types": dict(Counter(
                c["chunk_type"] for c in chunks
            )),
            "chapter_distribution": dict(Counter(
                c["chapter"] for c in chunks
            )),
            "visual_assets": len(assets),
            "expected_text_blocks": len(expected_ids),
            "covered_text_blocks": len(
                expected_ids & covered_ids
            ),
            "missing_text_blocks": len(missing_ids),
            "missing_block_ids": missing_ids,
            "coverage_ok": not missing_ids,
            "unique_chunk_ids": (
                len({c["chunk_id"] for c in chunks})
                == len(chunks)
            )
        }

        # 9. 保存结果

        save_json(
            chunks,
            book_dir / "chunks.json"
        )

        save_json(
            assets,
            book_dir / "visual_assets.json"
        )

        save_json(
            report,
            book_dir / "chunking_report.json"
        )

        return report
