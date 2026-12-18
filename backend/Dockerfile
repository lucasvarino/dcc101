FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install --no-install-recommends -y ffmpeg libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements*.txt .
ARG REQUIREMENTS=requirements-ai.txt
RUN if [ "$REQUIREMENTS" = requirements-ai.txt ]; then pip install --no-cache-dir torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cpu; fi \
    && pip install --no-cache-dir -r "$REQUIREMENTS"
COPY app app
CMD ["python", "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0"]
