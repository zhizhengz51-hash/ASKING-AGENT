
from src.config import BOOKS_DIR
from src.mineru_parser import MinerUParser


def main():

    print("=" * 50)
    print("ASKING 教材自动化解析系统")
    print("=" * 50)

    # 1. 查找所有PDF教材
    pdf_files = sorted(
        path for path in BOOKS_DIR.iterdir()
        if path.is_file()
        and not path.name.startswith("web_")
        and path.suffix.lower() == ".pdf"
    )

    if not pdf_files:

        print("未发现PDF教材")
        print(f"请将教材放入：{BOOKS_DIR}")

        return

    print(f"共发现{len(pdf_files)}本教材")

    for index, pdf in enumerate(pdf_files, start=1):

        print(f"{index}. {pdf.name}")

    # 2. 初始化解析器
    parser = MinerUParser()

    success = []
    failed = []

    # 3. 逐本解析教材
    for pdf in pdf_files:

        try:

            result_dir = parser.parse_book(pdf)

            success.append(pdf.name)

            print(f"结果保存在：{result_dir}")

        except Exception as e:

            failed.append((pdf.name, str(e)))

            print(f"教材处理失败：{pdf.name}")
            print(f"失败原因：{e}")

    # 4. 输出处理报告
    print("\n" + "=" * 50)
    print("教材解析任务结束")
    print("=" * 50)

    print(f"成功：{len(success)}本")
    print(f"失败：{len(failed)}本")

    for name in success:

        print(f"[成功] {name}")

    for name, error in failed:

        print(f"[失败] {name}：{error}")


if __name__ == "__main__":

    main()
