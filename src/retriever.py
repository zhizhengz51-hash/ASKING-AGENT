
from src.config import TOP_K
from src.embedding_service import EmbeddingService
from src.vector_store import VectorStore


class Retriever:

    def __init__(self, embedding=None):

        self.embedding = embedding or EmbeddingService()
        self.store = VectorStore()

    # 1. 构建检索筛选条件

    def build_filter(
        self,
        book_id=None,
        course_name=None,
        chapter=None,
        region=None
    ):

        conditions = []

        filters = {
            "book_id": book_id,
            "course_name": course_name,
            "chapter": chapter,
            "region": region
        }

        for key, value in filters.items():

            if value:
                conditions.append({
                    key: {"$eq": value}
                })

        if not conditions:
            return None

        if len(conditions) == 1:
            return conditions[0]

        return {"$and": conditions}

    # 2. 执行向量检索

    def retrieve(
        self,
        query,
        top_k=TOP_K,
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

        if self.store.count() == 0:
            return []

        where = self.build_filter(
            book_id=book_id,
            course_name=course_name,
            chapter=chapter,
            region=region
        )

        query_vector = self.embedding.embed_query(
            query
        )

        result = self.store.search(
            query_vector=query_vector,
            top_k=top_k,
            where=where
        )

        # 3. 整理检索结果

        hits = []

        for rank, chunk_id in enumerate(
            result["ids"][0],
            start=1
        ):

            metadata = result["metadatas"][0][rank - 1]

            distance = result["distances"][0][rank - 1]

            content = result["documents"][0][rank - 1]

            hits.append({
                "rank": rank,
                "chunk_id": chunk_id,
                "distance": float(distance),
                "similarity": round(
                    1 - float(distance), 4
                ),
                "content": content,
                "metadata": metadata
            })

        return hits
