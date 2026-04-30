import logging
import logging.config
from pathlib import Path
from typing import Optional

from core.config import settings


class CustomFormatter(logging.Formatter):
    """自定义日志格式化器"""
    
    # 日志级别颜色映射
    COLORS = {
        logging.DEBUG: "\033[36m",  # CYAN
        logging.INFO: "\033[32m",   # GREEN
        logging.WARNING: "\033[33m",  # YELLOW
        logging.ERROR: "\033[31m",  # RED
        logging.CRITICAL: "\033[35m",  # MAGENTA
    }
    
    # 日志格式
    FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    def __init__(self, use_color: bool = True):
        super().__init__(self.FORMAT)
        self.use_color = use_color
    
    def format(self, record: logging.LogRecord) -> str:
        """格式化日志记录"""
        if self.use_color and record.levelno in self.COLORS:
            # 添加颜色
            levelname = record.levelname
            reset_code = '\033[0m'
            record.levelname = f"{self.COLORS[record.levelno]}{levelname}{reset_code}"

        return super().format(record)


def setup_logging():
    """设置日志配置"""
    
    # 日志配置
    log_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "console": {
                "()": CustomFormatter,
                "use_color": True,
            },
            "file": {
                "format": CustomFormatter.FORMAT,
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "level": settings.log_level,
                "formatter": "console",
                "stream": "ext://sys.stdout",
            },
        },
        "loggers": {
            "": {
                "handlers": ["console"],
                "level": settings.log_level,
                "propagate": True,
            },
        },
    }
    
    # 添加文件处理器
    if settings.log_file:
        log_config["handlers"]["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "level": settings.log_level,
            "formatter": "file",
            "filename": str(settings.log_file),
            "maxBytes": 10 * 1024 * 1024,  # 10MB
            "backupCount": 5,
        }
        log_config["loggers"][""]["handlers"].append("file")
    
    # 应用配置
    logging.config.dictConfig(log_config)


# 初始化日志
setup_logging()


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """获取日志记录器"""
    return logging.getLogger(name)