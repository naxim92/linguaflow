# Decks web frontend image: the Vite production build served as static files.
#
# Build context: modules/decks/frontend, plus the named build context
# `contracts` = docs/modules/decks (the OpenAPI contract the API types are
# generated from). The root compose.yaml passes both; standalone:
#
#   docker build --build-context contracts=docs/modules/decks \
#     -t decks-web modules/decks/frontend
#
# nginx only serves files: it does not proxy the API. The browser calls the
# API base URL given at container start (DECKS_WEB_API_BASE_URL), written to
# /config.js by docker/40-decks-config.sh; the image is environment-neutral.

FROM node:24-alpine AS build
WORKDIR /src/modules/decks/frontend

# `npm ci` runs `api:generate` (postinstall), which reads the contract at
# ../../../docs/modules/decks/openapi.yaml relative to the package.
COPY --from=contracts openapi.yaml /src/docs/modules/decks/openapi.yaml
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY . .
# Typecheck (against the generated contract types) + Vite build into dist/.
RUN npm run build


FROM nginxinc/nginx-unprivileged:1.29-alpine AS runtime

COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY docker/40-decks-config.sh /docker-entrypoint.d/40-decks-config.sh
COPY --from=build /src/modules/decks/frontend/dist /usr/share/nginx/html

# The entrypoint rewrites config.js as the unprivileged nginx user (uid 101).
USER root
RUN chmod 0755 /docker-entrypoint.d/40-decks-config.sh \
    && chown 101:101 /usr/share/nginx/html/config.js
USER 101

EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
