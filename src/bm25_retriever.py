
import re

import jieba
from rank_bm25 import BM25Okapi

from src.vector_store import VectorStore
from src.config import BM25_CANDIDATE_K


# 中文停用词
STOP_WORDS = {
    "的", "了", "是", "在", "和", "与",
    "有", "什么", "哪些", "如何", "怎么",
    "请", "帮", "我", "一下", "介绍",
    "一下子", "吗", "呢", "吧", "为"
}


def tokenize(text):

    text = text.lower()

    words = jieba.lcut_for_search(text)

    return [
        word.strip()
        for word in words
        if word.strip()
        and word.strip() not in STOP_WORDS
        and re.search(
            r"[\u4e00-\u9fffA-Za-z0-9]",
            word
        )
    ]


class BM25Retriever:

    def __init__(self, store=None):

        self.store = (
            store if store is not None
            else VectorStore()
        )

        self.records = []
        self.bm25 = None

        self.build_index()

    # 1. 从ChromaDB读取已有知识片段

    def load_documents(self):

        records = []
        offset = 0
        batch_size = 500

        while True:

            result = self.store.collection.get(
                limit=batch_size,
                offset=offset,
                include=[
                    "documents",
                    "metadatas"
                ]
            )

            ids = result["ids"]

            if not ids:
                break

            for index, chunk_id in enumerate(ids):

                content = result["documents"][index]
                metadata = result["metadatas"][index]

                if not content:
                    continue

                records.append({
                    "chunk_id": chunk_id,
                    "content": content,
                    "metadata": metadata or {}
                })

            offset += len(ids)

            if len(ids) < batch_size:
                break

        return records

    # 2. 构建用于关键词检索的文本

    def build_search_text(self, record):

        metadata = record["metadata"]

        parts = [
            metadata.get("book_name", ""),
            metadata.get("chapter", ""),
            metadata.get("section", ""),
            metadata.get("subsection", ""),
            metadata.get("topic", ""),
            record["content"]
        ]

        # 去除重复标题
        parts = list(dict.fromkeys(
            str(part) for part in parts if part
        ))

        return "\n".join(parts)

    # 3. 构建BM25索引

    def build_index(self):

        print("正在构建BM25关键词索引……")

        self.records = self.load_documents()

        if not self.records:

            print("知识库为空")
            self.bm25 = None
            return

        tokenized_documents = []

        for record in self.records:

            search_text = self.build_search_text(
                record
            )

            tokens = tokenize(search_text)

            tokenized_documents.append(tokens)

        self.bm25 = BM25Okapi(
            tokenized_documents
        )

        print(
            f"BM25索引构建完成："
            f"{len(self.records)}条记录"
        )

    # 4. 判断是否符合筛选条件

    def match_filters(
        self,
        metadata,
        book_id=None,
        course_name=None,
        chapter=None,
        region=None
    ):

        filters = {
            "book_id": book_id,
            "course_name": course_name,
            "chapter": chapter,
            "region": region
        }

        for key, value in filters.items():

            if value and metadata.get(key) != value:

                return False

        return True

    # 5. 执行BM25检索

    def retrieve(
        self,
        query,
        top_k=BM25_CANDIDATE_K,
        book_id=None,
        course_name=None,
        chapter=None,
        region=None
    ):

        query = query.strip()

        if not query:
            raise ValueError("问题不能为空")

        if top_k <= 0:
            raise ValueError("top_k必须大于0")

        if self.bm25 is None:
            return []

        query_tokens = tokenize(query)

        if not query_tokens:
            return []

        scores = self.bm25.get_scores(
            query_tokens
        )

        candidates = []

        for index, score in enumerate(scores):

            # 排除没有正向关键词匹配的结果
            if score <= 0:
                continue

            record = self.records[index]

            if not self.match_filters(
                record["metadata"],
                book_id=book_id,
                course_name=course_name,
                chapter=chapter,
                region=region
            ):
                continue

            candidates.append({
                "chunk_id": record["chunk_id"],
                "content": record["content"],
                "metadata": record["metadata"],
                "bm25_score": float(score)
            })

        candidates.sort(
            key=lambda item: item["bm25_score"],
            reverse=True
        )

        hits = candidates[:top_k]

        for rank, hit in enumerate(hits, start=1):

            hit["rank"] = rank

        return hits
