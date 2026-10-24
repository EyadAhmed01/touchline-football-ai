FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN addgroup --system touchline && adduser --system --ingroup touchline touchline
COPY pyproject.toml README.md ./
COPY football ./football
COPY public ./public
COPY data/model-demo.json ./data/model-demo.json
RUN pip install --upgrade pip && pip install .
USER touchline
EXPOSE 10000
CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT:-10000} --workers 2 --threads 4 --timeout 60 --access-logfile - football.webapp:app"]
