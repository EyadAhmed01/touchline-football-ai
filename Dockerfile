FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY football ./football
COPY web ./web
COPY data/model-demo.json ./data/model-demo.json
RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser
VOLUME ["/app/data"]
EXPOSE 8000
CMD ["python", "-m", "football", "serve", "--host", "0.0.0.0"]
