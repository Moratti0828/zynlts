ARG PYTHON_IMAGE=python:3.11-slim
FROM ${PYTHON_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    READING_BENCH_HOST=0.0.0.0 \
    READING_BENCH_PORT=8787 \
    READING_BENCH_DATA_DIR=/app/var

WORKDIR /app
RUN groupadd --gid 10001 readingbench && useradd --uid 10001 --gid 10001 --no-create-home readingbench \
    && mkdir -p /app/var /app/docs && chown 10001:10001 /app/var
# Dockerfile.dockerignore allowlists the public records and their validators.
# Keep their repository paths intact for manifest and checksum verification.
COPY backend ./backend
COPY frontend ./frontend
COPY data ./data
COPY docs ./docs
COPY scripts ./scripts
COPY evidence ./evidence
COPY output ./output
RUN chmod -R a=rX backend frontend data docs scripts evidence output
USER 10001:10001
# Check the packaged archive as the runtime user, without a server or a model.
RUN python -B -S -c "from pathlib import Path; from backend.history import catalog; \
    from backend.abilities import ability_data; \
    from scripts.render_paired_pilot import build_data; root = Path.cwd(); \
    studies = catalog(root, []); \
    [build_data(root / 'evidence' / item['id']) for item in studies['comparisons']]; \
    ability_data(root); \
    [(root / 'frontend' / name).read_bytes() for name in ('history.js', 'abilities.js', 'abilities.css', 'large-study.js', 'live-charts.js', 'live-charts.css')]"
VOLUME ["/app/var"]
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/api/health', timeout=3).read()"
CMD ["python", "-m", "backend.server"]
