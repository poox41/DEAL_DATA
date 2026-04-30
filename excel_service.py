from __future__ import annotations

import json
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Tuple, Optional

import requests
import uvicorn
from fastapi import FastAPI, HTTPException, Query

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.cell.cell import MergedCell


# =========================
# Config
# =========================

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data_excel"
JOBS_DIR = DATA_DIR / "jobs"
OUT_DIR = DATA_DIR / "output"
TMP_DIR = DATA_DIR / "tmp"

for d in [JOBS_DIR, OUT_DIR, TMP_DIR]:
    d.mkdir(parents=True, exist_ok=True)

EXECUTOR = ThreadPoolExecutor(max_workers=2)

# ASR services 对外地址（必须是 Cloudflare 域名 or 可达 URL）
# ASR_BASE_URL = os.environ.get("ASR_BASE_URL", "https://bin-practitioner-stated-sunrise.trycloudflare.com").strip()
ASR_BASE_URL = os.environ.get("ASR_BASE_URL", "http://127.0.0.1:8000").strip()

# Excel 模板路径
TEMPLATE_PATH = os.environ.get("EXCEL_TEMPLATE_PATH", str(BASE_DIR / "1.xlsx"))

# 考试系统上传接口
UPLOAD_URL = os.environ.get("SOP_UPLOAD_URL", "http://14.103.223.101:6007/api/sop/upload").strip()

# curl 对齐：
# -F "files=@xxx.xls"
UPLOAD_FILE_FIELD = os.environ.get("SOP_UPLOAD_FILE_FIELD", "files").strip()

# -F "position=1" -F "file_type=sop"
UPLOAD_POSITION = os.environ.get("SOP_UPLOAD_POSITION", "1").strip()
UPLOAD_FILE_TYPE = os.environ.get("SOP_UPLOAD_FILE_TYPE", "sop").strip()

# 可选鉴权
UPLOAD_AUTH_HEADER = os.environ.get("SOP_UPLOAD_AUTH_HEADER", "").strip()


def now_ts() -> float:
    return time.time()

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
import re

def safe_filename(name: str, max_len: int = 80) -> str:
    """
    把标题变成安全的文件名：
    - 去非法字符
    - 控制长度
    """
    name = name.strip()
    name = re.sub(r'[\\/:*?"<>|]', "_", name)   # Windows / Linux 通杀
    name = re.sub(r"\s+", "_", name)
    return name[:max_len] or "SOP"


def fetch_asr_result(job_id: str, timeout_s: int = 120) -> Dict[str, Any]:
    """
    GET {ASR_BASE_URL}/api/v1/asr/jobs/{job_id}/result
    成功：{"message":"success","data":{...}}
    未完成：{"message":"not_ready",...}
    """
    url = f"{ASR_BASE_URL.rstrip('/')}/api/v1/asr/jobs/{job_id}/result"
    r = requests.get(url, timeout=timeout_s)
    if r.status_code != 200:
        raise RuntimeError(f"ASR result http {r.status_code}: {r.text[:300]}")
    payload = r.json()
    if payload.get("message") != "success":
        raise RuntimeError(f"ASR result not ready or failed: {payload}")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise RuntimeError(f"ASR result invalid payload: {payload}")
    return data


HEADER_KEYWORDS = {
    "stage": ["阶段"],
    "step_no": ["步骤序号", "步骤序", "步骤号", "序号", "编号", "NO", "No"],
    "work_point": ["作业点"],
    "task": ["作业事项任务", "作业事项", "任务"],
    "materials": ["所需材料物品等", "所需材料", "材料物品"],
    "action": ["具体做什么", "动作分解"],
    "criteria": ["做到什么程度", "数据定标"],
    "risk": ["特别风险", "风险"],
    "control": ["特别风险管控", "风险管控"],
}

def _norm_text(v: Any) -> str:
    """
    归一化单元格文字：去各种空白/换行/全角空格
    让 "步骤\n序号" -> "步骤序号"
    """
    if v is None:
        return ""
    s = str(v)
    s = s.replace("\u3000", " ")
    s = re.sub(r"\s+", "", s)
    return s

