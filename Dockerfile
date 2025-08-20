FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY src/ ./src/
COPY run_sync.py .

# Create directory for mapping file
RUN mkdir -p /app/data

# Set environment variables
ENV PYTHONPATH=/app/src
ENV MAPPING_FILE_PATH=/app/data/mapping.json

# Create non-root user for security
RUN groupadd -r syncuser && useradd -r -g syncuser -d /app -s /bin/false syncuser
RUN chown -R syncuser:syncuser /app
USER syncuser

# Run the sync application
CMD ["python", "run_sync.py"]