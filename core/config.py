import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv


load_dotenv()  # 加载.env文件


class Settings(BaseSettings):
    """应用配置类"""

    PROJECT_NAME: str = "ASR文本矫正服务"
    BASE_DIR: Path = Path(__file__).resolve().parent.parent  # 修复BASE_DIR路径计算
    DATA_DIR: Path = BASE_DIR / "data"

    env_path: Path = BASE_DIR / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
        print(f"成功加载 .env 文件: {env_path}")
    else:
        print(f"未找到 .env 文件，请检查路径: {env_path}")

    # 模型配置
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="allow"
    )

    ASR_BASE_URL: str = "http://asr-service:8000"  # 加载ASR_BASE_URL

    # Excel上传配置
    SOP_UPLOAD_URL: str = "http://14.103.223.101:6007/api/sop/upload"
    SOP_UPLOAD_POSITION: str = "1"
    SOP_UPLOAD_FILE_TYPE: str = "sop"
    SOP_UPLOAD_AUTH_HEADER: str = ""

    # API Keys
    LLM_API_KEY: str = os.getenv("QWEN_API_KEY")
    LLM_BASE_URL: str = os.getenv("TRAIN_LLM_ENDPOINT")

    # Model Config
    WHISPER_MODEL: str = "small"
    WHISPER_MODEL_PATH: str = os.getenv("WHISPER_MODEL_PATH", "")
    LLM_MODEL: str = os.getenv("DATAPREP_LLM_MODEL")

    # ASR服务配置
    ASR_MAX_WORKERS: int = int(os.getenv("ASR_MAX_WORKERS", "2"))

    # 词汇表文件路径
    glossary_file: Path = DATA_DIR / "glossary.json"
    
    # 日志配置
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    log_file: Optional[Path] = BASE_DIR / "logs" / "app.log"
    
    # 矫正服务配置
    refine_batch_size: int = 10
    refine_timeout: int = 300


# 创建全局配置实例
settings = Settings()

# 确保必要的目录存在
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
if settings.log_file:
    settings.log_file.parent.mkdir(parents=True, exist_ok=True)
