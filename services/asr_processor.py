import whisper
import subprocess
from pathlib import Path

class ASRProcessor:
    def __init__(self, model_name: str):
        self.model = whisper.load_model(model_name)

    def extract_audio(self, video_path: Path, audio_path: Path):
        cmd = ["ffmpeg", "-y", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", str(audio_path)]
        subprocess.run(cmd, check=True, capture_output=True)

    def transcribe(self, audio_path: Path) -> dict:
        result = self.model.transcribe(str(audio_path), language="zh")
        return result