def find_header_row_and_cols(ws: Worksheet) -> Tuple[int, Dict[str, int]]:
    """
    针对模板：表头是“多行 + 合并”的，
    扫描前 80 行，选“命中字段最多”的那一行作为真实字段行。
    """
    max_scan_rows = min(80, ws.max_row)
    max_scan_cols = min(200, ws.max_column)

    best_row: Optional[int] = None
    best_hits = 0
    best_col_map: Dict[str, int] = {}

    for r in range(1, max_scan_rows + 1):
        col_map: Dict[str, int] = {}
        hits = 0

        for c in range(1, max_scan_cols + 1):
            raw = ws.cell(r, c).value
            txt = _norm_text(raw)
            if not txt:
                continue

            for key, aliases in HEADER_KEYWORDS.items():
                if key in col_map:
                    continue
                for a in aliases:
                    if _norm_text(a) and _norm_text(a) in txt:
                        col_map[key] = c
                        hits += 1
                        break

        # 至少命中 3 个字段才可能是表头
        if hits >= 3 and hits > best_hits:
            best_hits = hits
            best_row = r
            best_col_map = col_map

    if best_row is None:
        raise RuntimeError("无法在模板中找到字段表头行（命中数不足）。请确认模板格式。")

    if "step_no" not in best_col_map:
        # 再兜底：在 best_row 上找包含 “序号/编号/NO” 的列
        for c in range(1, max_scan_cols + 1):
            txt = _norm_text(ws.cell(best_row, c).value)
            if ("序号" in txt) or ("编号" in txt) or ("NO" in txt.upper()):
                best_col_map["step_no"] = c
                break

    if "step_no" not in best_col_map:
        raise RuntimeError("模板未识别到“步骤序号/序号/编号/NO”等列")

    return best_row, best_col_map

def copy_row_style(ws: Worksheet, src_row: int, dst_row: int, max_col: int) -> None:
    """
    拷贝样式，跳过 MergedCell（只读）
    """
    for c in range(1, max_col + 1):
        src = ws.cell(src_row, c)
        dst = ws.cell(dst_row, c)

        if isinstance(dst, MergedCell):
            continue

        if src.has_style:
            dst._style = src._style
        dst.number_format = src.number_format

def write_keywords_to_template(template_path: Path, out_path: Path, parsed: Dict[str, Any]) -> None:
    if not template_path.exists():
        raise RuntimeError(f"模板不存在: {template_path}")

    wb = load_workbook(template_path)
    ws = wb.active

    header_row, col = find_header_row_and_cols(ws)
    data_start_row = header_row + 1

    keywords: List[Dict[str, Any]] = parsed.get("keywords") or []
    if not isinstance(keywords, list) or not keywords:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        wb.save(out_path)
        return

    # 用模板第一条数据行作为样式源（若该行是空行也没关系）
    style_src_row = data_start_row
    max_col = min(200, ws.max_column)

    def setv(row: int, key: str, value: str) -> None:
        """
        写入单元格：
        - 普通单元格：直接写
        - 合并单元格的非左上角：自动写到合并区域左上角
        """
        if key not in col:
            return
        c = col.get(key)
        if not c:
            return

        cell = ws.cell(row, c)
        if isinstance(cell, MergedCell):
            coord = cell.coordinate
            for rng in ws.merged_cells.ranges:
                if coord in rng:
                    ws.cell(rng.min_row, rng.min_col).value = value
                    return
            return

        cell.value = value

    for i, it in enumerate(keywords, 1):
        r = data_start_row + (i - 1)

        # 复制样式（避免模板格式丢失）
        copy_row_style(ws, style_src_row, r, max_col)

        kw = str(it.get("keyword", "") or "").strip()
        desc = str(it.get("desc", "") or "").strip()

        step_no = f"T{i}"

        # stage：尽量不脑补，靠 keyword 后缀识别
        stage = ""
        for suf in ["准备", "操作", "检查", "记录", "注意", "结束", "目的", "参数", "设备", "材料", "判定", "异常", "交接", "介绍"]:
            if kw.endswith(suf):
                stage = suf
                break

        work_point = kw or f"步骤{i}"

        # task：desc 第一短句
        task = desc
        if "。" in task:
            task = task.split("。")[0].strip() + "。"
        if len(task) > 28:
            task = task[:28] + "…"

        # action：直接使用 desc（不瞎编）
        action = desc

        # criteria/risk/control：目前没有可靠来源 -> 留空
        criteria = ""
        risk = ""
        control = ""

        # 写入（注意 key 必须与 HEADER_KEYWORDS 一致）
        setv(r, "stage", stage)
        setv(r, "step_no", step_no)
        setv(r, "work_point", work_point)
        setv(r, "task", task)
        setv(r, "materials", "")
        setv(r, "action", action)
        setv(r, "criteria", criteria)
        setv(r, "risk", risk)
        setv(r, "control", control)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)


