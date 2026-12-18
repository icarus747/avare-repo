FROM python:3.14-slim

WORKDIR /app

# Default timezone. Override with the TZ environment variable.
ENV TZ=America/Chicago
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

ARG REPO='http://www.apps4av.org/regions/'
ENV REPO=$REPO

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install aria2 (used for the chart downloads)
RUN apt-get update && \
    apt-get install -y --no-install-recommends aria2 && \
    rm -rf /var/lib/apt/lists/*

# Install the Python dependencies (copied first so this layer is cached
# until requirements.txt changes)
COPY repo/app/requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# Copy the scripts into the container
COPY repo/app/*.py /app/

# Create a directory for downloads
RUN mkdir -p /config/www/regions

# Unhealthy if the disk is nearly full, a check hangs or is missed, or checks keep failing (see health.py)
HEALTHCHECK --interval=5m --timeout=15s --start-period=2m --retries=2 \
    CMD ["python", "/app/health.py"]

# Run the script
CMD ["python", "-u", "version_checker.py"]
