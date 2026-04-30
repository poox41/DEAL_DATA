from __future__ import annotations
import os
import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Any, List

VIDEO_ROOT = Path("/home/kplnb049/cuitong/llm/图形制作")
OUT_AUDIO_DIR = Path("/home/kplnb049/cuitong/llm/audio_wav")
OUT_ASR_DIR = Path("/home/kplnb049/cuitong/llm/asr_text")

VIDEO_EXTS = {".mp4"}
INCLUDE_TAGS = ("1080p", "1080P")
EXCLUDE_TAGS = ("480p", "480P")


@dataclass
class ASRConfig:
    model: str = "small"
    language: str | None = "zh"
    vad_filter: bool = True
    device: str = "auto"
    compute_type: str = "auto"

def disable_proxies():
    for k in ["HTTP_PROXY","http_proxy","HTTPS_PROXY","https_proxy","ALL_PROXY","all_proxy"]:
        if k in os.environ:
            print(f"[proxy] unset {k}={os.environ[k]}")
            os.environ.pop(k, None)
def check_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("找不到 ffmpeg。请先安装并确保终端能直接运行 ffmpeg。")


def is_target_video(p: Path) -> bool:
    if (not p.is_file()) or (p.suffix.lower() not in VIDEO_EXTS):
        return False
    name = p.name
    if any(t in name for t in EXCLUDE_TAGS):
        return False
    return any(t in name for t in INCLUDE_TAGS)


def scan_1080p_videos(root_dir: Path) -> List[Path]:
    vids = [p for p in root_dir.rglob("*") if is_target_video(p)]
    vids.sort()
    return vids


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


def asr_transcribe(wav_path: Path, cfg: ASRConfig) -> Dict[str, Any]:
    from faster_whisper import WhisperModel
    model = WhisperModel(cfg.model, device=cfg.device, compute_type=cfg.compute_type, local_files_only=True,)

    segments, info = model.transcribe(
        str(wav_path),
        language=cfg.language,
        vad_filter=cfg.vad_filter,
        word_timestamps=False,
    )

    segs: List[Dict[str, Any]] = []
    for s in segments:
        segs.append({
            "start": float(s.start),
            "end": float(s.end),
            "text": (s.text or "").strip(),
        })

    return {
        "audio": str(wav_path),
        "language": getattr(info, "language", None),
        "duration": getattr(info, "duration", None),
        "segments": segs,
    }


def save_outputs(asr: Dict[str, Any], txt_path: Path, json_path: Path) -> None:
    txt_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)

    text = "\n".join([s["text"] for s in asr.get("segments", []) if s.get("text")])
    txt_path.write_text(text, encoding="utf-8")
    json_path.write_text(json.dumps(asr, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    disable_proxies()
    check_ffmpeg()

    OUT_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    OUT_ASR_DIR.mkdir(parents=True, exist_ok=True)

    videos = scan_1080p_videos(VIDEO_ROOT)
    print(f"[scan] root = {VIDEO_ROOT}")
    print(f"[scan] found 1080P mp4 = {len(videos)}")

    cfg = ASRConfig(
        model="small",
        language="zh",
        vad_filter=True,
        device="auto",
        compute_type="auto",
    )

    processed = 0
    for i, vp in enumerate(videos, 1):
        stem = vp.stem
        wav_path = OUT_AUDIO_DIR / f"{stem}.wav"
        txt_path = OUT_ASR_DIR / f"{stem}.txt"
        json_path = OUT_ASR_DIR / f"{stem}.json"

        if wav_path.exists() and txt_path.exists() and json_path.exists():
            print(f"[skip] {i}/{len(videos)} {vp.name}")
            continue

        print(f"[proc] {i}/{len(videos)} {vp.name}")

        if not wav_path.exists():
            extract_wav(vp, wav_path, sr=16000)

        asr = asr_transcribe(wav_path, cfg)
        save_outputs(asr, txt_path, json_path)

        processed += 1

    print(f"[done] processed={processed}, total_found={len(videos)}")
    print(f"[out] wav  -> {OUT_AUDIO_DIR}")
    print(f"[out] asr  -> {OUT_ASR_DIR}")


if __name__ == "__main__":
    main()
