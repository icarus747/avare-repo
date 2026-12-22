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

# Run the script using the virtual environment's Python
CMD ["/app/venv/bin/python", "-u", "/app/check_weather.py"]
