# Multi-arch (linux/amd64 + linux/arm64) image for Agent Knowledgebase & KB Harness.
# Includes Python 3.12, Node.js + npm, git, and curl so all supported agent CLIs
# (OpenCode, Claude Code, Gemini CLI, Pi) can be installed with one click from the UI.
FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    KB_HARNESS_CONFIG_DIR=/config \
    NPM_CONFIG_PREFIX=/root/.local \
    PATH="/root/.opencode/bin:/root/.local/bin:/kb/.venv/bin:${PATH}"

RUN apt-get update -qq \
    && apt-get install -y --no-install-recommends \
       bash ca-certificates curl ffmpeg git libgomp1 libsndfile1 nodejs npm procps tar unzip \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /kb
COPY . /kb

RUN if [ ! -d /kb/.git ]; then \
      git init -q \
      && git config user.email "kb@localhost" \
      && git config user.name "KB Maintainer" \
      && git add -A \
      && git commit -q -m "Initial KB snapshot"; \
    fi \
    && python3 core/skills/setup/install.py --venv \
    && mkdir -p /config /workspace

# Lightweight entrypoint: bridges container 0.0.0.0:8788 -> 127.0.0.1:8787 so
# publishing `-p 127.0.0.1:8787:8788` lets the Setup Wizard see loopback on
# macOS, Linux, and Windows Docker Desktop without weakening auth checks.
RUN cat <<'EOF' > /usr/local/bin/kb-docker-entrypoint.sh
#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${KB_HARNESS_CONFIG_DIR:-/config}" /workspace

/kb/.venv/bin/python - <<'PY' &
import asyncio
async def pipe(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except Exception:
        pass
    finally:
        w.close()
async def handle(r, w):
    try:
        ur, uw = await asyncio.open_connection("127.0.0.1", 8787)
    except Exception:
        w.close()
        return
    await asyncio.gather(pipe(r, uw), pipe(ur, w))
async def main():
    srv = await asyncio.start_server(handle, "0.0.0.0", 8788)
    async with srv:
        await srv.serve_forever()
asyncio.run(main())
PY

exec /kb/.venv/bin/python -m core.harness.server \
  --config-dir "${KB_HARNESS_CONFIG_DIR:-/config}" \
  serve --host 127.0.0.1 --port 8787
EOF
RUN chmod +x /usr/local/bin/kb-docker-entrypoint.sh

EXPOSE 8788 7881 7882/udp 8000
VOLUME ["/config", "/root", "/workspace"]
ENTRYPOINT ["/usr/local/bin/kb-docker-entrypoint.sh"]
