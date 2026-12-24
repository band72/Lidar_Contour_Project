# Option 2: Production Multi-Platform Dockerfile
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1
# Listen on all container interfaces so published ports work
ENV HOST=0.0.0.0

# Install system GIS libraries, GDAL binaries, and Python 3.12
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-venv \
    python3-dev \
    python3-gdal \
    gdal-bin \
    libgdal-dev \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements and install python packages
COPY requirements.txt .
# The venv sees system GDAL, but lets pip install a newer NumPy than Ubuntu's, which it cannot replace
RUN python3 -m venv --system-site-packages /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source
COPY app/ /app/app/
COPY run_server.py /app/

# Create data directories
RUN mkdir -p /app/data /app/outputs

EXPOSE 8000

CMD ["python3", "run_server.py"]
