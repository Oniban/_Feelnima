FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ARG LOCAL_EMBEDDING_MODEL_ID=BAAI/bge-base-en-v1.5
ENV HF_HOME=/opt/feelnima-models
RUN if [ "$LOCAL_EMBEDDING_MODEL_ID" = "Xenova/bge-base-en-v1.5" ]; then \
      python -c 'from src.services.embedding_service import compact_model_path; compact_model_path()'; \
    fi

EXPOSE 8000

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
