FROM python:3.9-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create migrations directory if needed
RUN mkdir -p migrations

# Expose port
EXPOSE 8080

# Set environment variables
ENV FLASK_APP=run.py
ENV PYTHONUNBUFFERED=1

# Run migrations and start server
# If migrations don't exist, initialize them first, then upgrade
CMD if [ ! -d "migrations/versions" ] || [ -z "$(ls -A migrations/versions 2>/dev/null)" ]; then \
      flask db init || true; \
      flask db migrate -m "Initial migration" || true; \
    fi && \
    flask db upgrade && \
    gunicorn -w 4 -b 0.0.0.0:8080 --timeout 120 run:app

