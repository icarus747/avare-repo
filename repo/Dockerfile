FROM python:3.14-slim

WORKDIR /app

# Set the environment variable for timezone (default to UTC)
ENV TZ=America/Chicago
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

ARG REPO='http://www.apps4av.org/regions/'
ENV REPO=$REPO


ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install aria2 and dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends aria2

# Copy the scripts into the container
COPY repo/app/*.py /app/

# Create a directory for downloads
RUN mkdir -p /config/www/regions

# Unhealthy if the disk is nearly full, a check hangs or is missed, or checks keep failing (see health.py)
HEALTHCHECK --interval=5m --timeout=15s --start-period=2m --retries=2 \
    CMD ["python", "/app/health.py"]

# Run the script
CMD ["venv/bin/python", "-u", "version_checker.py"]
