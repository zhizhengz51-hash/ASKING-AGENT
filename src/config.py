
import os
from pathlib import Path
from dotenv import load_dotenv

# =====================================
# 1. 项目根目录
# =====================================

ROOT_DIR = Path(__file__).resolve().parent.parent

load_dotenv(ROOT_DIR / ".env")


# =====================================
# 2. 文件路径配置
# =====================================

DATA_DIR = ROOT_DIR / "data"

BOOKS_DIR = DATA_DIR / "books"
PARSED_DIR = DATA_DIR / "parsed"
TEMP_DIR = DATA_DIR / "temp"
PROCESSED_DIR = DATA_DIR / "processed"
VECTOR_DB_DIR = DATA_DIR / "vector_db"

for directory in [
    BOOKS_DIR,
    PARSED_DIR,
    TEMP_DIR,
    PROCESSED_DIR,
    VECTOR_DB_DIR
]:
    directory.mkdir(parents=True, exist_ok=True)


# =====================================
# 3. 阿里云百炼配置
# =====================================

DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY")

LLM_MODEL = os.getenv(
    "LLM_MODEL", "qwen-plus"
)

EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL", "text-embedding-v4"
)

RERANK_MODEL = os.getenv(
    "RERANK_MODEL",
    "qwen3-rerank"
)


# =====================================
# 4. MinerU配置
# =====================================

MINERU_API_TOKEN = os.getenv("MINERU_API_TOKEN")

MINERU_BASE_URL = os.getenv(
    "MINERU_BASE_URL",
    "https://mineru.net/api/v4"
)

MINERU_MODEL = os.getenv(
    "MINERU_MODEL", "vlm"
)

# 每个PDF分片的最大页数
PDF_BATCH_PAGES = 100

# 任务查询间隔（秒）
POLL_INTERVAL = 10

# 单个任务最大等待时间（秒）
MAX_WAIT_TIME = 3600

# 最大下载重试次数
MAX_RETRIES = 5


# =====================================
# 5. RAG参数配置
# =====================================

CHUNK_SIZE = 600

CHUNK_OVERLAP = 100

TOP_K = 5

COLLECTION_NAME = "textbook_knowledge"

# =====================================
# Embedding与向量数据库配置
# =====================================

EMBEDDING_BATCH_SIZE = 10

EMBEDDING_DIMENSION = 1024

EMBEDDING_MAX_CHARS = 1000

EMBEDDING_RETRIES = 3

EMBEDDING_RETRY_DELAY = 5

# =====================================
# 混合检索配置
# =====================================

VECTOR_CANDIDATE_K = 20

BM25_CANDIDATE_K = 20

HYBRID_TOP_K = 5

RRF_K = 60

VECTOR_WEIGHT = 1.0

BM25_WEIGHT = 1.0

# Rerank重排序配置

RERANK_CANDIDATE_K = 20

RERANK_TOP_K = 5

RERANK_RETRIES = 3

RERANK_RETRY_DELAY = 5