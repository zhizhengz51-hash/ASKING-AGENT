
import time
import argparse

from src.rag_service import RAGService


def format_score(value, digits=4):

    if value is None:
        return "未召回"

    return f"{value:.{digits}f}"


def main():

    parser = argparse.ArgumentParser(
        description="ASKING教材智能复习助手"
    )

    parser.add_argument(
    "--mode",
    choices=["vector", "hybrid", "rerank"],
    default="rerank",
    help="选择检索模式"
    )
    args = parser.parse_args()

    versions = {
    "vector": "V0.1",
    "hybrid": "V0.2",
    "rerank": "V0.3"
 }

    version = versions[args.mode]

    print("=" * 60)
    print(f"ASKING 教材智能复习助手 {version}")
    print(f"检索模式：{args.mode}")
    print("=" * 60)

    rag = RAGService(
        retrieval_mode=args.mode
    )

    print(
        f"知识库已加载："
        f"{rag.retriever.store.count()}条记录"
    )

    print("输入问题开始复习，输入exit退出。")

    while True:

        question = input("\n你：").strip()

        if question.lower() == "exit":

            print("本次复习结束。")
            break

        if not question:
            continue

        try:

            start = time.perf_counter()

            print("\n正在检索教材并生成答案……")

            result = rag.ask(
                question=question,
                top_k=5,
                book_id="课本_88b6ed09f38e",
                region="body"
            )

            elapsed = (
                time.perf_counter() - start
            )

            print("\n" + "=" * 60)
            print("ASKING：\n")

            print(result["answer"])

            print("\n" + "-" * 60)
            print("检索到的参考资料：")

            cited_ids = result[
                "citation_check"
            ]["cited_ids"]

            for source in result["sources"]:

                source_id = source["source_id"]

                cited = (
                    "已引用"
                    if source_id in cited_ids
                    else "未引用"
                )

                print(
                    f"\n[资料{source_id}]"
                    f"（{cited}）"
                )

                print(
                    f"教材：{source['book_name']}"
                )

                print(
                    f"章节：{source['chapter']}"
                )

                print(
                    f"小节：{source['subsection']}"
                )

                print(
                    f"教材页码："
                    f"{source['book_page_start']}"
                    f"-{source['book_page_end']}"
                )

                print(
                    f"PDF页码："
                    f"{source['pdf_page_start']}"
                    f"-{source['pdf_page_end']}"
                )

                print(
                    f"余弦相似度："
                    f"{format_score(source.get('similarity'))}"
                )

                if args.mode in ["hybrid", "rerank"]:

                    print(
                        f"召回来源："
                        f"{source.get('retrieval_source')}"
                    )

                    print(
                        f"向量排名："
                        f"{source.get('vector_rank')}"
                    )

                    print(
                        f"BM25排名："
                        f"{source.get('bm25_rank')}"
                    )

                    print(
                        f"BM25得分："
                        f"{format_score(source.get('bm25_score'))}"
                    )

                    print(
                        f"RRF得分："
                        f"{format_score(source.get('rrf_score'), 8)}"
                    )
                if args.mode == "rerank":

                    print(
                    f"重排序前RRF排名："
                    f"{source.get('rrf_rank')}"
                )

                    print(
                    f"Rerank排名："
                    f"{source.get('rerank_rank')}"
                )

                    print(
                    f"Rerank相关性得分："
                    f"{format_score(source.get('rerank_score'), 6)}"
                )

                    print(
                    f"重排序模型："
                    f"{source.get('rerank_model')}"
                )

            if not result[
                "citation_check"
            ]["citation_ok"]:

                print(
                    "\n提示：引用编号检查未通过，"
                    "请结合教材原文核对。"
                )

            print(
                f"\n本次回答耗时："
                f"{elapsed:.2f}秒"
            )

            print("=" * 60)

        except Exception as error:

            print(f"\n问答失败：{error}")


if __name__ == "__main__":

    main()
