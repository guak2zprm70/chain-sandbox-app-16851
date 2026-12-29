FROM python:3.12.7-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /workspace

COPY environment/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

FROM base AS solve
COPY environment /workspace/environment
WORKDIR /workspace/environment
CMD ["python3", "-m", "app.seed_chain"]

FROM base AS verifier
COPY environment /workspace/environment
COPY tests /workspace/tests
COPY solution /workspace/solution
COPY eval_logs /workspace/eval_logs
COPY milestones /workspace/milestones
COPY checkpoints /workspace/checkpoints
COPY docs /workspace/docs
COPY instruction.md task.yaml LICENSE LICENSING.md README.md SHA256SUMS /workspace/
WORKDIR /workspace
CMD ["bash", "eval_logs/run_verify.sh"]
