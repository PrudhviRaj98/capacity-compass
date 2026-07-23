# Single-service image: the React build is served by the same FastAPI process
# that serves the API. One container, one URL, no CORS.

# ---- Stage 1: build the frontend -------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /build

# Copy manifests first so `npm ci` is cached until dependencies change.
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# ---- Stage 2: build the read model -----------------------------------
# pandas and numpy are needed to build the database but not to serve it, so
# they are installed here and left behind rather than shipped in the runtime.
FROM python:3.12-slim AS readmodel
WORKDIR /build
RUN python -m pip install --no-cache-dir --upgrade "pip==26.1.2" \
    && python -m pip install --no-cache-dir --no-compile "pandas==2.2.3" "numpy==2.2.1"
COPY etl/ ./etl/
COPY data/ ./data/
RUN python -m etl.build_db --output /build/capacity.db

# ---- Stage 3: runtime ------------------------------------------------
FROM python:3.12-slim AS runtime

# Run as an unprivileged user; nothing here needs root.
RUN useradd --create-home --uid 10001 compass
WORKDIR /app

COPY backend/requirements.txt ./backend/requirements.txt
RUN python -m pip install --no-cache-dir --upgrade "pip==26.1.2" \
    && python -m pip install --no-cache-dir --no-compile -r backend/requirements.txt

COPY backend/app/ ./backend/app/
COPY --from=frontend /build/dist/ ./frontend/dist/
# The ETL publishes its database with owner-only permissions. The runtime
# deliberately drops root, so make the immutable read model readable by the
# service user while keeping it non-writable for every user.
COPY --from=readmodel --chown=compass:compass --chmod=0444 /build/capacity.db ./backend/capacity.db

USER compass
WORKDIR /app/backend

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    COMPASS_DATABASE_PATH=/app/backend/capacity.db

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"

# Platforms such as Render and Railway inject $PORT; default to 8000 locally.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
