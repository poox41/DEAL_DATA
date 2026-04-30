from __future__ import annotations

import uuid
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse

from universal_config import (
    save_job, load_job, now_ts,
    ASR_BASE_URL, LLM_BASE_URL, LLM_MODEL,
    OUT_DIR, safe_filename
)
from universal_pipeline import run_universal_pipeline, EXECUTOR
from universal_llm_processor import analyze_content_with_llm, LLMConfig
from universal_excel import create_excel_from_structure

app = FastAPI(
    title="智能通用Excel生成服务",
    version="2.0.0",
    description="智能分析视频/音频内容，动态生成结构化Excel表格"
)


@app.get("/")
def root():
    return {
        "service": "智能通用Excel生成器",
        "version": "2.0.0",
        "description": "根据内容动态生成表头，创建结构化Excel表格",
        "endpoints": {
            "创建任务": "/api/v2/universal/jobs?job_id=ASR_JOB_ID",
            "查询状态": "/api/v2/universal/jobs/{task_id}/status",
            "获取结果": "/api/v2/universal/jobs/{task_id}/result",
            "直接处理": "/api/v2/universal/direct?text=内容&title=标题"
        }
    }


@app.get("/api/v2/universal/jobs")
def create_universal_job(
        job_id: str = Query(..., description="ASR任务ID (ASRJOB_xxx)"),
        custom_title: str = Query("", description="自定义表格标题")
):
    """
    创建通用Excel生成任务
    """
    task_id = "UNIVERSAL_" + uuid.uuid4().hex[:16]

    job_data = {
        "task_id": task_id,
        "job_id": job_id,
        "custom_title": custom_title,
        "status": "queued",
        "progress": "",
        "created_at": now_ts(),
        "updated_at": now_ts(),
        "config": {
            "asr_base_url": ASR_BASE_URL,
            "llm_base_url": LLM_BASE_URL,
            "llm_model": LLM_MODEL
        }
    }

    save_job(task_id, job_data)

    # 提交后台处理
    EXECUTOR.submit(run_universal_pipeline, task_id, job_id)

    return {
        "code": 200,
        "message": "任务创建成功",
        "data": {
            "task_id": task_id,
            "status": "queued",
            "job_id": job_id,
            "api": {
                "status_url": f"/api/v2/universal/jobs/{task_id}/status",
                "result_url": f"/api/v2/universal/jobs/{task_id}/result"
            }
        }
    }


# 在 main.py 的 get_universal_status 函数中，添加上传状态信息
@app.get("/api/v2/universal/jobs/{task_id}/status")
def get_universal_status(task_id: str):
    """
    查询任务状态
    """
    try:
        job = load_job(task_id)

        response_data = {
            "task_id": job["task_id"],
            "job_id": job["job_id"],
            "status": job["status"],
            "progress": job.get("progress", ""),
            "created_at": job.get("created_at"),
            "updated_at": job.get("updated_at"),
            "excel_done": job.get("excel_done", False),
            "upload_done": job.get("upload_done", False),
        }

        # 如果已完成，添加更多信息
        if job["status"] == "succeeded":
            response_data.update({
                "excel_path": job.get("excel_path"),
                "headers": job.get("output_info", {}).get("headers", []),
                "row_count": job.get("output_info", {}).get("row_count", 0),
                "upload_status": job.get("upload_resp", {}).get("http_status") if job.get(
                    "upload_done") else "not_uploaded"
            })
        elif job["status"] == "failed":
            response_data["error"] = job.get("error", "")

        return {
            "code": 200,
            "message": "success",
            "data": response_data
        }

    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="任务不存在")


