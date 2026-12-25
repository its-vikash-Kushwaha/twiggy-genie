FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
COPY twiggy_genie_v1/ ./twiggy_genie_v1/
COPY --from=frontend /app/frontend/dist ./frontend/dist
RUN useradd --create-home --uid 10001 twiggy && mkdir -p /data && chown twiggy:twiggy /data
ENV PYTHONUNBUFFERED=1 TWIGGY_DB_PATH=/data/twiggy.db TWIGGY_FRONTEND_DIR=/app/frontend/dist
USER twiggy
EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
