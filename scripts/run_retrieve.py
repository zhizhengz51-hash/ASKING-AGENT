
from src.retriever import Retriever


def main():

    retriever = Retriever()

    print("=" * 60)
    print("ASKING 教材知识检索测试")
    print("=" * 60)

    print(f"知识库记录数：{retriever.store.count()}")

    while True:

        query = input(
            "\n请输入检索问题（exit退出）："
        ).strip()

        if query.lower() == "exit":
            break

        if not query:
            continue

        try:

            hits = retriever.retrieve(
                query=query,
                top_k=5,
                region="body"
            )

            print(f"\n共检索到{len(hits)}条结果")

            for hit in hits:

                metadata = hit["metadata"]

                print("\n" + "-" * 60)

                print(f"排名：{hit['rank']}")

                print(
                    f"余弦相似度："
                    f"{hit['similarity']:.4f}"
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
                    f"-{metadata.get('book_page_end')}"
                )

                print(
                    f"PDF页码："
                    f"{metadata.get('pdf_page_start')}"
                    f"-{metadata.get('pdf_page_end')}"
                )

                print("\n检索原文：")

                print(hit["content"])

        except Exception as e:

            print(f"检索失败：{e}")


if __name__ == "__main__":

    main()
