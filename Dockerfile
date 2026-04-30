# 第一阶段：模型下载阶段
FROM registry.cn-hangzhou.aliyuncs.com/docker_workspace_hub/python:3.10.12-slim AS model-downloader

#ENV HF_ENDPOINT=https://hf-mirror.com \
#    HF_HUB_ENABLE_HF_TRANSFER=0 \
#    # 增加连接超时时间
#    HTTP_TIMEOUT=300
#RUN pip install huggingface_hub==0.20.0
#RUN mkdir -p /opt/models/faster-whisper-medium && \
#    huggingface-cli download Systran/faster-whisper-medium \
#    --local-dir /opt/models/faster-whisper-medium \

# ================= 阶段 2: 最终运行镜像 =================
FROM registry.cn-hangzhou.aliyuncs.com/docker_workspace_hub/python:3.10.12-slim

WORKDIR /app

# 1. 只安装运行时必要的系统库
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgomp1 \
    curl \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

# 2. 安装 Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple/ \
       -r requirements.txt

RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

## 3. 从阶段 1 拷贝下载好的模型 (不拷贝下载过程中的缓存)
#COPY --from=model-downloader ./models/faster-whisper-medium /opt/models/faster-whisper-medium

# 4. 拷贝代码
COPY . .
# 确保 .env 文件存在：如果 .env 不存在，则从 .env.example 复制
# 使用 test -f 或 [ ! -f ] 均可
RUN if [ ! -f .env ]; then cp .env.example .env; fi

# 确保数据目录存在
RUN mkdir -p data/uploads data/asr data/results

# 环境变量设置
ENV PYTHONUNBUFFERED=1 \
    WHISPER_MODEL_PATH=/opt/models/faster-whisper-medium \
    PYTHONPATH=/app

EXPOSE 8000
CMD ["uvicorn", "asr_service:app", "--host", "0.0.0.0", "--port", "8000"]