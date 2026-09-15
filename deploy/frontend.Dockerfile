FROM node:22-alpine AS build
WORKDIR /opt/vivo-sgrna/frontend
RUN corepack enable && corepack prepare pnpm@10.8.0 --activate
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend ./
COPY contracts ../contracts
RUN pnpm build

FROM nginx:1.27-alpine
COPY --from=build /opt/vivo-sgrna/frontend/dist /usr/share/nginx/html
COPY deploy/nginx/docker.conf /etc/nginx/conf.d/default.conf
