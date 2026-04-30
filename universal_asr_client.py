from __future__ import annotations

import requests
from typing import Dict, Any

from universal_config import ASR_BASE_URL


def fetch_asr_result(job_id: str, timeout_s: int = 120) -> Dict[str, Any]:
    """获取ASR结果"""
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


def extract_full_text(asr_result: Dict[str, Any]) -> str:
    """从ASR结果中提取完整文本"""
    segments = asr_result.get("segments", [])
    if not segments:
        # 尝试从keywords中提取
        keywords = asr_result.get("keywords", [])
        if keywords:
            return " ".join([f"{k.get('keyword', '')}: {k.get('original', '')}"
                             for k in keywords])
        return asr_result.get("text", "")

    # 合并所有segment的文本
    full_text = "\n".join([
        f"{s.get('text', '').strip()}"
        for s in segments
        if s.get("text", "").strip()
    ])

    return full_text