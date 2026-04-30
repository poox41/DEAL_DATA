from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from llm_api import chat_completions, LLMConfig

WS_RE = re.compile(r"\s+")
THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)
RE_BAD_WORDS = re.compile(r"(步骤|操作|方法|流程|阶段|内容)$")
# 过滤 ASR 常见的口癖开头
RE_FILLER_START = re.compile(r"^(这里基于|大家好|今天我|主要介绍|那个|我们现在|这里是|这一节|我们来看)")

ALLOWED_SUFFIX = ["介绍", "目的", "准备", "设备", "材料", "参数", "操作", "检查", "判定", "记录", "注意", "异常",
                  "交接", "结束", "演示", "说明"]


def norm(s: str) -> str:
    return WS_RE.sub(" ", (s or "").strip())


def safe_float(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except:
        return default


def write_json(p: Path, data: Dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def extract_json_block(s: str) -> Optional[str]:
    s = THINK_RE.sub("", s).strip()
    md_match = re.search(r"```json\s*([\{\[].*?[\}\]])\s*```", s, re.DOTALL)
    if md_match: return md_match.group(1)
    i1, i2 = s.find("{"), s.find("[")
    starts = [i for i in [i1, i2] if i != -1]
    if not starts: return None
    start = min(starts)
    opener, closer = (s[start], "}" if s[start] == "{" else "]")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0: return s[start:i + 1]
    return None


def normalize_keyword_template(kw: str, default_topic: str) -> str:
    kw = norm(kw)
    kw = RE_FILLER_START.sub("", kw).strip()
    kw = RE_BAD_WORDS.sub("", kw).strip()

    # 清理掉末尾可能存在的标点
    kw = re.sub(r"[。，？！,.?!]$", "", kw)

    if not kw or len(kw) < 2: return f"{default_topic}说明"

    for suf in ALLOWED_SUFFIX:
        if kw.endswith(suf): return kw

    # 增强语义映射
    mapping = {
        "注意": "注意事项",
        "安全": "安全要求",
        "报错": "异常处理",
        "故障": "异常处理",
        "原理": "原理说明",
        "为什么": "原理说明",
        "准备": "准备工作"
    }
    for k, v in mapping.items():
        if k in kw:
            # 避免重复，比如 "注意事项注意"
            base = re.sub('|'.join(mapping.keys()), '', kw)
            return f"{base}{v}"

    return f"{kw}操作"


def postprocess_keywords(items: List[Dict[str, Any]], duration_s: float, default_topic: str, max_k: int) -> List[
    Dict[str, Any]]:
    """根据模型生成的实际数量处理，不再强制补齐"""
    raw_list = []
    for it in items:
        kw = normalize_keyword_template(str(it.get("keyword", "")), default_topic)
        st = safe_float(it.get("time", {}).get("start", 0.0))
        raw_list.append({
            "keyword": kw,
            "desc": norm(str(it.get("desc", ""))),
            "original": norm(str(it.get("original", ""))),
            "start": round(min(st, duration_s), 2)
        })

    raw_list.sort(key=lambda x: x["start"])

    # 1. 过滤时间重叠点（3秒以内的重复提取）
    cleaned = []
    if raw_list:
        cleaned.append(raw_list[0])
        for i in range(1, len(raw_list)):
            if raw_list[i]["start"] - cleaned[-1]["start"] < 3.0:
                if len(raw_list[i]["desc"]) > len(cleaned[-1]["desc"]):
                    cleaned[-1] = raw_list[i]
            else:
                cleaned.append(raw_list[i])

    # 2. 如果模型一个点都没给，才进行最低限度的兜底
    if not cleaned:
        cleaned.append({
            "keyword": f"{default_topic}介绍",
            "desc": f"关于{default_topic}的整体操作演示。",
            "original": "",
            "start": 0.0
        })

    if len(cleaned) > max_k: cleaned = cleaned[:max_k]

    # 3. 生成无缝衔接的时间轴
    final = []
    for i in range(len(cleaned)):
        st = cleaned[i]["start"]
        # 强制第一个点从 0 开始，方便播放器跳转
        if i == 0: st = 0.0

        if i < len(cleaned) - 1:
            nxt_st = cleaned[i + 1]["start"]
            ed = round(max(st + 0.1, nxt_st), 2)
        else:
            ed = round(max(st + 0.1, duration_s), 2)

        final.append({
            "keyword": cleaned[i]["keyword"],
            "desc": cleaned[i]["desc"],
            "original": cleaned[i]["original"],
            "time": {"start": st, "end": ed}
        })
    return final


def process_one(in_json: Path, out_dir: Path, cfg: LLMConfig, args: Any) -> Path:
    asr = json.loads(in_json.read_text(encoding="utf-8"))
    duration = safe_float(asr.get("duration", 0.0))
    doc_id = str(asr.get("doc_id", in_json.stem))
    segs = asr.get("segments") or []

    # --- 策略调整：根据时长决定输入 LLM 的粒度 ---
    # 如果视频 < 30秒，直接发送完整的 segments 以获得最高精度
    # 如果视频 >= 30秒，采用分块策略减少 Token 消耗并聚焦语义
    if duration < 30.0:
        # 短视频：将所有片段合并成一个大的上下文，不要一条条发
        full_text_with_ts = "\n".join([f"[{s.get('start'):.2f}s] {s.get('text')}" for s in segs])
        content_for_llm = full_text_with_ts
        granularity_note = "当前提供的是带有时间戳的连续文本，请进行全文语义校对。"
    else:
        actual_chunk_s = 45.0
        chunks, cur_texts = [], []
        if segs:
            c_start = safe_float(segs[0].get("start"))
            c_end = c_start
            for s in segs:
                t = norm(s.get("text", ""))
                if not t: continue
                st, ed = safe_float(s.get("start")), safe_float(s.get("end"))
                if (st - c_start) >= actual_chunk_s and cur_texts:
                    chunks.append({"start": round(c_start, 2), "end": round(c_end, 2), "text": " ".join(cur_texts)})
                    c_start, cur_texts = st, []
                cur_texts.append(t)
                c_end = max(c_end, ed)
            if cur_texts:
                chunks.append({"start": round(c_start, 2), "end": round(c_end, 2), "text": " ".join(cur_texts)})
        content_for_llm = chunks
        granularity_note = f"当前提供的是每段约 {actual_chunk_s} 秒的文本块。"

    # --- 核心 Prompt 调整：要求模型生成标题并精准定位时间 ---
    system_prompt = f"""你是视频跳转目录及录音转文字校对专家。原始文本是由 Fast-Whisper 自动生成的，存在同音字错误、术语错误和语气词污染。
【任务】
1、根据提供的ASR内容总结视频标题并提取章节目录，
2、识别并修正所有不合逻辑的同音字（如：将“服务器上岸”修正为“服务器上案”）。
3. 如果原文中有无法理解的乱码字符，请根据前后文推断并修复，不要直接跳过。
【规则】：
1. 总结一个简练、专业的标题（不要包含“视频介绍”等废话）。
2. 根据内容复杂度生成章节（最多 {args.max_k} 个）。短视频建议 1-2 个章节。
3. keyword 必须以 {ALLOWED_SUFFIX} 之一结尾。严禁使用口语开头。
4. **时间戳精度**：{granularity_note} 请确保每个章节的 start 时间严格参考 content 中对应内容的 start。
5. **原文保留**：在 original 字段中，请务必摘录该章节对应的 ASR 原文（或原文中的关键句）。

输出格式（JSON）：
{{
  "title": "视频标题",
  "keywords": [
    {{
      "keyword": "章节标题", 
      "desc": "详细描述", 
      "original": "此处填写该章节对应的 ASR 原始文本片段", 
      "time": {{"start": 0.0}}
    }}
  ]
}}"""

    user_payload = {
        "doc_id": doc_id,
        "video_duration": duration,
        "content": content_for_llm
    }

    res = chat_completions([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)}
    ], cfg=cfg)

    # --- 解析 LLM 返回结果 ---
    llm_title = ""
    raw_items = []
    block = extract_json_block(res)
    if block:
        try:
            data = json.loads(block)
            llm_title = data.get("title", "").strip()
            raw_items = data.get("keywords", [])
        except:
            pass

    # 如果 LLM 没生成标题，则回退到原始截取逻辑
    if not llm_title or len(llm_title) < 2:
        head_text = "".join([s.get("text", "") for s in segs[:3]])
        llm_title = RE_FILLER_START.sub("", head_text).strip()[:20] or doc_id

    # 后处理章节
    final_keywords = postprocess_keywords(raw_items, duration, llm_title, args.max_k)

    out_file = out_dir / f"{in_json.stem}{args.suffix}"
    write_json(out_file, {
        "doc_id": doc_id,
        "title": llm_title,
        "duration_s": duration,
        "keywords": final_keywords
    })
    return out_file


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in_json", type=str, help="单个ASR JSON文件路径")
    ap.add_argument("--in_dir", type=str, help="ASR JSON文件夹路径")
    ap.add_argument("--out_dir", type=str, required=True)
    ap.add_argument("--min_k", type=int, default=6)
    ap.add_argument("--max_k", type=int, default=9)
    ap.add_argument("--chunk_s", type=float, default=25.0)
    ap.add_argument("--suffix", type=str, default=".jump.json")
    ap.add_argument("--workers", type=int, default=1)

    # LLM Configs
    ap.add_argument("--model", type=str, default="qwen-max")
    ap.add_argument("--base_url", type=str, default="https://dashscope.aliyuncs.com/compatible-mode")
    ap.add_argument("--api_key", type=str, required=True)

    args = ap.parse_args()

    if not args.in_json and not args.in_dir:
        print("Error: 必须提供 --in_json 或 --in_dir 其中之一")
        sys.exit(1)

    # 修复点 2：LLMConfig 初始化
    cfg = LLMConfig(model=args.model, base_url=args.base_url, api_key=args.api_key)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 修复点 3：任务列表收集
    files = []
    if args.in_json:
        files.append(Path(args.in_json))
    if args.in_dir:
        files.extend(sorted(list(Path(args.in_dir).glob("*.json"))))

    if not files:
        print("未找到任何待处理文件")
        return

    print(f"开始处理: {len(files)} 个文件")
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [executor.submit(process_one, f, out_dir, cfg, args) for f in files]
        for f in futures:
            try:
                print(f"完成: {f.result().name}")
            except Exception as e:
                print(f"处理失败: {e}")


if __name__ == "__main__":
    main()