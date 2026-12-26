# 构建与运行（先按 README 初始化 data/ 并启动 Qdrant；完整容器流程尚未验证）：
#   docker build -t ecommerce-support-agent .
#   docker run --rm --network ecommerce-support-agent_default \
#     -p 127.0.0.1:8501:8501 --env-file .env \
#     -e SUPPORT_DATA_DIR=/app/data -e SUPPORT_AGENT_DB_URL= \
#     -e SUPPORT_QDRANT_URL=http://qdrant:6333 \
#     -v "$PWD/data:/app/data" ecommerce-support-agent
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV SUPPORT_DATA_DIR=/app/data
EXPOSE 8501
CMD ["python", "-m", "streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
