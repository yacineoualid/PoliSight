# PoliSight server image. Two stages: the interface is built with Node, then copied
# into a Python image that holds nothing but the locked runtime dependencies.
# Built on a connected machine; the offline bundle carries the built image
# (docs/ADMIN_GUIDE.md). No model weights are in the image.

FROM node:22-bookworm-slim AS web
WORKDIR /build/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/index.html web/tsconfig.json web/vite.config.ts ./
COPY web/src ./src
# vite.config.ts writes the bundle to ../src/polisight/api/static
RUN npm run build

FROM python:3.13-slim-bookworm AS app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
# Pango is what WeasyPrint needs to write PDF reports.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/polisight
COPY requirements-runtime.lock ./
RUN pip install --require-hashes -r requirements-runtime.lock
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY --from=web /build/src/polisight/api/static ./src/polisight/api/static
RUN pip install --no-deps . && rm -rf src build
COPY packs ./packs

RUN useradd --uid 10001 --home-dir /var/lib/polisight --create-home polisight \
    && mkdir -p /data && chown polisight:polisight /var/lib/polisight
USER polisight
# The instance (runs, vaults and, without PostgreSQL, the database) lives in this volume.
VOLUME ["/var/lib/polisight"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import http.client,sys; c=http.client.HTTPConnection('127.0.0.1',8000,timeout=4); c.request('GET','/api/health'); sys.exit(0 if c.getresponse().status==200 else 1)"]
ENTRYPOINT ["polisight"]
CMD ["serve", "--home", "/var/lib/polisight", "--packs", "/opt/polisight/packs", \
     "--data-root", "/data", "/var/lib/polisight/demo-data", "--host", "0.0.0.0", "--port", "8000"]
