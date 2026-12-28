# The website and the API in one image. See documentation/Installation_Guide.md.

FROM node:24-slim AS website
WORKDIR /website
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY models/trained/ models/trained/
COPY --from=website /website/dist frontend/dist
RUN useradd --create-home app && mkdir /state && chown app /state
USER app
EXPOSE 8000
CMD ["python", "-m", "backend.docker_start"]
