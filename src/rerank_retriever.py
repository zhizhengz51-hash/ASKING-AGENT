
from src.config import (
    RERANK_CANDIDATE_K,
    RERANK_TOP_K
)

from src.hybrid_retriever import HybridRetriever

from src.rerank_service import RerankService


class RerankRetriever:

    def __init__(self):

        self.hybrid_retriever = HybridRetriever()

        self.rerank_service = RerankService()

        self.store = self.hybrid_retriever.store

    def retrieve(
        self,
        query,
        top_k=RERANK_TOP_K,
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

        # 1. 混合检索，获取候选知识

        candidate_k = max(
            RERANK_CANDIDATE_K,
            top_k
        )

        candidates = self.hybrid_retriever.retrieve(

            query=query,

            top_k=candidate_k,

            book_id=book_id,

            course_name=course_name,

            chapter=chapter,

            region=region

        )

        if not candidates:

            return []

        # 2. Rerank精细排序

        hits = self.rerank_service.rerank(

            query=query,

            hits=candidates,

            top_k=top_k

        )

        return hits
