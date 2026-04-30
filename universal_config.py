from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "universal_data"
JOBS_DIR = DATA_DIR / "jobs"
OUT_DIR = DATA_DIR / "output"
TMP_DIR = DATA_DIR / "tmp"

for d in [JOBS_DIR, OUT_DIR, TMP_DIR]:
    d.mkdir(parents=True, exist_ok=True)

EXECUTOR_WORKERS = 2

ASR_BASE_URL = os.environ.get("ASR_BASE_URL", "http://localhost:8000").strip()
LLM_BASE_URL = os.environ.get("TRAIN_LLM_ENDPOINT", "http://14.103.150.201:40052").strip()
LLM_MODEL = os.environ.get("DATAPREP_LLM_MODEL", "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B").strip()

# 新增上传配置
UPLOAD_URL = os.environ.get("SOP_UPLOAD_URL", "http://14.103.223.101:6007/api/sop/upload").strip()
UPLOAD_FILE_FIELD = os.environ.get("SOP_UPLOAD_FILE_FIELD", "files").strip()
UPLOAD_POSITION = os.environ.get("SOP_UPLOAD_POSITION", "1").strip()
UPLOAD_FILE_TYPE = os.environ.get("SOP_UPLOAD_FILE_TYPE", "sop").strip()
UPLOAD_AUTH_HEADER = os.environ.get("SOP_UPLOAD_AUTH_HEADER", "").strip()
UPLOAD_ENABLED = os.environ.get("SOP_UPLOAD_ENABLED", "true").lower() == "true"


def now_ts() -> float:
    return time.time()


def safe_filename(name: str, max_len: int = 80) -> str:
    """生成安全的文件名"""
    name = name.strip()
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    name = re.sub(r"\s+", "_", name)
    return name[:max_len] or "Universal_Table"


# 为了向后兼容，添加 save_filename 作为别名
save_filename = safe_filename


def job_path(task_id: str) -> Path:
    return JOBS_DIR / f"{task_id}.json"


def save_job(task_id: str, data: Dict[str, Any]) -> None:
    job_path(task_id).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_job(task_id: str) -> Dict[str, Any]:
    p = job_path(task_id)
    if not p.exists():
        raise FileNotFoundError(task_id)
    return json.loads(p.read_text(encoding="utf-8"))


def update_job(task_id: str, **fields) -> None:
    job = load_job(task_id)
    job.update(fields)
    job["updated_at"] = now_ts()
    save_job(task_id, job)