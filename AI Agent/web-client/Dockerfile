# Website: built with Vite, served by Caddy, which also proxies /api to the
# gateway and gets HTTPS certificates automatically for a real domain.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# The site calls the API on its own origin, through Caddy.
ENV VITE_API_URL=/api/v1
RUN npm run build

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
EXPOSE 80 443