def upload_excel(xlsx_path: Path, timeout_s: int = 120) -> Dict[str, Any]:
    """
    curl 对齐：
    -F "files=@xxx.xls"
    -F "position=1"
    -F "file_type=sop"
    """
    if not xlsx_path.exists():
        raise RuntimeError(f"xlsx not found: {xlsx_path}")

    headers: Dict[str, str] = {}
    if UPLOAD_AUTH_HEADER:
        headers["Authorization"] = UPLOAD_AUTH_HEADER

    with xlsx_path.open("rb") as f:
        files = {
            UPLOAD_FILE_FIELD: (
                xlsx_path.name,
                f,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        }
        data = {
            "position": str(UPLOAD_POSITION),
            "file_type": str(UPLOAD_FILE_TYPE),
        }
        r = requests.post(UPLOAD_URL, files=files, data=data, headers=headers, timeout=timeout_s)

    resp_text = r.text
    try:
        resp_json = r.json()
    except Exception:
        resp_json = None

    return {"http_status": r.status_code, "text": resp_text[:2000], "json": resp_json}

def run_excel_pipeline(task_id: str, job_id: str) -> None:
    try:
        update_job(
            task_id,
            status="running",
            excel_done=False,
            upload_done=False,
            error="",
            progress="starting",
            upload_resp={},
        )

        # 1) fetch asr
        parsed = fetch_asr_result(job_id)
        update_job(task_id, progress="fetched_asr")

        # 2) gen excel
        template = Path(TEMPLATE_PATH)
        
        title = parsed.get("title") or ""
        safe_name = safe_filename(title)

        if not safe_name:
            safe_name = job_id

        out_xlsx = OUT_DIR / f"{safe_name}.xlsx"

        write_keywords_to_template(template, out_xlsx, parsed)
        update_job(task_id, excel_done=True, excel_path=str(out_xlsx), progress="excel_done")

        # 3) upload
        up = upload_excel(out_xlsx)
        update_job(task_id, upload_resp=up, progress="upload_called")

        if up.get("http_status") != 200:
            raise RuntimeError(f"upload failed: {up}")

        update_job(task_id, upload_done=True, progress="upload_done", status="succeeded")

    except Exception as e:
        update_job(task_id, status="failed", error=repr(e), progress="failed")



app = FastAPI(title="ASR->Excel Upload Service", version="1.0.0")

@app.get("/health")
def health_check():
    """
    健康检查端点
    """
    return {"status": "healthy", "services": "excel-services"}

@app.get("/api/v1/excel/jobs")
def create_excel_job(job_id: str = Query(..., description="视频解析的 Job_Id（ASRJOB_xxx）")):
    task_id = "EXCELJOB_" + uuid.uuid4().hex[:16]

    job = {
        "task_id": task_id,
        "job_id": job_id,
        "status": "queued",
        "excel_done": False,
        "upload_done": False,
        "excel_path": "",
        "upload_resp": {},
        "progress": "",
        "error": "",
        "created_at": now_ts(),
        "updated_at": now_ts(),
        "config": {
            "asr_base_url": ASR_BASE_URL,
            "template_path": TEMPLATE_PATH,
            "upload_url": UPLOAD_URL,
            "upload_file_field": UPLOAD_FILE_FIELD,
            "upload_position": UPLOAD_POSITION,
            "upload_file_type": UPLOAD_FILE_TYPE,
        },
    }
    save_job(task_id, job)

    EXECUTOR.submit(run_excel_pipeline, task_id, job_id)

    return {"code": 200, "message": "success", "data": {"task_id": task_id, "status": "queued"}}

@app.get("/api/v1/excel/jobs/{task_id}/status")
def get_excel_status(task_id: str):
    try:
        job = load_job(task_id)
        return {
            "code": 200,
            "message": "success",
            "data": {
                "task_id": job["task_id"],
                "job_id": job["job_id"],
                "status": job["status"],
                "excel_done": bool(job.get("excel_done", False)),
                "upload_done": bool(job.get("upload_done", False)),
                "error": job.get("error", ""),
                "created_at": job.get("created_at"),
                "updated_at": job.get("updated_at"),
            },
        }
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="task_id not found")

@app.get("/api/v1/excel/jobs/{task_id}/debug")
def debug_excel_job(task_id: str):
    try:
        job = load_job(task_id)
        return {"code": 200, "message": "success", "data": job}
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="task_id not found")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)
