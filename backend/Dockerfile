FROM python:3.11-slim

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Upgrade pip and setuptools first (required for PEP 517 pyproject.toml builds)
RUN pip install --no-cache-dir --upgrade pip setuptools wheel

# Copy dependency definition first for layer caching
COPY pyproject.toml ./

# Install dependencies (layer-cached before copying source)
RUN pip install --no-cache-dir ".[dev,llm-google,llm-groq]"

# Copy application source
COPY . .

EXPOSE 8000

CMD ["uvicorn", "atl.main:app", "--host", "0.0.0.0", "--port", "8000"]
