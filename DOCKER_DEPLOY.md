# ASR视频解析系统 - Docker部署指南

## 快速开始

### 1. 环境要求

- Docker 20.10+
- Docker Compose 2.0+
- 至少8GB可用内存
- 至少20GB可用磁盘空间

### 2. 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑.env文件，配置必要的环境变量
nano .env
```

主要配置项：
- `OPENAI_API_KEY`: LLM API密钥（如果需要）
- `ASR_BASE_URL`: ASR服务地址
- `SOP_UPLOAD_URL`: Excel上传接口地址

### 3. 一键部署

```bash
# 使用部署脚本
./deploy.sh

# 或手动部署
docker-compose up -d
```

### 4. 验证部署

```bash
# 检查服务状态
docker-compose ps

# 查看日志
docker-compose logs -f

# 测试ASR服务
curl http://localhost:8000/docs

# 测试Excel服务
curl http://localhost:8001/docs
```

## 服务说明

### ASR服务 (端口8000)

- **功能**: 视频上传、ASR转录、关键词提取
- **API文档**: http://localhost:8000/docs
- **主要接口**:
  - `POST /api/v1/asr/jobs` - 创建ASR任务
  - `GET /api/v1/asr/jobs/{job_id}/status` - 查询任务状态
  - `GET /api/v1/asr/jobs/{job_id}/result` - 获取结果

### Excel服务 (端口8001)

- **功能**: 生成Excel文档并上传到系统
- **API文档**: http://localhost:8001/docs
- **主要接口**:
  - `GET /api/v1/excel/jobs` - 创建Excel任务
  - `GET /api/v1/excel/jobs/{task_id}/status` - 查询任务状态

## 常用命令

```bash
# 启动服务
docker-compose up -d

# 停止服务
docker-compose down

# 重启服务
docker-compose restart

# 查看日志
docker-compose logs -f

# 查看特定服务日志
docker-compose logs -f asr-services
docker-compose logs -f excel-services

# 进入容器
docker-compose exec asr-services bash

# 更新代码后重新构建
docker-compose up -d --build

# 清理所有数据（谨慎使用）
docker-compose down -v
```

## 数据持久化

以下目录会持久化到宿主机：

- `./data/` - ASR服务数据
  - `uploads/` - 上传的视频文件
  - `jobs/` - 任务状态文件
  - `asr/` - ASR识别结果
  - `results/` - 最终结果
  - `tmp/` - 临时文件

- `./data_excel/` - Excel服务数据
  - `jobs/` - Excel任务状态
  - `output/` - 生成的Excel文件
  - `tmp/` - 临时文件

- `whisper-models` - Whisper模型缓存（Docker volume）

## 资源配置

默认资源配置：

| 服务 | CPU限制 | 内存限制 | CPU保留 | 内存保留 |
|------|---------|----------|---------|----------|
| ASR服务 | 4核 | 8GB | 2核 | 4GB |
| Excel服务 | 2核 | 4GB | 1核 | 2GB |

可根据服务器配置调整 `docker-compose.yml` 中的 `deploy.resources` 部分。

## 监控和日志

### 健康检查

服务会自动进行健康检查，检查间隔30秒。

### 日志查看

```bash
# 实时查看所有日志
docker-compose logs -f

# 查看最近100行日志
docker-compose logs --tail=100

# 查看特定时间段的日志
docker-compose logs --since 2024-01-01T00:00:00
```

## 故障排查

### 服务无法启动

```bash
# 查看详细日志
docker-compose logs

# 检查端口占用
lsof -i :8000
lsof -i :8001
```

### 内存不足

```bash
# 查看容器资源使用
docker stats

# 调整资源配置
# 编辑docker-compose.yml中的deploy.resources部分
docker-compose up -d
```

### 模型下载失败

Whisper模型会自动下载到Docker volume中。如果下载失败：

```bash
# 查看模型缓存
docker volume ls

# 清理并重新下载
docker-compose down -v
docker-compose up -d
```

## 生产环境建议

1. **安全性**
   - 配置防火墙规则
   - 使用HTTPS（配置反向代理如Nginx）
   - 设置API密钥认证

2. **性能优化**
   - 根据实际负载调整资源配置
   - 使用SSD存储提高IO性能
   - 配置日志轮转避免磁盘占满

3. **备份策略**
   - 定期备份 `data/` 和 `data_excel/` 目录
   - 备份Docker volumes

4. **监控告警**
   - 配置Prometheus + Grafana监控
   - 设置资源使用告警
   - 配置服务异常告警

## 升级部署

```bash
# 拉取最新代码
git pull

# 重新构建并启动
docker-compose up -d --build

# 查看升级日志
docker-compose logs -f
```

## 卸载

```bash
# 停止并删除容器
docker-compose down

# 删除数据（谨慎使用）
docker-compose down -v

# 删除镜像
docker rmi deal_data_asr-services deal_data_excel-services
```

## 技术支持

如遇问题，请检查：
1. Docker和Docker Compose版本
2. 系统资源是否充足
3. 网络连接是否正常
4. 环境变量配置是否正确