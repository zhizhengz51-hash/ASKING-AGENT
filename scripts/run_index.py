
import hashlib
import json

from langchain_text_splitters import (
    RecursiveCharacterTextSplitter
)

from src.config import (
    PROCESSED_DIR,
    EMBEDDING_BATCH_SIZE,
    EMBEDDING_MAX_CHARS,
    EMBEDDING_MODEL,
    EMBEDDING_DIMENSION
)

from src.embedding_service import EmbeddingService
from src.vector_store import VectorStore
from src.mineru_parser import load_json, save_json


# =====================================
# 1. 向量化前预处理
# =====================================

def prepare_chunks(chunks):

    prepared = []

    for chunk in chunks:

        content = chunk["content"].strip()

        if not content:
            continue

        context = "\n".join(dict.fromkeys(
            chunk.get(key, "")
            for key in [
                "book_name",
                "chapter",
                "section",
                "subsection",
                "topic"
            ]
            if chunk.get(key)
        ))

        context = context[:300]

        available_chars = (
            EMBEDDING_MAX_CHARS
            - len(context)
            - 2
        )

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=available_chars,
            chunk_overlap=80,
            separators=[
                "\n\n",
                "\n",
                "。",
                "；",
                " | ",
                "，",
                " ",
                ""
            ]
        )

        if len(content) > available_chars:

            parts = splitter.split_text(content)

        else:

            parts = [content]

        for index, part in enumerate(parts):

            record = dict(chunk)

            record["parent_chunk_id"] = (
                chunk["chunk_id"]
            )

            record["part_index"] = index + 1

            record["part_count"] = len(parts)

            record["content"] = part

            record["char_count"] = len(part)

            record["embedding_text"] = (
                context + "\n\n" + part
            ).strip()

            # 根据实际向量化内容生成稳定ID
            # 文本或章节信息发生变化时更新ID

            digest = hashlib.sha256(
                record["embedding_text"].encode(
                    "utf-8"
                )
            ).hexdigest()[:16]

            record["chunk_id"] = (
                f"{chunk['chunk_id']}"
                f"_p{index + 1:03d}_{digest}"
            )

            prepared.append(record)

    return prepared


# =====================================
# 2. 单本教材入库
# =====================================

def index_book(book_dir, embedding, store):

    chunks = load_json(
        book_dir / "chunks.json"
    )

    chunking_report = load_json(
        book_dir / "chunking_report.json"
    )

    if not chunking_report["coverage_ok"]:
        raise ValueError("教材切分覆盖检查未通过")

    if not chunking_report["unique_chunk_ids"]:
        raise ValueError("存在重复Chunk ID")

    prepared = prepare_chunks(chunks)

    if not prepared:
        raise ValueError("没有可入库的知识片段")

    book_id = prepared[0]["book_id"]

    existing = store.existing_ids(book_id)

    expected = {
        chunk["chunk_id"]
        for chunk in prepared
    }

    if len(expected) != len(prepared):
        raise ValueError("预处理后存在重复ID")

    pending = [
        chunk
        for chunk in prepared
        if chunk["chunk_id"] not in existing
    ]

    print(f"原始Chunk数量：{len(chunks)}")
    print(f"预处理后数量：{len(prepared)}")
    print(f"已经入库：{len(expected & existing)}")
    print(f"本次待入库：{len(pending)}")

    total = len(pending)

    # 保存实际用于入库的知识片段

    save_json(
        prepared,
        book_dir / "index_chunks.json"
    )

    # 分批向量化并立即保存

    for start in range(
        0, total, EMBEDDING_BATCH_SIZE
    ):

        batch = pending[
            start:start + EMBEDDING_BATCH_SIZE
        ]

        texts = [
            chunk["embedding_text"]
            for chunk in batch
        ]

        vectors = embedding.embed_batch(texts)

        store.add_chunks(batch, vectors)

        completed = min(
            start + len(batch), total
        )

        print(
            f"向量化并入库："
            f"{completed}/{total} "
            f"({completed / total:.1%})"
        )

    # 新版本全部入库后，再删除旧版本片段

    current = store.existing_ids(book_id)

    missing = expected - current

    if missing:
        raise ValueError("部分知识片段未成功入库")

    stale = current - expected

    if stale:
        store.delete_ids(stale)

    final_ids = store.existing_ids(book_id)

    report = {
        "book_id": book_id,
        "book_name": prepared[0]["book_name"],
        "embedding_model": EMBEDDING_MODEL,
        "embedding_dimension": EMBEDDING_DIMENSION,
        "original_chunks": len(chunks),
        "prepared_chunks": len(prepared),
        "newly_indexed": len(pending),
        "reused_chunks": len(expected & existing),
        "removed_stale_chunks": len(stale),
        "indexed_chunks": len(final_ids),
        "database_total": store.count(),
        "index_complete": final_ids == expected
    }

    save_json(
        report,
        book_dir / "indexing_report.json"
    )

    print(json.dumps(
        report,
        ensure_ascii=False,
        indent=2
    ))

    if not report["index_complete"]:
        raise ValueError("数据库完整性检查失败")

    print("教材向量化及入库完成！")


# =====================================
# 3. 主程序
# =====================================

def main():

    print("=" * 50)
    print("ASKING 教材向量知识库构建系统")
    print("=" * 50)

    embedding = EmbeddingService()
    store = VectorStore()

    success = []
    failed = []

    for book_dir in sorted(PROCESSED_DIR.iterdir()):
        if book_dir.name.startswith("web_"):
            continue

        if not book_dir.is_dir():
            continue

        if not (book_dir / "chunks.json").exists():
            continue

        print(f"\n正在处理：{book_dir.name}")

        try:

            index_book(
                book_dir,
                embedding,
                store
            )

            success.append(book_dir.name)

        except Exception as e:

            failed.append(book_dir.name)

            print(f"入库失败：{e}")

    print("\n" + "=" * 50)
    print("知识库构建任务结束")
    print("=" * 50)

    print(f"成功：{len(success)}本")
    print(f"失败：{len(failed)}本")
    print(f"数据库总记录数：{store.count()}")

    for name in failed:
        print(f"[失败] {name}")


if __name__ == "__main__":

    main()
