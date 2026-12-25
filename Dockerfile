FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 APP_ENV=production
WORKDIR /app
COPY server/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY server/ ./
RUN useradd --system --no-create-home app
USER app
EXPOSE 10000
# Update the tables, add missing sample recipes, then start.
CMD ["sh", "-c", "alembic upgrade head && python -m seed.load && exec gunicorn 'app:create_app()' --bind 0.0.0.0:${PORT:-10000} --workers 1 --threads 8 --worker-tmp-dir /dev/shm --access-logfile -"]
