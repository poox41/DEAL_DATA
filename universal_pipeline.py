from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Any

from universal_config import (
    EXECUTOR_WORKERS, LLM_BASE_URL, LLM_MODEL,
    OUT_DIR, update_job, safe_filename, load_job, now_ts,
    UPLOAD_ENABLED
)
from universal_asr_client import fetch_asr_result, extract_full_text
from universal_llm_processor import analyze_content_with_llm
from universal_excel import create_excel_from_structure
from universal_upload_client import upload_excel  # 新增导入

EXECUTOR = ThreadPoolExecutor(max_workers=EXECUTOR_WORKERS)


def run_universal_pipeline(task_id: str, job_id: str) -> None:
    """
    通用Excel生成流程
    """
    try:
        update_job(task_id,
                   status="running",
                   progress="开始处理",
                   upload_done=False,
                   upload_resp={})

        # 1. 获取ASR结果
        print(f"[任务 {task_id}] 获取ASR结果: {job_id}")
        asr_result = fetch_asr_result(job_id)
        update_job(task_id, progress="已获取ASR结果")

        # 2. 提取完整文本
        full_text = extract_full_text(asr_result)
        if not full_text:
            raise ValueError("无法从ASR结果中提取有效文本")

        update_job(task_id, progress="已提取文本", text_length=len(full_text))
        print(f"[任务 {task_id}] 文本长度: {len(full_text)} 字符")

        # 3. 使用LLM分析内容结构
        print(f"[任务 {task_id}] 使用LLM分析内容结构")
        table_structure = analyze_content_with_llm(full_text, LLM_BASE_URL, LLM_MODEL)
        update_job(task_id, progress="已分析内容结构")

        # 4. 生成Excel文件
        title = asr_result.get("title", "")
        if not title:
            title = f"内容表格_{job_id}"

        safe_name = safe_filename(title)
        output_path = OUT_DIR / f"{safe_name}.xlsx"

        print(f"[任务 {task_id}] 生成Excel文件: {output_path}")
        create_excel_from_structure(table_structure, output_path, title)

        update_job(task_id,
                   progress="Excel生成完成",
                   excel_path=str(output_path),
                   excel_done=True,
                   table_structure=table_structure,
                   output_info={
                       "file_name": output_path.name,
                       "file_size": output_path.stat().st_size,
                       "headers": table_structure.get("headers", []),
                       "row_count": len(table_structure.get("rows", [])),
                   })

        # 5. 上传Excel文件
        print(f"[任务 {task_id}] 检查上传配置: enabled={UPLOAD_ENABLED}")

        if UPLOAD_ENABLED:
            print(f"[任务 {task_id}] 开始上传Excel文件...")
            up = upload_excel(output_path)
            update_job(task_id, upload_resp=up, progress="上传调用完成")

            print(f"[任务 {task_id}] 上传响应状态码: {up.get('http_status')}")

            if up.get("http_status") != 200:
                error_msg = f"上传失败: HTTP {up.get('http_status')}"
                if up.get("text"):
                    error_msg += f" - {up.get('text')[:200]}"
                raise RuntimeError(error_msg)

            update_job(task_id,
                       upload_done=True,
                       progress="上传完成",
                       status="succeeded")
            print(f"[任务 {task_id}] 上传成功，任务完成")
        else:
            # 如果上传功能禁用，直接标记为成功
            update_job(task_id,
                       status="succeeded",
                       progress="处理完成（跳过上传）",
                       upload_done=False,
                       upload_resp={"enabled": False, "message": "upload_disabled"})
            print(f"[任务 {task_id}] 跳过上传，任务完成")

    except Exception as e:
        error_msg = str(e)
        print(f"[任务 {task_id}] 处理失败: {error_msg}")
        update_job(task_id,
                   status="failed",
                   error=error_msg,
                   progress="处理失败",
                   error_details=repr(e))