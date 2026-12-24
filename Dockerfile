FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py rewards.py schema.sql LUCIANO_Casino.jpg ./
COPY public ./public
USER 10001
CMD ["python","app.py"]
