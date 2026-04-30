import sys
import json
import shutil
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import uvicorn
from fastapi import FastAPI, File, UploadFile, HTTPException, Query

from services.asr_engine import ASREngine
# 导入专业术语管理路由
from services.glossary_router import router as glossary_router

# 导入文本矫正智能体相关模块
from services.refine_agent import RefineAgentService
from tools.glossary_tool import GlossaryManager
from models.schemas import ASRSegment
from core.logging import get_logger
from core.config import settings

# 创建日志记录器
logger = get_logger(__name__)

# 初始化全局词汇管理器和矫正智能体
_glossary_mgr = GlossaryManager()
_refine_agent = None

# 懒加载矫正智能体
def get_refine_agent():
    """获取文本矫正智能体实例"""
    global _refine_agent
    if _refine_agent is None:
        try:
            logger.info("初始化文本矫正智能体")
            _refine_agent = RefineAgentService(_glossary_mgr)
            logger.info("文本矫正智能体初始化成功")
        except Exception as e:
            logger.error(f"文本矫正智能体初始化失败: {e}", exc_info=True)
            raise
    return _refine_agent

# -------------------------
# Config
# -------------------------

BASE_DIR = Path(__file__).resolve().parent

# 使用settings中的DATA_DIR
UPLOAD_DIR = settings.DATA_DIR / "uploads"
JOBS_DIR = settings.DATA_DIR / "jobs"
ASR_DIR = settings.DATA_DIR / "asr"
RESULT_DIR = settings.DATA_DIR / "results"
TMP_DIR = settings.DATA_DIR / "tmp"

for d in [UPLOAD_DIR, JOBS_DIR, ASR_DIR, RESULT_DIR, TMP_DIR]:
    d.mkdir(parents=True, exist_ok=True)

EXECUTOR = ThreadPoolExecutor(max_workers=settings.ASR_MAX_WORKERS)  # 使用环境变量配置并发数

KEYWORD_SCRIPT = BASE_DIR / "services/asr_to_llm_service.py"

# ffmpeg 检查
def ensure_ffmpeg():
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found. Please install ffmpeg and ensure it is in PATH.")

# -------------------------
# ASR (faster-whisper)
# -------------------------

@dataclass
class ASRConfig:
    model: str = settings.WHISPER_MODEL
    language: Optional[str] = "zh"
    vad_filter: bool = True
    device: str = "auto"
    compute_type: str = "auto"


