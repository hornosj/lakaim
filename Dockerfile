# A Fly Machine pública do Lakaim: serve o site e, em modo repasse, encaminha
# /api/* ao Sprite do jogador (LAKAIM_UPSTREAM + LAKAIM_UPSTREAM_TOKEN).

FROM node:22.11.0-bookworm-slim AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    LAKAIM_WEB=/app/web/dist LAKAIM_DATA=/tmp/lakaim-data
WORKDIR /app/backend
COPY backend/pyproject.toml ./
COPY backend/lakaim ./lakaim
RUN pip install --no-cache-dir . && useradd --create-home lakaim
COPY --from=web /src/web/dist /app/web/dist
USER lakaim
EXPOSE 8080
CMD ["python", "-m", "uvicorn", "lakaim.server:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers"]
