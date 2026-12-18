
import json

from src.config import PROCESSED_DIR
from src.quality_refiner import QualityRefiner


def main():

    print("=" * 50)
    print("ASKING 教材数据质量优化系统")
    print("=" * 50)

    refiner = QualityRefiner()

    for book_dir in sorted(PROCESSED_DIR.iterdir()):

        if not book_dir.is_dir():
            continue

        if not (
            book_dir / "cleaned_blocks.json"
        ).exists():
            continue

        print(f"\n正在优化：{book_dir.name}")

        report = refiner.refine_book(book_dir)

        print(json.dumps(
            report,
            ensure_ascii=False,
            indent=2
        ))

    print("\n数据质量优化完成！")


if __name__ == "__main__":
    main()
