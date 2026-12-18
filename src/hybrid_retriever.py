
from src.config import (
    VECTOR_CANDIDATE_K,
    BM25_CANDIDATE_K,
    HYBRID_TOP_K,
    RRF_K,
    VECTOR_WEIGHT,
    BM25_WEIGHT
)

from src.retriever import Retriever
from src.bm25_retriever import BM25Retriever


class HybridRetriever:

    def __init__(self):

        self.vector_retriever = Retriever()

        self.store = self.vector_retriever.store

        self.bm25_retriever = BM25Retriever(
            store=self.store
        )

    # 1. RRF排名融合

    def fuse_results(
        self,
        vector_hits,
        bm25_hits,
        top_k
    ):

        merged = {}

        # 处理向量检索结果
        for rank, hit in enumerate(
            vector_hits, start=1
        ):

            chunk_id = hit["chunk_id"]

            merged[chunk_id] = {
                **hit,
                "vector_rank": rank,
                "bm25_rank": None,
                "bm25_score": None,
                "rrf_score": (
                    VECTOR_WEIGHT / (RRF_K + rank)
                )
            }

        # 处理BM25检索结果
        for rank, hit in enumerate(
            bm25_hits, start=1
        ):

            chunk_id = hit["chunk_id"]

            score = (
                BM25_WEIGHT / (RRF_K + rank)
            )

            if chunk_id in merged:

                merged[chunk_id]["rrf_score"] += score

                merged[chunk_id]["bm25_rank"] = rank

                merged[chunk_id]["bm25_score"] = (
                    hit["bm25_score"]
                )

            else:

                merged[chunk_id] = {
                    **hit,
                    "vector_rank": None,
                    "distance": None,
                    "similarity": None,
                    "bm25_rank": rank,
                    "rrf_score": score
                }

        # 按RRF得分重新排序
        results = sorted(
            merged.values(),
            key=lambda item: (
                -item["rrf_score"],
                item["vector_rank"]
                if item["vector_rank"] is not None
                else float("inf"),
                item["bm25_rank"]
                if item["bm25_rank"] is not None
                else float("inf")
            )
        )

        results = results[:top_k]

        for rank, hit in enumerate(
            results, start=1
        ):

            hit["rank"] = rank

            hit["rrf_score"] = round(
                hit["rrf_score"], 8
            )

            if hit["vector_rank"] is not None:

                if hit["bm25_rank"] is not None:

                    hit["retrieval_source"] = "both"

                else:

                    hit["retrieval_source"] = "vector"

            else:

                hit["retrieval_source"] = "bm25"

        return results

    # 2. 完整混合检索流程

    def retrieve(
        self,
        query,
        top_k=HYBRID_TOP_K,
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

        filters = {
            "book_id": book_id,
            "course_name": course_name,
            "chapter": chapter,
            "region": region
        }

        # 向量检索
        vector_hits = self.vector_retriever.retrieve(
            query=query,
            top_k=max(VECTOR_CANDIDATE_K, top_k),
            **filters
        )

        # BM25关键词检索
        bm25_hits = self.bm25_retriever.retrieve(
            query=query,
            top_k=max(BM25_CANDIDATE_K, top_k),
            **filters
        )

        # RRF融合
        results = self.fuse_results(
            vector_hits=vector_hits,
            bm25_hits=bm25_hits,
            top_k=top_k
        )

        return results
