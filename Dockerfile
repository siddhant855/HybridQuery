FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH" STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
WORKDIR /app
COPY . .
RUN uv sync --frozen --no-dev --no-editable && useradd --create-home --uid 10001 hq && mkdir -p data results && chown hq:hq data results
USER hq
EXPOSE 8000 8501
HEALTHCHECK --interval=15s --timeout=5s --start-period=25s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready',timeout=3)"
CMD ["uvicorn","src.api.main:app","--host","0.0.0.0","--port","8000","--limit-concurrency","32"]
