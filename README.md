# ASR视频解析系统

基于AI的视频智能处理系统，用于从培训视频中自动提取结构化信息并生成标准化的SOP文档。

## 功能特性

- 🎥 **视频处理**：支持MP4视频上传和处理
- 🎤 **语音识别**：基于OpenAI Whisper的高精度ASR转录
- 🤖 **智能分析**：使用DeepSeek LLM自动生成视频章节目录
- 📊 **Excel生成**：自动填充标准Excel模板并上传到系统
- 🚀 **异步处理**：支持并发任务处理
- 🐳 **Docker部署**：一键部署，开箱即用

## 系统架构

```
视频输入
    │
    ├─→ 音频提取 (ffmpeg)
    │
    ├─→ ASR转录 (Whisper)
    │
    ├─→ LLM分析 (DeepSeek)
    │
    ├─→ 关键词提取
    │
    ├─→ Excel生成
    │       
    └─→ 系统上传
```

## 快速开始

### 本地开发

```bash
# 安装依赖
pip install -r requirements.txt

# 启动ASR服务
uvicorn asr_service:app --reload --port 8000

# 启动Excel服务（另开终端）
uvicorn excel_service:app --reload --port 8001
```

### Docker部署

```bash
# 复制环境变量配置
cp .env.example .env

# 编辑配置文件
nano .env

# 一键部署
./deploy.sh

# 或手动部署
docker-compose up -d
```

详细部署文档请参考 [DOCKER_DEPLOY.md](DOCKER_DEPLOY.md)

## API文档

### ASR服务 (端口8000)

- **API文档**: http://localhost:8000/docs
- **健康检查**: http://localhost:8000/health

#### 主要接口

**创建ASR任务**
```bash
POST /api/v1/asr/jobs
Content-Type: multipart/form-data

参数:
- file: MP4视频文件
- min_k: 最小关键词数 (默认6)
- max_k: 最大关键词数 (默认9)
- chunk_s: 时间块大小秒数 (默认25.0)
```

**查询任务状态**
```bash
GET /api/v1/asr/jobs/{job_id}/status
```

**获取任务结果**
```bash
GET /api/v1/asr/jobs/{job_id}/result
```

### Excel服务 (端口8001)

- **API文档**: http://localhost:8001/docs
- **健康检查**: http://localhost:8001/health

#### 主要接口

**创建Excel任务**
```bash
GET /api/v1/excel/jobs?job_id={asr_job_id}
```

**查询Excel任务状态**
```bash
GET /api/v1/excel/jobs/{task_id}/status
```

## 使用示例

### Python示例

```python
import requests

# 1. 上传视频进行ASR处理
with open("video.mp4", "rb") as f:
    response = requests.post(
        "http://localhost:8000/api/v1/asr/jobs",
        files={"file": f},
        params={"min_k": 6, "max_k": 9, "chunk_s": 25.0}
    )
    job_id = response.json()["data"]["job_id"]
    print(f"任务ID: {job_id}")

# 2. 轮询任务状态
import time
while True:
    status_resp = requests.get(f"http://localhost:8000/api/v1/asr/jobs/{job_id}/status")
    status = status_resp.json()["data"]["status"]
    print(f"任务状态: {status}")
    
    if status == "succeeded":
        break
    elif status == "failed":
        print("任务失败")
        exit(1)
    
    time.sleep(5)

# 3. 获取ASR结果
result_resp = requests.get(f"http://localhost:8000/api/v1/asr/jobs/{job_id}/result")
result = result_resp.json()["data"]
print(f"标题: {result['title']}")
print(f"关键词数量: {len(result['keywords'])}")

# 4. 生成Excel
excel_resp = requests.get(
    f"http://localhost:8001/api/v1/excel/jobs",
    params={"job_id": job_id}
)
task_id = excel_resp.json()["data"]["task_id"]
print(f"Excel任务ID: {task_id}")

# 5. 等待Excel生成完成
while True:
    excel_status = requests.get(f"http://localhost:8001/api/v1/excel/jobs/{task_id}/status")
    status = excel_status.json()["data"]["status"]
    print(f"Excel状态: {status}")
    
    if status == "succeeded":
        break
    elif status == "failed":
        print("Excel生成失败")
        exit(1)
    
    time.sleep(5)

print("处理完成！")
```

