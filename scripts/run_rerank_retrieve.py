
import time

from src.rerank_retriever import RerankRetriever


def format_score(value, digits=4):

    if value is None:

        return "未召回"

    return f"{value:.{digits}f}"


def format_rank(value):

    if value is None:

        return "未召回"

    return str(value)


def main():

    print("=" * 60)

    print("ASKING Rerank高级检索测试 V0.3")

    print("=" * 60)

    retriever = RerankRetriever()

    print(
        f"知识库记录数："
        f"{retriever.store.count()}"
    )

    print(
        f"重排序模型："
        f"{retriever.rerank_service.model}"
    )

    while True:

        question = input(
            "\n请输入检索问题（exit退出）："
        ).strip()

        if question.lower() == "exit":

            break

        if not question:

            continue

        try:

            start = time.perf_counter()

            hits = retriever.retrieve(

                query=question,

                top_k=5,

                book_id="课本_88b6ed09f38e",

                region="body"

            )

            elapsed = (
                time.perf_counter() - start
            )

            print(
                f"\n共检索到{len(hits)}条结果"
            )

            for hit in hits:

                metadata = hit["metadata"]

                print("\n" + "-" * 60)

                print(
                    f"最终排名："
                    f"{hit['rank']}"
                )

                print(
                    f"Rerank相关性得分："
                    f"{hit['rerank_score']:.6f}"
                )

                print(
                    f"重排序前RRF排名："
                    f"{hit['rrf_rank']}"
                )

                print(
                    f"召回来源："
                    f"{hit.get('retrieval_source')}"
                )

                print(
                    f"向量排名："
                    f"{format_rank(hit.get('vector_rank'))}"
                )

                print(
                    f"BM25排名："
                    f"{format_rank(hit.get('bm25_rank'))}"
                )

                print(
                    f"余弦相似度："
                    f"{format_score(hit.get('similarity'))}"
                )

                print(
                    f"BM25得分："
                    f"{format_score(hit.get('bm25_score'))}"
                )

                print(
                    f"RRF得分："
                    f"{format_score(hit.get('rrf_score'), 8)}"
                )

                print(
                    f"教材："
                    f"{metadata.get('book_name', '')}"
                )

                print(
                    f"章节："
                    f"{metadata.get('chapter', '')}"
                )

                print(
                    f"小节："
                    f"{metadata.get('subsection', '')}"
                )

                print(
                    f"主题："
                    f"{metadata.get('topic', '')}"
                )

                print(
                    f"教材页码："
                    f"{metadata.get('book_page_start')}"
                    f"-"
                    f"{metadata.get('book_page_end')}"
                )

                print(
                    f"PDF页码："
                    f"{metadata.get('pdf_page_start')}"
                    f"-"
                    f"{metadata.get('pdf_page_end')}"
                )

                print("\n检索原文：")

                print(hit["content"])

            print(
                f"\n本次检索耗时："
                f"{elapsed:.2f}秒"
            )

        except Exception as error:

            print(f"检索失败：{error}")


if __name__ == "__main__":

    main()
