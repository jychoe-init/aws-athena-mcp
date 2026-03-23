FROM --platform=linux/amd64 python:3.13-slim AS builder
WORKDIR /app
COPY pyproject.toml ./
# Create minimal src for dependency installation (layer caching)
RUN mkdir -p src/athena_mcp && \
    echo '__version__ = "1.0.1"' > src/athena_mcp/__init__.py && \
    pip install --no-cache-dir . && \
    rm -rf src/

FROM --platform=linux/amd64 python:3.13-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY --from=builder /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY src/ ./src/
COPY pyproject.toml ./
RUN pip install --no-cache-dir --no-deps .
RUN useradd -r -s /bin/false mcpuser && chown -R mcpuser /app
USER mcpuser
ENV MCP_TRANSPORT=http MCP_HOST=0.0.0.0 MCP_PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD curl -f http://localhost:8000/health || exit 1
ENTRYPOINT ["aws-athena-mcp"]
