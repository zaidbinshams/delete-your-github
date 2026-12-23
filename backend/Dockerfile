# Build and run from the project root:
#   docker build -t delete-your-github backend
#   docker run --rm -p 8000:8000 --env-file backend/.env delete-your-github
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv

# Copied before the code, so changing the code doesn't reinstall the packages.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Don't run as root.
RUN useradd --uid 10001 app
USER app

EXPOSE 8000

# Render says which port to use in $PORT. Anywhere else it is 8000.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
