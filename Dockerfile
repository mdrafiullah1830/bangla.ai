# One image with the chat page, the API and the collected articles.
FROM node:22-slim AS build
WORKDIR /app
COPY ui-client/package*.json ui-client/
COPY backend/package*.json backend/
RUN npm ci --prefix ui-client && npm ci --prefix backend
COPY ui-client ui-client
COPY backend backend
RUN npm run build --prefix ui-client && npm run build --prefix backend && npm prune --omit=dev --omit=optional --prefix backend

FROM node:22-slim
ENV NODE_ENV=production
WORKDIR /app
COPY --from=build /app/backend/dist backend/dist
COPY --from=build /app/backend/node_modules backend/node_modules
COPY --from=build /app/backend/package.json backend/
COPY --from=build /app/ui-client/dist ui-client/dist
COPY corpus corpus
USER node
WORKDIR /app/backend
EXPOSE 5001
CMD ["node", "dist/server.js"]
