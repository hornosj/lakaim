# Lakaim's public Fly Machine: serves the site and, in proxy mode, forwards
# /api/* to the player's Sprite (LAKAIM_UPSTREAM + LAKAIM_UPSTREAM_TOKEN).

FROM node:22.11.0-bookworm-slim AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# The recorder for the player's PC (recorder/), built from source for Windows with
# MinGW (the same as `recorder/docker-test.ps1 -Exe`) and served at
# /download/lakaim-recorder.exe. The repository is private: a GitHub release
# asset would need a token, so the download goes through the site.
FROM rust:1.100.0-slim-bookworm AS recorder
RUN apt-get update -qq  && apt-get install -y -qq --no-install-recommends gcc-mingw-w64-x86-64  && rm -rf /var/lib/apt/lists/*  && rustup target add x86_64-pc-windows-gnu
WORKDIR /src
COPY recorder/Cargo.toml recorder/Cargo.lock ./
COPY recorder/crates ./crates
RUN cargo build --release --locked -p agent --target x86_64-pc-windows-gnu  && cp target/x86_64-pc-windows-gnu/release/lakaim-recorder.exe /lakaim-recorder.exe

FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    LAKAIM_WEB=/app/web/dist LAKAIM_DATA=/tmp/lakaim-data LAKAIM_DOWNLOADS=/app/downloads
WORKDIR /app/backend
COPY backend/pyproject.toml ./
COPY backend/lakaim ./lakaim
RUN pip install --no-cache-dir . && useradd --create-home lakaim
COPY --from=web /src/web/dist /app/web/dist
COPY --from=recorder /lakaim-recorder.exe /app/downloads/lakaim-recorder.exe
USER lakaim
EXPOSE 8080
CMD ["python", "-m", "uvicorn", "lakaim.server:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers"]
