FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV FLASK_APP=run.py PYTHONUNBUFFERED=1
EXPOSE 8080

# Upgrade the database once, then start the workers
CMD ["sh", "-c", "flask prepare-db && exec gunicorn -w 2 --threads 4 -b 0.0.0.0:${PORT:-8080} --timeout 60 run:app"]