@app.get("/api/v2/universal/jobs/{task_id}/result")
def get_universal_result(
        task_id: str,
        download: bool = Query(False, description="是否直接下载Excel文件")
):
    """
    获取处理结果
    - download=True: 直接下载Excel文件
    - download=False: 返回文件信息
    """
    try:
        job = load_job(task_id)

        if job["status"] != "succeeded":
            return {
                "code": 200,
                "message": "任务未完成",
                "data": {
                    "status": job["status"],
                    "progress": job.get("progress", "")
                }
            }

        excel_path = Path(job.get("excel_path", ""))
        if not excel_path.exists():
            raise HTTPException(status_code=404, detail="Excel文件不存在")

        if download:
            return FileResponse(
                excel_path,
                filename=excel_path.name,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

        # 返回文件信息
        return {
            "code": 200,
            "message": "success",
            "data": {
                "file_name": excel_path.name,
                "file_size": excel_path.stat().st_size,
                "file_path": str(excel_path),
                "download_url": f"/api/v2/universal/jobs/{task_id}/result?download=true",
                "table_info": {
                    "headers": job.get("output_info", {}).get("headers", []),
                    "row_count": job.get("output_info", {}).get("row_count", 0)
                }
            }
        }

    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="任务不存在")


@app.get("/api/v2/universal/jobs/{task_id}/debug")
def debug_universal_job(task_id: str):
    """
    调试接口 - 返回完整的任务信息
    """
    try:
        job = load_job(task_id)
        return {
            "code": 200,
            "message": "success",
            "data": job
        }
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="任务不存在")


@app.post("/api/v2/universal/direct")
def create_direct_excel(
        text: str = Query(..., description="直接输入文本内容"),
        title: str = Query("", description="表格标题")
):
    """
    直接处理文本生成Excel
    """
    task_id = "DIRECT_" + uuid.uuid4().hex[:16]

    job_data = {
        "task_id": task_id,
        "input_type": "direct_text",
        "text_preview": text[:500] + ("..." if len(text) > 500 else ""),
        "status": "processing",
        "created_at": now_ts(),
        "updated_at": now_ts()
    }

    try:
        # 使用LLM分析
        cfg = LLMConfig()
        cfg.base_url = LLM_BASE_URL
        cfg.model = LLM_MODEL
        cfg.temperature = 0.1
        cfg.max_tokens = 2000

        table_structure = analyze_content_with_llm(text, LLM_BASE_URL, LLM_MODEL)

        # 生成Excel
        if not title:
            title = "文本分析结果"

        safe_name = safe_filename(title)
        output_path = OUT_DIR / f"direct_{safe_name}_{task_id[:8]}.xlsx"

        create_excel_from_structure(table_structure, output_path, title)

        job_data.update({
            "status": "succeeded",
            "excel_path": str(output_path),
            "table_structure": table_structure,
            "output_info": {
                "headers": table_structure.get("headers", []),
                "row_count": len(table_structure.get("rows", []))
            }
        })

    except Exception as e:
        job_data.update({
            "status": "failed",
            "error": str(e)
        })

    save_job(task_id, job_data)

    if job_data["status"] == "succeeded":
        return {
            "code": 200,
            "message": "Excel生成成功",
            "data": {
                "task_id": task_id,
                "download_url": f"/api/v2/universal/jobs/{task_id}/result?download=true",
                "table_info": {
                    "headers": table_structure.get("headers", []),
                    "row_count": len(table_structure.get("rows", []))
                }
            }
        }
    else:
        return {
            "code": 500,
            "message": "处理失败",
            "data": {
                "task_id": task_id,
                "error": job_data.get("error", "")
            }
        }


def print_service_info():
    """打印服务信息"""
    print("=" * 60)
    print("智能通用Excel生成服务 v2.0")
    print("=" * 60)
    print(f"ASR服务: {ASR_BASE_URL}")
    print(f"LLM服务: {LLM_BASE_URL}")
    print(f"LLM模型: {LLM_MODEL}")
    print("=" * 60)
    print("API文档: http://localhost:8002/docs")
    print("直接访问: http://localhost:8002")
    print("=" * 60)


if __name__ == "__main__":
    import uvicorn

    print_service_info()

    uvicorn.run(
        "universal_main:app",
        host="0.0.0.0",
        port=8001,
        reload=False,
        log_level="info"
    )