def extract_wav(video_path: Path, wav_path: Path, sr: int = 16000) -> None:
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vn",
        "-ac", "1",
        "-ar", str(sr),
        "-f", "wav",
        str(wav_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def asr_transcribe(wav_path: Path, model_name: str = settings.WHISPER_MODEL) -> Dict[str, Any]:
    import whisper

    model = whisper.load_model(model_name)  # 这里会用 ~/.cache/whisper
    result = model.transcribe(str(wav_path), language="zh", verbose=False)

    segs = []
    for s in result.get("segments", []) or []:
        segs.append({
            "start": float(s["start"]),
            "end": float(s["end"]),
            "text": (s["text"] or "").strip(),
        })

    duration = float(segs[-1]["end"]) if segs else 0.0
    return {
        "audio": str(wav_path),
        "language": result.get("language", None),
        "duration": duration,
        "segments": segs,
    }



def save_asr_outputs(asr: Dict[str, Any], out_json: Path, out_txt: Path) -> None:
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_txt.parent.mkdir(parents=True, exist_ok=True)

    out_json.write_text(json.dumps(asr, ensure_ascii=False, indent=2), encoding="utf-8")
    text = "\n".join([s["text"] for s in asr.get("segments", []) if s.get("text")])
    out_txt.write_text(text, encoding="utf-8")


# -------------------------
# Job store
# -------------------------

def job_path(job_id: str) -> Path:
    return JOBS_DIR / f"{job_id}.json"

def result_path(job_id: str) -> Path:
    return RESULT_DIR / f"{job_id}.jump.json"

def now_ts() -> float:
    return time.time()

def save_job(job_id: str, data: Dict[str, Any]) -> None:
    p = job_path(job_id)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def load_job(job_id: str) -> Dict[str, Any]:
    p = job_path(job_id)
    if not p.exists():
        raise FileNotFoundError(job_id)
    return json.loads(p.read_text(encoding="utf-8"))

def update_job(job_id: str, **fields) -> None:
    job = load_job(job_id)
    job.update(fields)
    job["updated_at"] = now_ts()
    save_job(job_id, job)


# -------------------------
# Pipeline worker
# -------------------------

def run_pipeline(job_id: str, video_file: Path, min_k: int, max_k: int, chunk_s: float) -> None:

    try:
        update_job(job_id, status="running", progress=0.05, error="")

        ensure_ffmpeg()

        # 1) mp4 -> wav
        wav_path = TMP_DIR / job_id / "audio.wav"
        extract_wav(video_file, wav_path, sr=16000)
        update_job(job_id, progress=0.25)

        # 2) wav -> asr_json/txt
        # ===== ASR 组件 =====
        ASR_ENGINE = ASREngine()

        # CPU 场景必须限制为 1
        ASR_SEMAPHORE = threading.Semaphore(
            1 if ASR_ENGINE.device == "cpu" else 2
        )
        with ASR_SEMAPHORE:
            logger.info("Starting ASR transcription...")
            asr = ASR_ENGINE.transcribe(str(wav_path))

        asr["doc_id"] = job_id
        asr["source_video"] = str(video_file)
        
        # 3) ASR文本矫正 - 使用Agno文本矫正智能体
        try:
            logger.info(f"开始对ASR结果进行文本矫正，共 {len(asr.get('segments', []))} 个片段")
            
            # 将ASR结果转换为矫正智能体需要的格式
            asr_segments = []
            for seg in asr.get('segments', []):
                asr_segments.append(ASRSegment(
                    id=str(len(asr_segments) + 1),
                    start=seg.get('start', 0.0),
                    end=seg.get('end', 0.0),
                    text=seg.get('text', '')
                ))
            
            # 调用文本矫正智能体
            refine_agent = get_refine_agent()
            refine_result = refine_agent.process(asr_segments)
            
            # 更新ASR结果为矫正后的结果
            if refine_result.status == "success" and refine_result.refined_segments:
                logger.info(f"文本矫正成功，共矫正了 {len(refine_result.refined_segments)} 个片段")
                
                # 将矫正后的segments转换回原格式
                corrected_segments = []
                for seg in refine_result.refined_segments:
                    corrected_segments.append({
                        "start": seg.start,
                        "end": seg.end,
                        "text": seg.refined_text
                    })
                
                # 更新ASR结果
                asr["segments"] = corrected_segments
                asr["corrected"] = True
                asr["correction_info"] = {
                    "new_terms_added": refine_result.new_terms_added,
                    "message": refine_result.message
                }
            else:
                logger.warning(f"文本矫正未成功: {refine_result.message}")
        except Exception as e:
            logger.error(f"文本矫正过程中发生错误: {e}", exc_info=True)
            # 记录错误，但不影响后续流程
            asr["correction_error"] = str(e)
        
        # 保存ASR结果（矫正后的结果）
        asr_json = ASR_DIR / f"{job_id}.asr.json"
        asr_txt = ASR_DIR / f"{job_id}.asr.txt"
        save_asr_outputs(asr, asr_json, asr_txt)
        update_job(job_id, progress=0.60)

        # 3) asr_json -> jump_json
        # 输出到临时目录
        out_dir = TMP_DIR / job_id / "jump"
        out_dir.mkdir(parents=True, exist_ok=True)

        if not KEYWORD_SCRIPT.exists():
            raise RuntimeError(f"keyword script not found: {KEYWORD_SCRIPT}")

        cmd = [
            sys.executable, str(KEYWORD_SCRIPT),
            "--in_json", str(asr_json),
            "--out_dir", str(out_dir),
            "--min_k", str(min_k),
            "--max_k", str(max_k),
            "--chunk_s", str(chunk_s),
            "--suffix", ".jump.json",
            "--model", settings.LLM_MODEL or "qwen3-max",
            "--base_url", settings.LLM_BASE_URL or "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "--api_key", settings.LLM_API_KEY or "sk-50f1809932d54d958040350ac90bec60",

        ]
        # capture_output 便于排错
        try:
            p = subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as e:
            debug_dir = TMP_DIR / job_id / "debug"
            debug_dir.mkdir(parents=True, exist_ok=True)
            stdout = e.stdout or ""
            stderr = e.stderr or ""
            (debug_dir / "keyword_stdout.txt").write_text(stdout, encoding="utf-8")
            (debug_dir / "keyword_stderr.txt").write_text(stderr, encoding="utf-8")

            detail = stderr.strip() or stdout.strip() or repr(e)
            raise RuntimeError(
                f"LLM script failed with exit code {e.returncode}. "
                f"Debug files: {debug_dir}. Detail: {detail}"
            ) from e
        update_job(job_id, progress=0.90)

        # 取输出文件：{stem}.jump.json
        out_file = out_dir / f"{asr_json.stem}.jump.json"

        if not out_file.exists():
            alt = out_dir / f"{job_id}.asr.jump.json"
            if alt.exists():
                out_file = alt
            else:
                # 把stdout/stderr存下来
                debug_dir = TMP_DIR / job_id / "debug"
                debug_dir.mkdir(parents=True, exist_ok=True)
                (debug_dir / "keyword_stdout.txt").write_text(p.stdout or "", encoding="utf-8")
                (debug_dir / "keyword_stderr.txt").write_text(p.stderr or "", encoding="utf-8")
                raise RuntimeError(f"jump json not found in {out_dir}")

        # 复制成最终结果
        final = result_path(job_id)
        final.write_text(out_file.read_text(encoding="utf-8"), encoding="utf-8")

        update_job(job_id, status="succeeded", progress=1.0, result_file=str(final))

    except Exception as e:
        update_job(job_id, status="failed", error=str(e) or repr(e), progress=1.0)
        raise



app = FastAPI(title="ASR Keyword Jump Service", version="0.1.0")

# 包含专业术语管理路由
app.include_router(glossary_router)


@app.get("/health")
def health_check():
    """
    健康检查端点
    """
    return {"status": "healthy", "services": "asr-services"}


@app.post("/api/v1/asr/jobs")
async def create_job(
    file: UploadFile = File(...),
    min_k: int = Query(6, ge=3, le=20),
    max_k: int = Query(9, ge=3, le=30),
    chunk_s: float = Query(25.0, ge=8.0, le=120.0),
):
    """
    上传 mp4 并创建解析任务（异步）。
    """
    # 简单校验文件后缀
    filename = file.filename or ""
    if not filename.lower().endswith(".mp4"):
        raise HTTPException(status_code=400, detail="only .mp4 is supported")

    job_id = "ASRJOB_" + uuid.uuid4().hex[:16]
    # 保存上传文件
    save_name = f"{job_id}.mp4"
    video_path = UPLOAD_DIR / save_name

    # 写入磁盘
    with video_path.open("wb") as f:
        while True:
            chunk = await file.read(1024 * 1024)  # 1MB
            if not chunk:
                break
            f.write(chunk)

    job = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0.0,
        "created_at": now_ts(),
        "updated_at": now_ts(),
        "error": "",
        "input": {
            "filename": filename,
            "stored_path": str(video_path),
            "min_k": min_k,
            "max_k": max_k,
            "chunk_s": chunk_s,
        },
        "result_file": "",
    }
    save_job(job_id, job)

    # 丢进后台线程执行
    EXECUTOR.submit(run_pipeline, job_id, video_path, min_k, max_k, chunk_s)

    return {"code": 200, "message": "success", "data": {"job_id": job_id, "status": "queued"}}


