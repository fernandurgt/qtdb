# Static React build served by nginx-unprivileged: runs as non-root,
# listens on 8080 and keeps pid/temp paths under /tmp, so it works with a
# read-only root filesystem plus a small tmpfs on /tmp (see compose).
FROM node:20-alpine AS build
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /build/dist /usr/share/nginx/html
EXPOSE 8080
