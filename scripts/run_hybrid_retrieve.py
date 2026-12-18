
from src.hybrid_retriever import HybridRetriever


def format_score(value):

    if value is None:
        return "未召回"

    return f"{value:.4f}"


def format_rank(value):

    if value is None:
        return "未召回"

    return str(value)


def main():

    print("=" * 60)
    print("ASKING 混合检索测试系统 V0.2")
    print("=" * 60)

    retriever = HybridRetriever()

    print(
        f"知识库记录数："
        f"{retriever.store.count()}"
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

            hits = retriever.retrieve(
                query=question,
                top_k=5,
                region="body"
            )

            print(f"\n共检索到{len(hits)}条结果")

            for hit in hits:

                metadata = hit["metadata"]

                print("\n" + "-" * 60)

                print(
                    f"融合排名：{hit['rank']}"
                )

                print(
                    f"召回来源："
                    f"{hit['retrieval_source']}"
                )

                print(
                    f"向量排名："
                    f"{format_rank(hit['vector_rank'])}"
                )

                print(
                    f"BM25排名："
                    f"{format_rank(hit['bm25_rank'])}"
                )

                print(
                    f"余弦相似度："
                    f"{format_score(hit['similarity'])}"
                )

                print(
                    f"BM25得分："
                    f"{format_score(hit['bm25_score'])}"
                )

                print(
                    f"RRF融合得分："
                    f"{hit['rrf_score']:.8f}"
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

        except Exception as error:

            print(f"检索失败：{error}")


if __name__ == "__main__":

    main()
