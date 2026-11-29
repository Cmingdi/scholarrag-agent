FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HUB_DISABLE_TELEMETRY=1 ANONYMIZED_TELEMETRY=False
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY server/requirements.txt /app/server/requirements.txt
COPY client/requirements.txt /app/client/requirements.txt
COPY requirements.txt /app/requirements.txt
RUN pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu && pip install -r requirements.txt
COPY server /app/server
COPY client /app/client
RUN useradd --uid 10001 --create-home scholar && mkdir -p /app/data && chown -R scholar:scholar /app
USER scholar
WORKDIR /app/server
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