### cURL示例

```bash
# 上传视频
curl -X POST "http://localhost:8000/api/v1/asr/jobs" \
  -F "file=@video.mp4" \
  -F "min_k=6" \
  -F "max_k=9" \
  -F "chunk_s=25.0"

# 查询状态
curl "http://localhost:8000/api/v1/asr/jobs/ASRJOB_xxx/status"

# 获取结果
curl "http://localhost:8000/api/v1/asr/jobs/ASRJOB_xxx/result"

# 生成Excel
curl "http://localhost:8001/api/v1/excel/jobs?job_id=ASRJOB_xxx"
```

## 配置说明

### 环境变量

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `OPENAI_API_KEY` | LLM API密钥 | - |
| `ASR_BASE_URL` | ASR服务地址 | http://asr-service:8000 |
| `EXCEL_TEMPLATE_PATH` | Excel模板路径 | /app/1.xlsx |
| `SOP_UPLOAD_URL` | SOP上传接口 | http://14.103.223.101:6007/api/sop/upload |
| `SOP_UPLOAD_POSITION` | 上传位置参数 | 1 |
| `SOP_UPLOAD_FILE_TYPE` | 文件类型 | sop |
| `SOP_UPLOAD_AUTH_HEADER` | 认证头 | - |

### Whisper模型

系统使用Whisper进行语音识别，支持以下模型：

- `tiny` - 最快，精度较低
- `base` - 快速，精度中等
- `small` - 平衡（默认）
- `medium` - 较慢，精度较高
- `large` - 最慢，精度最高

可在代码中修改 `ASRConfig.model` 参数切换模型。

## 项目结构

```
deal_data/
├── asr_service.py              # ASR服务主程序
├── asr_to_keyword_jump_llm.py  # 关键词提取引擎
├── excel_service.py            # Excel生成服务
├── llm_api.py                  # LLM API封装
├── deal_video.py               # 批量视频处理脚本
├── requirements.txt            # Python依赖
├── Dockerfile                  # Docker镜像构建文件
├── docker-compose.yml          # Docker编排文件
├── deploy.sh                   # 部署脚本
├── .env.example                # 环境变量模板
├── data/                       # ASR服务数据目录
│   ├── uploads/                # 上传的视频
│   ├── jobs/                   # 任务状态
│   ├── asr/                    # ASR结果
│   ├── results/                # 最终结果
│   └── tmp/                    # 临时文件
└── data_excel/                 # Excel服务数据目录
    ├── jobs/                   # Excel任务
    ├── output/                 # 生成的Excel
    └── tmp/                    # 临时文件
```

## 技术栈

- **Web框架**: FastAPI
- **语音识别**: OpenAI Whisper
- **AI模型**: DeepSeek-R1
- **文档处理**: openpyxl
- **音视频处理**: ffmpeg
- **容器化**: Docker & Docker Compose
- **并发处理**: ThreadPoolExecutor

## 性能优化建议

1. **模型选择**: 根据精度和速度需求选择合适的Whisper模型
2. **并发控制**: 调整 `EXECUTOR` 的 `max_workers` 参数
3. **资源配置**: 根据服务器配置调整Docker资源限制
4. **缓存优化**: Whisper模型会自动缓存到Docker volume

## 故障排查

### 服务无法启动

```bash
# 查看日志
docker-compose logs -f

# 检查端口占用
lsof -i :8000
lsof -i :8001
```

### 内存不足

```bash
# 查看容器资源使用
docker stats

# 调整资源配置
# 编辑docker-compose.yml
```

### 模型下载失败

```bash
# 清理缓存重新下载
docker-compose down -v
docker-compose up -d
```

## 开发指南

### 添加新的API端点

在对应的service文件中添加路由：

```python
@app.get("/api/v1/new-endpoint")
def new_endpoint():
    return {"message": "success"}
```

### 修改LLM提示词

编辑 `asr_to_keyword_jump_llm.py` 中的 `SYSTEM` 变量。

### 自定义Excel模板

修改 `excel_service.py` 中的 `HEADER_KEYWORDS` 和 `write_keywords_to_template` 函数。

## 许可证

MIT License

## 贡献

欢迎提交Issue和Pull Request！