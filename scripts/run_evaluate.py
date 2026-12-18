import argparse
import json
import re
import time

from datetime import datetime

from src.config import ROOT_DIR
from src.rag_service import RAGService
from src.mineru_parser import load_json, save_json



BOOK_ID = "课本_88b6ed09f38e"

TOP_K = 5

EVALUATION_DIR = ROOT_DIR / "evaluation"

RESULTS_DIR = EVALUATION_DIR / "results"


def extract_chapter_number(chapter):

    match = re.search(
        r"第\s*(\d+)\s*章",
        chapter or ""
    )

    return int(match.group(1)) if match else None


def evaluate_retrieval(case, sources):

    expected = set(
        case.get("expected_chapters", [])
    )

    retrieved = [
        extract_chapter_number(
            source.get("chapter")
        )
        for source in sources
    ]

    if not expected:

        return {
            "chapter_hit_at_5": None,
            "chapter_mrr": None,
            "retrieved_chapters": retrieved,
            "page_hit_at_5": None
        }

    relevant_ranks = [
        rank
        for rank, chapter in enumerate(
            retrieved, start=1
        )
        if chapter in expected
    ]

    hit = int(bool(relevant_ranks))

    mrr = (
        1 / relevant_ranks[0]
        if relevant_ranks
        else 0
    )

    expected_page = case.get("expected_page")

    page_hit = None

    if expected_page is not None:

        page_hit = int(any(
            source.get("book_page_start") is not None
            and source.get("book_page_end") is not None
            and source["book_page_start"]
            <= expected_page
            <= source["book_page_end"]
            for source in sources
        ))

    return {
        "chapter_hit_at_5": hit,
        "chapter_mrr": round(mrr, 4),
        "retrieved_chapters": retrieved,
        "page_hit_at_5": page_hit
    }


def evaluate_keywords(case, answer):

    keywords = case.get(
        "expected_keywords", []
    )

    if not keywords:

        return None

    matched = [
        word
        for word in keywords
        if word in answer
    ]

    return {
        "expected": keywords,
        "matched": matched,
        "missing": [
            word
            for word in keywords
            if word not in matched
        ],
        "coverage": round(
            len(matched) / len(keywords),
            4
        )
    }


def mean(values):

    values = [
        value
        for value in values
        if value is not None
    ]

    if not values:
        return None

    return round(
        sum(values) / len(values),
        4
    )


def main():

    parser = argparse.ArgumentParser(
        description="ASKING RAG基准测试"
    )

    parser.add_argument(
    "--mode",
    choices=["vector", "hybrid", "rerank"],
    default="rerank"
)

    args = parser.parse_args()

    versions = {
    "vector": "V0.1_vector_only",
    "hybrid": "V0.2_hybrid_rrf",
    "rerank": "V0.3_hybrid_rerank"
}

    VERSION = versions[args.mode]

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    cases = load_json(
        EVALUATION_DIR / "test_cases.json"
    )

    rag = RAGService(
    retrieval_mode=args.mode
)

    results = []

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    output_path = (
        RESULTS_DIR
        / f"{VERSION}_{timestamp}.json"
    )

    print("=" * 60)
    print("ASKING RAG基准测试系统")
    print(f"测试版本：{VERSION}")
    print(f"测试问题数：{len(cases)}")
    print("=" * 60)

    for index, case in enumerate(
        cases, start=1
    ):

        print(
            f"\n[{index}/{len(cases)}] "
            f"{case['question']}"
        )

        start = time.perf_counter()

        try:

            result = rag.ask(
                question=case["question"],
                book_id=BOOK_ID,
                region="body",
                top_k=TOP_K
            )

            elapsed = round(
                time.perf_counter() - start,
                2
            )

            retrieval = evaluate_retrieval(
                case,
                result["sources"]
            )

            keywords = evaluate_keywords(
                case,
                result["answer"]
            )

            record = {
                "id": case["id"],
                "category": case["category"],
                "question": case["question"],
                "status": "success",
                "answer": result["answer"],
                "sources": result["sources"],
                "retrieval_metrics": retrieval,
                "keyword_metrics": keywords,
                "citation_check": result[
                    "citation_check"
                ],
                "latency_seconds": elapsed,
                "manual_evaluation": {
                    "retrieval_relevance": None,
                    "faithfulness": None,
                    "answer_completeness": None,
                    "notes": ""
                }
            }

            results.append(record)

            print(
                f"章节Hit@5："
                f"{retrieval['chapter_hit_at_5']}"
            )

            print(
                f"章节MRR："
                f"{retrieval['chapter_mrr']}"
            )

            print(
                f"引用检查："
                f"{result['citation_check']['citation_ok']}"
            )

            print(f"耗时：{elapsed}秒")

        except Exception as e:

            results.append({
                "id": case["id"],
                "category": case["category"],
                "question": case["question"],
                "status": "failed",
                "error": str(e)
            })

            print(f"测试失败：{e}")

        # 每完成一个问题立即保存
        save_json({
            "version": VERSION,
            "results": results
        }, output_path)

    successful = [
        item for item in results
        if item["status"] == "success"
    ]

    summary = {
        "version": VERSION,
        "total_cases": len(cases),
        "successful_cases": len(successful),
        "failed_cases": (
            len(cases) - len(successful)
        ),
        "chapter_hit_at_5": mean([
            item["retrieval_metrics"][
                "chapter_hit_at_5"
            ]
            for item in successful
        ]),
        "chapter_mrr": mean([
            item["retrieval_metrics"][
                "chapter_mrr"
            ]
            for item in successful
        ]),
        "citation_validity_rate": mean([
            int(item["citation_check"]["citation_ok"])
            for item in successful
            if item["category"] != "out_of_scope"
        ]),
        "average_latency_seconds": mean([
            item["latency_seconds"]
            for item in successful
        ])
    }

    save_json({
        "version": VERSION,
        "summary": summary,
        "results": results
    }, output_path)

    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)

    print(json.dumps(
        summary,
        ensure_ascii=False,
        indent=2
    ))

    print(f"\n详细结果：{output_path}")


if __name__ == "__main__":

    main()
