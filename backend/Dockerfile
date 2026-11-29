FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# 의존성 레이어를 먼저 만들어 코드만 바뀌면 캐시를 재사용
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

# CI가 커밋 해시를 넣어 준다 (배포 버전 확인용)
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION

# root가 아닌 사용자로 실행
RUN useradd --uid 10001 --no-create-home app
USER app

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
