FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY *.py schema.sql ./sortlist/
COPY www/ ./sortlist/www/
CMD ["python", "-m", "sortlist"]
