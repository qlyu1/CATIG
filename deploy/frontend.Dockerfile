FROM node:22-alpine AS build
WORKDIR /opt/vivo-sgrna/frontend
RUN corepack enable && corepack prepare pnpm@10.8.0 --activate
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend ./
COPY docs/site ../docs/site
RUN pnpm build

FROM nginx:1.27-alpine
RUN apk add --no-cache ca-certificates && update-ca-certificates
ENV API_URL=http://api:8000
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
ENV NGINX_ENVSUBST_FILTER="^(API_URL|NGINX_LOCAL_RESOLVERS)$"
COPY --from=build /opt/vivo-sgrna/frontend/dist /usr/share/nginx/html
COPY deploy/nginx/docker.conf /etc/nginx/templates/default.conf.template
