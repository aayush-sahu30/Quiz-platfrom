# Stage 1: build the React app
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: the FastAPI app, serving the built frontend from app/static
FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=web /web/dist ./app/static
ENV PORT=8000
EXPOSE 8000
# ONE worker only: live room state lives in this process's memory.
# --ws-max-size caps a single WebSocket message at 4 KB; our real messages are well under 300
# bytes, so this only blocks an abusive client from slowing the event with oversized frames.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --ws-max-size 4096"]
