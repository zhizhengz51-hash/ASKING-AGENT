
import json
import time
import hashlib
import zipfile
import shutil

from pathlib import Path

import requests
import pymupdf

from src.config import (
    BOOKS_DIR,
    PARSED_DIR,
    TEMP_DIR,
    MINERU_API_TOKEN,
    MINERU_BASE_URL,
    MINERU_MODEL,
    PDF_BATCH_PAGES,
    POLL_INTERVAL,
    MAX_WAIT_TIME,
    MAX_RETRIES
)


# =====================================
# 1. 基础工具函数
# =====================================

def save_json(data, path):
    """安全保存JSON文件"""

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    temp_path = path.with_suffix(path.suffix + ".tmp")

    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    temp_path.replace(path)


def load_json(path):
    """读取JSON文件"""

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_file_hash(path):
    """计算文件指纹，判断教材是否发生变化"""

    sha256 = hashlib.sha256()

    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


# =====================================
# 2. MinerU解析器
# =====================================

class MinerUParser:

    def __init__(self):

        if not MINERU_API_TOKEN:
            raise ValueError("未配置MinerU API Token")

        self.base_url = MINERU_BASE_URL.rstrip("/")

        self.headers = {
            "Authorization": f"Bearer {MINERU_API_TOKEN}",
            "Content-Type": "application/json"
        }

    # =================================
    # 3. 检查API响应
    # =================================

    def check_response(self, response):

        response.raise_for_status()

        result = response.json()

        if result.get("code") != 0:
            raise RuntimeError(
                f"MinerU API错误：{result.get('msg')}"
            )

        return result["data"]

    # =================================
    # 4. 自动拆分PDF
    # =================================

    def split_pdf(self, pdf_path, work_dir):

        work_dir.mkdir(parents=True, exist_ok=True)

        parts = []

        with pymupdf.open(pdf_path) as source:

            total_pages = len(source)

            print(f"教材总页数：{total_pages}")

            for index, start in enumerate(
                range(0, total_pages, PDF_BATCH_PAGES)
            ):

                end = min(
                    start + PDF_BATCH_PAGES,
                    total_pages
                )

                part_path = (
                    work_dir / f"part_{index + 1:03d}.pdf"
                )

                if not part_path.exists():

                    temp_pdf = part_path.with_suffix(".tmp.pdf")

                    with pymupdf.open() as part:

                        part.insert_pdf(
                            source,
                            from_page=start,
                            to_page=end - 1
                        )

                        part.save(temp_pdf)

                    temp_pdf.replace(part_path)

                parts.append({
                    "index": index + 1,
                    "path": str(part_path),
                    "start_page": start,
                    "end_page": end,
                    "page_count": end - start
                })

                print(
                    f"分片{index + 1}："
                    f"第{start + 1}至{end}页"
                )

        return parts

    # =================================
    # 5. 申请上传地址
    # =================================

    def request_upload_url(self, pdf_path):

        payload = {
            "files": [
                {
                    "name": pdf_path.name,
                    "is_ocr": True
                }
            ],
            "model_version": MINERU_MODEL,
            "enable_formula": True,
            "enable_table": True,
            "language": "ch"
        }

        response = requests.post(
            f"{self.base_url}/file-urls/batch",
            headers=self.headers,
            json=payload,
            timeout=60
        )

        data = self.check_response(response)

        return data["batch_id"], data["file_urls"][0]

    # =================================
    # 6. 上传PDF
    # =================================

    def upload_pdf(self, pdf_path, upload_url):

        print("正在上传PDF……")

        with open(pdf_path, "rb") as f:

            response = requests.put(
                upload_url,
                data=f,
                timeout=(30, 300)
            )

        response.raise_for_status()

        print("PDF上传成功")

    # =================================
    # 7. 查询解析状态
    # =================================

    def wait_for_result(self, batch_id):

        start_time = time.monotonic()

        while True:

            if time.monotonic() - start_time > MAX_WAIT_TIME:
                raise TimeoutError("MinerU解析等待超时")

            try:

                response = requests.get(
                    f"{self.base_url}/extract-results/batch/{batch_id}",
                    headers=self.headers,
                    timeout=60
                )

                data = self.check_response(response)

            except requests.exceptions.RequestException as e:

                print(f"查询失败，稍后重试：{e}")
                time.sleep(POLL_INTERVAL)
                continue

            results = data.get("extract_result", [])

            if not results:

                time.sleep(POLL_INTERVAL)
                continue

            result = results[0]

            state = result.get("state")

            print(f"当前状态：{state}")

            progress = result.get("extract_progress", {})

            if progress:

                print(
                    f"解析进度："
                    f"{progress.get('extracted_pages', 0)}"
                    f"/{progress.get('total_pages', 0)}"
                )

            if state == "done":

                print("解析成功")

                return result["full_zip_url"]

            if state == "failed":

                raise RuntimeError(
                    result.get("err_msg", "解析失败")
                )

            time.sleep(POLL_INTERVAL)

    # =================================
    # 8. 下载解析结果
    # =================================

    def download_result(self, download_url, zip_path):

        zip_path.parent.mkdir(parents=True, exist_ok=True)

        temp_path = zip_path.with_suffix(".zip.part")

        for attempt in range(1, MAX_RETRIES + 1):

            try:

                print(f"正在下载，第{attempt}次尝试……")

                with requests.get(
                    download_url,
                    stream=True,
                    timeout=(30, 300)
                ) as response:

                    response.raise_for_status()

                    with open(temp_path, "wb") as f:

                        for chunk in response.iter_content(
                            chunk_size=65536
                        ):

                            if chunk:
                                f.write(chunk)

                with zipfile.ZipFile(temp_path, "r") as z:

                    if z.testzip() is not None:
                        raise zipfile.BadZipFile("ZIP校验失败")

                temp_path.replace(zip_path)

                print("下载成功")

                return

            except (
                requests.exceptions.RequestException,
                zipfile.BadZipFile
            ) as e:

                print(f"下载失败：{e}")

                temp_path.unlink(missing_ok=True)

                if attempt == MAX_RETRIES:
                    raise

                time.sleep(attempt * 5)

    # =================================
    # 9. 解压结果
    # =================================

    def extract_result(self, zip_path, extract_dir):

        extract_dir.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(zip_path, "r") as z:

            for member in z.infolist():

                target = (
                    extract_dir / member.filename
                ).resolve()

                if not target.is_relative_to(
                    extract_dir.resolve()
                ):

                    raise ValueError("压缩包包含异常路径")

            z.extractall(extract_dir)

        print("解压成功")

    # =================================
    # 10. 解析单个PDF分片
    # =================================

    def parse_part(self, part, part_dir):

        part_dir.mkdir(parents=True, exist_ok=True)

        state_path = part_dir / "state.json"
        zip_path = part_dir / "result.zip"
        extract_dir = part_dir / "result"

        state = (
            load_json(state_path)
            if state_path.exists()
            else {}
        )

        existing = list(
            extract_dir.rglob("*_content_list.json")
        )

        if state.get("status") == "completed" and existing:

            print("该分片已完成，跳过解析")

            return existing[0]

        pdf_path = Path(part["path"])

        # 已下载的ZIP可以直接恢复解压
        if not zip_path.exists():

            # 已上传的任务无需重新提交
            if state.get("status") == "uploaded":

                batch_id = state["batch_id"]

                print(f"恢复历史任务：{batch_id}")

            else:

                batch_id, upload_url = (
                    self.request_upload_url(pdf_path)
                )

                print(f"任务ID：{batch_id}")

                self.upload_pdf(pdf_path, upload_url)

                state = {
                    "batch_id": batch_id,
                    "status": "uploaded"
                }

                save_json(state, state_path)

            download_url = self.wait_for_result(batch_id)

            self.download_result(
                download_url,
                zip_path
            )

        self.extract_result(zip_path, extract_dir)

        content_files = list(
            extract_dir.rglob("*_content_list.json")
        )

        if len(content_files) != 1:

            raise FileNotFoundError(
                "未找到唯一的content_list.json"
            )

        state["status"] = "completed"

        save_json(state, state_path)

        return content_files[0]

    # =================================
    # 11. 修正图片路径
    # =================================

    def rewrite_image_paths(
        self, obj, source_dir, book_dir
    ):

        if isinstance(obj, dict):

            for key, value in obj.items():

                if (
                    isinstance(value, str)
                    and value.startswith("images/")
                ):

                    image_path = source_dir / value

                    if image_path.is_file():

                        obj[key] = image_path.relative_to(
                            book_dir
                        ).as_posix()

                else:

                    self.rewrite_image_paths(
                        value, source_dir, book_dir
                    )

        elif isinstance(obj, list):

            for item in obj:

                self.rewrite_image_paths(
                    item, source_dir, book_dir
                )

    # =================================
    # 12. 合并所有分片
    # =================================

    def merge_results(self, results, book_dir):

        merged_content = []
        merged_markdown = []

        for part, content_path in results:

            content = load_json(content_path)

            if not isinstance(content, list):
                raise ValueError("解析结果格式异常")

            offset = part["start_page"]

            for item in content:

                if "page_idx" not in item:
                    raise ValueError("内容块缺少页码")

                local_page = item["page_idx"]

                if not 0 <= local_page < part["page_count"]:
                    raise ValueError("分片页码超出范围")

                # 恢复原始PDF零基页码
                item["page_idx"] = local_page + offset

                # 保存从1开始的实际PDF页码
                item["pdf_page"] = item["page_idx"] + 1

                item["part_index"] = part["index"]

                self.rewrite_image_paths(
                    item,
                    content_path.parent,
                    book_dir
                )

                merged_content.append(item)

            md_path = content_path.parent / "full.md"

            if md_path.exists():

                md = md_path.read_text(encoding="utf-8")

                relative_dir = (
                    md_path.parent.relative_to(book_dir)
                    .as_posix()
                )

                md = md.replace(
                    "](images/",
                    f"]({relative_dir}/images/"
                )

                merged_markdown.append(md)

        save_json(
            merged_content,
            book_dir / "content_list.json"
        )

        if merged_markdown:

            (book_dir / "full.md").write_text(
                "\n\n".join(merged_markdown),
                encoding="utf-8"
            )

        print(f"合并完成，共{len(merged_content)}个内容块")

        return len(merged_content)

    # =================================
    # 13. 解析整本教材
    # =================================

    def parse_book(self, pdf_path):

        pdf_path = Path(pdf_path)

        print("\n" + "=" * 50)
        print(f"开始处理教材：{pdf_path.name}")
        print("=" * 50)

        file_hash = get_file_hash(pdf_path)

        book_id = f"{pdf_path.stem}_{file_hash[:12]}"

        book_dir = PARSED_DIR / book_id
        work_dir = TEMP_DIR / book_id

        book_dir.mkdir(parents=True, exist_ok=True)

        metadata_path = book_dir / "metadata.json"

        if metadata_path.exists():

            metadata = load_json(metadata_path)

            if (
                metadata.get("status") == "completed"
                and (book_dir / "content_list.json").exists()
            ):

                print("教材已完成解析，跳过")

                return book_dir

        parts = self.split_pdf(pdf_path, work_dir)

        metadata = {
            "book_id": book_id,
            "book_name": pdf_path.stem,
            "source_file": pdf_path.name,
            "file_hash": file_hash,
            "total_pages": sum(
                part["page_count"] for part in parts
            ),
            "total_parts": len(parts),
            "status": "processing"
        }

        save_json(metadata, metadata_path)

        results = []

        for part in parts:

            print(
                f"\n正在处理分片"
                f"{part['index']}/{len(parts)}"
            )

            part_dir = (
                book_dir / f"part_{part['index']:03d}"
            )

            content_path = self.parse_part(
                part, part_dir
            )

            results.append((part, content_path))

        block_count = self.merge_results(
            results, book_dir
        )

        metadata["status"] = "completed"
        metadata["total_blocks"] = block_count

        save_json(metadata, metadata_path)

        # 全部成功后清理临时PDF
        if work_dir.exists():
            shutil.rmtree(work_dir)

        print("\n整本教材解析完成！")
        print(f"结果目录：{book_dir}")

        return book_dir
