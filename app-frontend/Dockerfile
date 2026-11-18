FROM node:22-bookworm-slim AS build

WORKDIR /app
COPY package.json package-lock.json ./
COPY app-frontend/package.json ./app-frontend/package.json
RUN npm ci --no-audit --no-fund

COPY app-frontend ./app-frontend
RUN npm run build

FROM caddy:2-alpine AS runtime

RUN mkdir -p /srv /data/caddy /config/caddy \
    && chown -R 10001:10001 /srv /data/caddy /config/caddy
COPY --from=build --chown=10001:10001 /app/app-frontend/dist /srv
COPY app-frontend/Caddyfile /etc/caddy/Caddyfile

USER 10001:10001
EXPOSE 8080
