from __future__ import annotations

import requests
from pathlib import Path
from typing import Dict, Any

from universal_config import (
    UPLOAD_URL, UPLOAD_FILE_FIELD,
    UPLOAD_POSITION, UPLOAD_FILE_TYPE,
    UPLOAD_AUTH_HEADER, UPLOAD_ENABLED
)


def upload_excel(xlsx_path: Path, timeout_s: int = 120) -> Dict[str, Any]:
    """
    上传Excel文件到指定服务器

    curl 对齐：
    -F "files=@xxx.xls"
    -F "position=1"
    -F "file_type=sop"
    """
    if not UPLOAD_ENABLED:
        print(f"[Upload] 上传功能已禁用，跳过上传: {xlsx_path.name}")
        return {
            "http_status": 200,
            "text": "上传功能已禁用",
            "json": {"message": "upload_disabled"},
            "enabled": False
        }

    if not xlsx_path.exists():
        raise RuntimeError(f"xlsx not found: {xlsx_path}")

    headers: Dict[str, str] = {}
    if UPLOAD_AUTH_HEADER:
        headers["Authorization"] = UPLOAD_AUTH_HEADER

    try:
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

            print(f"[Upload] 开始上传文件: {xlsx_path.name}")
            print(f"[Upload] 目标URL: {UPLOAD_URL}")
            print(f"[Upload] 文件字段: {UPLOAD_FILE_FIELD}")
            print(f"[Upload] 位置参数: {UPLOAD_POSITION}")
            print(f"[Upload] 文件类型: {UPLOAD_FILE_TYPE}")

            r = requests.post(UPLOAD_URL, files=files, data=data, headers=headers, timeout=timeout_s)

        resp_text = r.text
        try:
            resp_json = r.json()
        except Exception:
            resp_json = None

        result = {
            "http_status": r.status_code,
            "text": resp_text[:2000],
            "json": resp_json,
            "enabled": True
        }

        print(f"[Upload] 上传完成，状态码: {r.status_code}")

        if r.status_code == 200:
            print(f"[Upload] 上传成功: {xlsx_path.name}")
        else:
            print(f"[Upload] 上传失败: {resp_text[:500]}")

        return result

    except requests.exceptions.Timeout:
        print(f"[Upload] 上传超时: {timeout_s}秒")
        return {
            "http_status": 408,
            "text": "Request Timeout",
            "json": {"error": "timeout"},
            "enabled": True
        }
    except Exception as e:
        print(f"[Upload] 上传异常: {e}")
        return {
            "http_status": 500,
            "text": str(e),
            "json": {"error": str(e)},
            "enabled": True
        }


def upload_enabled() -> bool:
    """检查上传功能是否启用"""
    return UPLOAD_ENABLED