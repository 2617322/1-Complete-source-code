# 使用基础镜像
FROM python:3.9-slim

# 安装 GCC 和其他编译工具，并清理缓存
RUN apt-get update && \
    apt-get install -y build-essential && \
    rm -rf /var/lib/apt/lists/*
    
# 设置工作目录
WORKDIR /app

# 先复制依赖文件并安装（利用 Docker 缓存加快速度）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制所有代码到容器中
COPY . .

# 暴露后端和前端的端口（假设后端 8000，前端 8501）
EXPOSE 8000
EXPOSE 8501

# 默认启动命令（这里以启动后端 FastAPI 为例，如果是 app.py 请替换 main:app）
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]