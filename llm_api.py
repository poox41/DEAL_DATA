from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import requests


DEFAULT_BASE_URL = "http://14.103.150.201:40052"
CHAT_ENDPOINT = "/chat/completions"
DEFAULT_MODEL = "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B"


@dataclass
class LLMConfig:
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    api_key: Optional[str] = None          # 若服务不需要鉴权可为空
    timeout_s: int = 120                   # 单次请求超时
    retries: int = 3                       # 失败重试次数
    backoff_s: float = 1.5                 # 退避因子（attempt倍数）
    temperature: float = 0.2
    max_tokens: Optional[int] = None
    verbose: bool = True                   # 打印 [llm] 日志


def chat_completions(
    messages: List[Dict[str, str]],
    cfg: Optional[LLMConfig] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> str:

    cfg = cfg or LLMConfig()

    url = cfg.base_url.rstrip("/") + CHAT_ENDPOINT

    headers = {"Content-Type": "application/json"}
    api_key = cfg.api_key or os.getenv("OPENAI_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload: Dict[str, Any] = {
        "model": cfg.model,
        "messages": messages,
        "temperature": cfg.temperature,
        "stream": False,
    }
    if cfg.max_tokens is not None:
        payload["max_tokens"] = cfg.max_tokens
    if extra:
        payload.update(extra)

    # 关键：不信任环境代理，避免 requests 自动走 HTTP_PROXY/ALL_PROXY
    session = requests.Session()
    session.trust_env = False

    last_err: Optional[Exception] = None

    for attempt in range(1, cfg.retries + 1):
        try:
            if cfg.verbose:
                chars = sum(len(m.get("content", "") or "") for m in messages)
                print(f"[llm] POST {url} model={cfg.model} chars={chars} attempt={attempt}/{cfg.retries}", flush=True)

            r = session.post(url, headers=headers, json=payload, timeout=cfg.timeout_s)

            if cfg.verbose:
                print(f"[llm] OK status={r.status_code} bytes={len(r.content)}", flush=True)

            r.raise_for_status()
            data = r.json()

            # OpenAI-compatible
            content = data["choices"][0]["message"].get("content", "")
            return content or ""

        except Exception as e:
            last_err = e
            if cfg.verbose:
                print(f"[llm] ERROR attempt={attempt}/{cfg.retries} err={repr(e)}", flush=True)

            if attempt < cfg.retries:
                time.sleep(cfg.backoff_s * attempt)

    raise RuntimeError(f"LLM call failed after {cfg.retries} tries: {last_err}")


if __name__ == "__main__":
    
    demo_messages = [
        {"role": "system", "content": "你是一个严谨的助手，只输出一句话，不要输出<think>。"},
        {"role": "user", "content": "用一句话解释什么是SOP。"},
    ]
    out = chat_completions(demo_messages)
    print(out)
