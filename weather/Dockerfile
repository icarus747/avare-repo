FROM python:3.14-slim

WORKDIR /app

# Set the environment variable for timezone (default to UTC)
ENV TZ=America/Chicago
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ARG INTERVAL_MIN=60
ENV INTERVAL_MIN=$INTERVAL_MIN

# Install the Python venv dependencies
RUN python -m venv venv && \
    . venv/bin/activate && \
    pip install --upgrade pip requests beautifulsoup4

# Copy the Python script into the /app directory
COPY weather/app/check_weather.py /app/check_weather.py

# Healthy while a weather update has succeeded recently (see check_weather.py)
HEALTHCHECK --interval=5m --timeout=15s --start-period=2m --retries=2 \
    CMD ["python", "/app/check_weather.py", "--healthcheck"]

# Run the script
CMD ["python", "-u", "/app/check_weather.py"]
