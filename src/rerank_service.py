
import time

import dashscope

from src.config import (
    DASHSCOPE_API_KEY,
    RERANK_MODEL,
    RERANK_TOP_K,
    RERANK_RETRIES,
    RERANK_RETRY_DELAY
)


class RerankService:

    def __init__(self):

        if not DASHSCOPE_API_KEY:

            raise ValueError("未配置百炼API Key")

        dashscope.api_key = DASHSCOPE_API_KEY

        self.model = RERANK_MODEL

    # 1. 构建重排序文本

    def build_document(self, hit):

        return hit["content"].strip()

    # 2. 执行重排序

    def rerank(
        self,
        query,
        hits,
        top_k=RERANK_TOP_K
    ):

        query = query.strip()

        if not query:

            raise ValueError("问题不能为空")

        if top_k <= 0:

            raise ValueError("top_k必须大于0")

        if not hits:

            return []

        # 过滤空白文档
        valid_hits = [
            hit for hit in hits
            if hit.get("content", "").strip()
        ]

        if not valid_hits:

            return []

        documents = [
            self.build_document(hit)
            for hit in valid_hits
        ]

        top_n = min(
            top_k,
            len(documents)
        )

        # 3. 调用百炼Rerank API

        for attempt in range(
            1,
            RERANK_RETRIES + 1
        ):

            try:

                response = dashscope.TextReRank.call(

                    model=self.model,

                    query=query,

                    documents=documents,

                    top_n=top_n,

                    return_documents=False

                )

                if response.status_code != 200:

                    raise RuntimeError(
                        f"Rerank调用失败："
                        f"{response.code} "
                        f"{response.message}"
                    )

                results = response.output["results"]

                if len(results) != top_n:

                    raise ValueError(
                        "Rerank返回结果数量异常"
                    )

                indices = [
                    item["index"]
                    for item in results
                ]

                if (
                    len(set(indices)) != len(indices)
                    or any(
                        index < 0
                        or index >= len(valid_hits)
                        for index in indices
                    )
                ):

                    raise ValueError(
                        "Rerank返回文档索引异常"
                    )

                # 按相关性得分排序
                results = sorted(
                    results,
                    key=lambda item:
                        item["relevance_score"],
                    reverse=True
                )

                reranked_hits = []

                # 4. 恢复原文与元数据

                for rank, item in enumerate(
                    results,
                    start=1
                ):

                    index = item["index"]

                    original_hit = valid_hits[index]

                    hit = dict(original_hit)

                    hit["rrf_rank"] = (
                        original_hit["rank"]
                    )

                    hit["rerank_rank"] = rank

                    hit["rerank_score"] = float(
                        item["relevance_score"]
                    )

                    hit["rank"] = rank

                    hit["rerank_model"] = self.model

                    reranked_hits.append(hit)

                return reranked_hits

            except Exception as error:

                print(
                    f"第{attempt}次重排序失败："
                    f"{error}"
                )

                if attempt == RERANK_RETRIES:

                    raise

                time.sleep(
                    RERANK_RETRY_DELAY * attempt
                )
