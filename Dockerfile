FROM golang:1.26-bookworm AS bridge
WORKDIR /src
COPY whatsapp-bridge/go.mod whatsapp-bridge/go.sum ./
RUN go mod download
COPY whatsapp-bridge/*.go ./
# -p 1 keeps peak memory down on a small NAS
RUN CGO_ENABLED=1 go build -p 1 -trimpath -ldflags "-s -w" -o /whatsapp-bridge .

FROM python:3.11-slim-bookworm AS server
RUN pip install --no-cache-dir uv==0.11.32
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
WORKDIR /app
COPY whatsapp-mcp-server/pyproject.toml whatsapp-mcp-server/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project \
    && uv pip install --python .venv/bin/python segno==1.6.6

FROM python:3.11-slim-bookworm
# Match the NAS user that owns the data/ folder (Synology: first admin 1026, group users 100)
ARG PUID=1026
ARG PGID=100

# ffmpeg: view_media previews and voice message conversion
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN (getent group "${PGID}" || groupadd -g "${PGID}" mcp) \
    && useradd -u "${PUID}" -g "${PGID}" -d /data -M -s /usr/sbin/nologin mcp \
    && mkdir -p /data && chown "${PUID}:${PGID}" /data

COPY --from=bridge /whatsapp-bridge /usr/local/bin/whatsapp-bridge
COPY --from=server /app/.venv /app/.venv
COPY whatsapp-mcp-server/*.py /app/
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN printf '#!/bin/sh\nexec python /app/pair.py\n' > /usr/local/bin/pair \
    && chmod 755 /usr/local/bin/pair /usr/local/bin/entrypoint.sh

ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    HOME=/data \
    WHATSAPP_DB_PATH=/data/store/messages.db \
    WHATSMEOW_DB_PATH=/data/store/whatsapp.db \
    WHATSAPP_MEDIA_ROOTS=/data/outbox \
    WEBHOOK_ENABLED=false \
    MCP_HTTP_HOST=0.0.0.0 \
    MCP_HTTP_PORT=3000

USER ${PUID}:${PGID}
VOLUME /data
EXPOSE 3000
HEALTHCHECK --interval=60s --timeout=10s --start-period=30s \
    CMD ["python", "-c", "import os,urllib.request as u; u.urlopen('http://127.0.0.1:'+os.environ['MCP_HTTP_PORT']+'/healthz', timeout=8)"]

CMD ["entrypoint.sh"]
