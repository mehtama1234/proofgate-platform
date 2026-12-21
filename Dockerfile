# ProofGate & Rattle Lab — Multi-Purpose Python 3.12 Container
# Default command serves the static Academy/Launch/Platform suite AND live ProofGate APIs
# on 0.0.0.0:$PORT (default 8765).
#
# Alternate commands using the same image:
#   GitHub App Bot:  python products/github-bot/github_bot.py --host 0.0.0.0 --port 8775
#   Proof Cloud API: python products/proof-cloud/cloud_server.py --host 0.0.0.0 --port 8770
#   Full Test Suite: proofgate test-all

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8765

WORKDIR /app

# Install Z3 solver first so Docker caches the solver wheel across code edits
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir "z3-solver>=4.12.0"

# Copy repository source
COPY . /app

# Install proofgate-platform package (registers the `proofgate` CLI entry point)
RUN pip install --no-cache-dir --no-deps .

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8765\")}/api/health', timeout=3)"

CMD ["python", "playground/server.py"]
