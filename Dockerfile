FROM python:3.12-slim
WORKDIR /app
COPY football ./football
COPY web ./web
COPY data/model-demo.json ./data/model-demo.json
RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
CMD ["python", "-m", "football", "serve", "--host", "0.0.0.0"]
