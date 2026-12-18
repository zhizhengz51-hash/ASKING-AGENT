
import time

import dashscope

from src.config import (
    DASHSCOPE_API_KEY,
    EMBEDDING_MODEL,
    EMBEDDING_DIMENSION,
    EMBEDDING_BATCH_SIZE,
    EMBEDDING_RETRIES,
    EMBEDDING_RETRY_DELAY
)


class EmbeddingService:

    def __init__(self, retries=EMBEDDING_RETRIES, timeout=45):

        self.retries = retries
        self.timeout = timeout

        if not DASHSCOPE_API_KEY:
            raise ValueError("未配置百炼API Key")

        dashscope.api_key = DASHSCOPE_API_KEY

        self.model = EMBEDDING_MODEL

    # 1. 单批次向量化

    def embed_batch(self, texts, text_type="document"):

        if not texts:
            return []

        if len(texts) > EMBEDDING_BATCH_SIZE:
            raise ValueError("超过单批次文本数量")

        if any(not t.strip() for t in texts):
            raise ValueError("存在空白文本")

        for attempt in range(1, self.retries + 1):

            try:

                response = dashscope.TextEmbedding.call(
                    model=self.model,
                    input=texts,
                    dimension=EMBEDDING_DIMENSION,
                    text_type=text_type,
                    request_timeout=self.timeout
                )

                if response.status_code != 200:

                    raise RuntimeError(
                        f"Embedding调用失败："
                        f"{response.code} "
                        f"{response.message}"
                    )

                results = sorted(
                    response.output["embeddings"],
                    key=lambda item: item["text_index"]
                )

                indices = [
                    item["text_index"]
                    for item in results
                ]

                if indices != list(range(len(texts))):
                    raise ValueError("向量返回索引异常")

                vectors = [
                    item["embedding"]
                    for item in results
                ]

                if len(vectors) != len(texts):
                    raise ValueError("向量数量不匹配")

                for vector in vectors:

                    if len(vector) != EMBEDDING_DIMENSION:

                        raise ValueError(
                            "向量维度不匹配"
                        )

                return vectors

            except Exception as e:

                if attempt == self.retries:
                    raise
                print(f"第{attempt}次向量化失败：{type(e).__name__}")

                time.sleep(
                    EMBEDDING_RETRY_DELAY * attempt
                )

    # 2. 批量向量化教材

    def embed_documents(self, texts):

        vectors = []

        for start in range(
            0, len(texts), EMBEDDING_BATCH_SIZE
        ):

            batch = texts[
                start:start + EMBEDDING_BATCH_SIZE
            ]

            vectors.extend(
                self.embed_batch(
                    batch,
                    text_type="document"
                )
            )

        return vectors

    # 3. 向量化用户问题

    def embed_query(self, query):

        vectors = self.embed_batch(
            [query],
            text_type="query"
        )

        return vectors[0]
