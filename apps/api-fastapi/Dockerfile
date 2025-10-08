# =============================================================================
# Multi-stage Dockerfile for Campus Market FastAPI Application
# =============================================================================

# Stage 1: Base image with uv package manager
FROM python:3.11-slim as base

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv
RUN pip install uv

# =============================================================================
# Stage 2: Dependencies
# =============================================================================
FROM base as dependencies

# Set working directory
WORKDIR /app

# Copy dependency files
COPY requirements.txt pyproject.toml ./

# Install dependencies using uv
RUN uv pip install --system --no-cache -r requirements.txt

# =============================================================================
# Stage 3: Development
# =============================================================================
FROM dependencies as development

# Install development dependencies
RUN uv pip install --system --no-cache \
    ruff \
    black \
    isort \
    pytest \
    pytest-asyncio \
    pytest-cov

# Copy application code
COPY . .

# Expose port
EXPOSE 8000

# Set default command for development
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# =============================================================================
# Stage 4: Production
# =============================================================================
FROM dependencies as production

# Create non-root user
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Set working directory
WORKDIR /app

# Copy application code
COPY . .

# Change ownership to non-root user
RUN chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Set default command for production
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
