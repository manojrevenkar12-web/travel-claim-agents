FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY configs ./configs
COPY results/examples.json ./results/examples.json
RUN uv sync --frozen --no-dev --extra postgres --extra serve
ENV PATH="/app/.venv/bin:$PATH" PYDANTIC_AI_NO_BANNER=1 PYTHONDONTWRITEBYTECODE=1
USER 10001
EXPOSE 8000
CMD ["uvicorn", "tca.service.app:app", "--host", "0.0.0.0", "--port", "8000"]
