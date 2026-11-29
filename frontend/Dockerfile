FROM node:24-alpine

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit

COPY . .
# Ship the production build (type-checked), not the dev server: faster first load, and it works on any hostname.
RUN npm run build

EXPOSE 5173
# vite preview serves dist/ with the same /api proxy as the dev server (target: VITE_API_PROXY_TARGET).
CMD ["npx", "vite", "preview", "--host", "0.0.0.0", "--port", "5173"]
