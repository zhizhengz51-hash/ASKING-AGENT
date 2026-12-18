
import json

from src.config import PROCESSED_DIR
from src.text_chunker import TextChunker


def main():

    print("=" * 50)
    print("ASKING 教材知识切分系统")
    print("=" * 50)

    chunker = TextChunker()

    success = []
    failed = []

    for book_dir in sorted(PROCESSED_DIR.iterdir()):

        if not book_dir.is_dir():
            continue

        if not (
            book_dir / "refined_blocks.json"
        ).exists():
            continue

        print(f"\n正在切分：{book_dir.name}")

        try:

            report = chunker.chunk_book(book_dir)

            print(json.dumps(
                report,
                ensure_ascii=False,
                indent=2
            ))

            if not report["coverage_ok"]:
                raise ValueError("存在未覆盖的文本块")

            if not report["unique_chunk_ids"]:
                raise ValueError("存在重复Chunk ID")

            success.append(book_dir.name)

            print("\n教材知识切分完成！")
            print(f"输出目录：{book_dir}")

        except Exception as e:

            failed.append(book_dir.name)
            print(f"切分失败：{e}")

    print("\n" + "=" * 50)
    print("知识切分任务结束")
    print("=" * 50)

    print(f"成功：{len(success)}本")
    print(f"失败：{len(failed)}本")

    for name in failed:
        print(f"[失败] {name}")


if __name__ == "__main__":
    main()
