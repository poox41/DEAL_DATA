#!/bin/bash

# Docker部署脚本

set -e

echo "========================================="
echo "ASR视频解析系统 - Docker部署脚本"
echo "========================================="

# 检查Docker是否安装
if ! command -v docker &> /dev/null; then
    echo "错误: Docker未安装，请先安装Docker"
    exit 1
fi

# 检查Docker Compose是否安装
if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
    echo "错误: Docker Compose未安装，请先安装Docker Compose"
    exit 1
fi

# 创建必要的目录
echo "创建数据目录..."
mkdir -p data/uploads data/jobs data/asr data/results data/tmp
mkdir -p data_excel/jobs data_excel/output data_excel/tmp

# 检查.env文件
if [ ! -f .env ]; then
    echo "创建.env文件..."
    cp .env.example .env
    echo "警告: 请编辑.env文件并配置必要的环境变量"
fi

# 构建镜像
echo "构建Docker镜像..."
docker-compose build

# 启动服务
echo "启动服务..."
docker-compose up -d

# 等待服务启动
echo "等待服务启动..."
sleep 10

# 检查服务状态
echo "检查服务状态..."
docker-compose ps

echo ""
echo "========================================="
echo "部署完成！"
echo "========================================="
echo "ASR服务: http://localhost:8000"
echo "Excel服务: http://localhost:8001"
echo ""
echo "查看日志: docker-compose logs -f"
echo "停止服务: docker-compose down"
echo "重启服务: docker-compose restart"
echo "========================================="