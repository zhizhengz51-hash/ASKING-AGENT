
from src.config import PARSED_DIR
from src.text_processor import TextProcessor
from src.mineru_parser import load_json


def main():

    print("=" * 50)
    print("ASKING 教材数据清洗系统")
    print("=" * 50)

    processor = TextProcessor()

    book_dirs = sorted(
        path for path in PARSED_DIR.iterdir()
        if path.is_dir()
        and (path / "metadata.json").exists()
        and (path / "content_list.json").exists()
    )

    if not book_dirs:

        print("没有发现已解析的教材")

        return

    success = []
    failed = []

    for book_dir in book_dirs:

        try:

            metadata = load_json(
                book_dir / "metadata.json"
            )

            if metadata.get("status") != "completed":

                print(f"跳过未完成教材：{book_dir.name}")

                continue

            processor.process_book(book_dir)

            success.append(book_dir.name)

        except Exception as e:

            failed.append(book_dir.name)

            print(f"处理失败：{book_dir.name}")
            print(f"错误原因：{e}")

    print("\n" + "=" * 50)
    print("数据清洗任务结束")
    print("=" * 50)

    print(f"成功：{len(success)}本")
    print(f"失败：{len(failed)}本")


if __name__ == "__main__":

    main()
