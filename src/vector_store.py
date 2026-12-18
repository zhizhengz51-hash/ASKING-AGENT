
import json

import chromadb

from src.config import (
    VECTOR_DB_DIR,
    COLLECTION_NAME,
    EMBEDDING_MODEL,
    EMBEDDING_DIMENSION
)


class VectorStore:

    def __init__(self):

        # 创建本地持久化数据库

        self.client = chromadb.PersistentClient(
            path=str(VECTOR_DB_DIR)
        )

        self.collection = (
            self.client.get_or_create_collection(
                name=COLLECTION_NAME,
                embedding_function=None,
                metadata={
                    "hnsw:space": "cosine",
                    "embedding_model": EMBEDDING_MODEL,
                    "embedding_dimension": EMBEDDING_DIMENSION
                }
            )
        )

        metadata = self.collection.metadata or {}

        if (
            metadata.get("embedding_model")
            != EMBEDDING_MODEL
            or metadata.get("embedding_dimension")
            != EMBEDDING_DIMENSION
        ):

            raise ValueError(
                "现有知识库的Embedding配置不一致"
            )

    # 1. 转换元数据格式

    def build_metadata(self, chunk):

        metadata = {}

        excluded_keys = {
            "chunk_id",
            "content",
            "embedding_text"
        }

        for key, value in chunk.items():

            if key in excluded_keys:
                continue

            if value is None:
                continue

            if isinstance(
                value, (str, int, float, bool)
            ):

                metadata[key] = value

            else:

                metadata[key] = json.dumps(
                    value,
                    ensure_ascii=False
                )

        return metadata

    # 2. 查询已经存在的Chunk ID

    def existing_ids(self, book_id):

        result = self.collection.get(
            where={"book_id": book_id},
            include=[]
        )

        return set(result["ids"])

    # 3. 批量写入知识库

    def add_chunks(self, chunks, vectors):

        if len(chunks) != len(vectors):

            raise ValueError(
                "Chunk数量与向量数量不一致"
            )

        self.collection.upsert(
            ids=[
                chunk["chunk_id"]
                for chunk in chunks
            ],
            embeddings=vectors,
            documents=[
                chunk["content"]
                for chunk in chunks
            ],
            metadatas=[
                self.build_metadata(chunk)
                for chunk in chunks
            ]
        )

    # 4. 删除过期知识片段

    def delete_ids(self, ids):

        ids = list(ids)

        for start in range(0, len(ids), 100):

            self.collection.delete(
                ids=ids[start:start + 100]
            )

    # 5. 查询数据库记录数量

    def count(self):

        return self.collection.count()

    # 6. 相似度检索

    def search(
        self,
        query_vector,
        top_k=5,
        where=None
    ):

        params = {
            "query_embeddings": [query_vector],
            "n_results": top_k,
            "include": [
                "documents",
                "metadatas",
                "distances"
            ]
        }

        if where:

            params["where"] = where

        return self.collection.query(**params)
