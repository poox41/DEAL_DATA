
import threading
from typing import Dict, Any
import torch
from faster_whisper import WhisperModel
from core.logging import get_logger

logger = get_logger(__name__)


class ASREngine:
    """
    ASR 引擎（进程级单例）
    - GPU: large-v3 + float16
    - CPU: medium + int8
    """

    # 使用类变量存储单例实例
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        # 实现单例模式
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(ASREngine, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        # 确保初始化只执行一次
        if not hasattr(self, '_initialized'):
            from core.config import settings
            
            self.device, self.compute_type, self.model_name = self._select_backend()
            # 优先使用settings中的模型路径，如果没有则使用模型名称（会自动下载）
            self.model_path = getattr(settings, 'ASR_MODEL_URL', None) or self.model_name
            logger.info(
                f"ASR backend selected: model={self.model_name}, "
                f"device={self.device}, compute_type={self.compute_type}, "
                f"model_path={self.model_path}"
            )
            self._model = None
            self._initialized = True

    def _select_backend(self):
        if torch.cuda.is_available():
            return "cuda", "float16", "large-v3"
        else:
            return "cpu", "int8", "medium"

    def _load_model(self):
        logger.info(f"Loading faster-whisper model from {self.model_path}...")
        return WhisperModel(
            model_size_or_path=self.model_path,
            device=self.device,
            compute_type=self.compute_type,
        )

    def get_model(self) -> WhisperModel:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    self._model = self._load_model()
        return self._model

    def transcribe(self, wav_path: str) -> Dict[str, Any]:
        """
        执行 ASR
        """
        model = self.get_model()

        initial_prompt = "这是一段技术分享或者SOP操作规程演示视频，包含专业术语，请注意识别相关术语和标点符号。"

        segments, info = model.transcribe(
            wav_path,
            language="zh",
            task="transcribe",
            beam_size=5,  # 调大 beam_size（如 10）可以提高准确度，但会变慢
            initial_prompt=initial_prompt,  # 引导模型识别术语和标点
            vad_filter=True,
            vad_parameters={
                "min_silence_duration_ms": 1000,  #  适当调大停顿，保持句子完整性
                "speech_pad_ms": 400
            },
        )

        result_segments = []
        for seg in segments:
            # 这里的 text 可能包含 whisper 自动生成的标点，务必保留
            text = (seg.text or "").strip()
            if not text:
                continue

            # 过滤 ASR 常见的幻听或无效短字符
            if len(text) < 2 and text not in ["是", "对", "好"]:
                continue

            result_segments.append({
                "start": float(seg.start),
                "end": float(seg.end),
                "text": text,
            })

        duration = result_segments[-1]["end"] if result_segments else 0.0

        return {
            "audio": wav_path,
            "language": info.language,
            "duration": duration,
            "segments": result_segments,
            "backend": {
                "engine": "faster-whisper",
                "model": self.model_name,
                "device": self.device,
                "compute_type": self.compute_type,
            },
            "meta": {
                "segment_count": len(result_segments),
                "avg_segment_len": (
                    sum(len(s["text"]) for s in result_segments)
                    / max(1, len(result_segments))
                ),
            },
        }