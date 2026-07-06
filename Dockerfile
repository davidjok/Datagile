# Use the official Playwright Python image
FROM mcr.microsoft.com/playwright/python:v1.48.0-noble

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1
ENV TZ=Europe/Madrid
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
ENV PYTHONPATH=/app

# Install tzdata for timezone management
RUN apt-get update && apt-get install -y tzdata && \
    ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# Create a non-root user and group
RUN groupadd -g 10001 scraper && \
    useradd -u 10001 -g scraper -d /app -s /bin/bash scraper

# Create and set working directory
WORKDIR /app

# Copy requirements and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers (chromium)
RUN playwright install chromium --with-deps

# Copy the rest of the application with correct ownership
COPY --chown=scraper:scraper . .

# Create data, logs, and descargas directories and ensure ownership
RUN mkdir -p /app/data /app/logs /app/descargas && \
    chown -R scraper:scraper /app /ms-playwright

# Set up a volume for the database
VOLUME /app/data

# Switch to non-root user
USER scraper

# Command to run the application (can be overridden by docker-compose)
CMD ["python", "src/main.py"]