@app.get("/api/v1/asr/jobs/{job_id}/status")
def get_status(job_id: str):
    """
    查询任务状态。
    """
    try:
        job = load_job(job_id)
        return {
            "code": 200,
            "message": "success",
            "data": {
                "job_id": job["job_id"],
                "status": job["status"],
                "progress": job.get("progress", 0.0),
                "error": job.get("error", ""),
                "created_at": job.get("created_at"),
                "updated_at": job.get("updated_at"),
            }
        }
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="job_id not found")


@app.get("/health")
def health_check():
    """
    健康检查端点
    """
    return {"status": "healthy", "services": "asr-services"}


@app.get("/api/v1/asr/jobs/{job_id}/result")
def get_result(job_id: str):
    """
    解析完成后获取结果 JSON。
    未完成：返回 not_ready。
    """
    try:
        job = load_job(job_id)
        status = job.get("status")
        if status != "succeeded":
            return {
                "code": 200,
                "message": "not_ready",
                "data": {
                    "job_id": job_id,
                    "status": status,
                    "error": job.get("error", ""),
                }
            }

        p = Path(job.get("result_file") or "")
        if not p.exists():
            raise HTTPException(status_code=500, detail="result missing")

        data = json.loads(p.read_text(encoding="utf-8"))
        return {"code": 200, "message": "success", "data": data}

    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="job_id not found")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)