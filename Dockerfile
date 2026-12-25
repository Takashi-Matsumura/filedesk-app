# Web アプリのイメージ。Docker は操作できず、管理役と作業環境の窓口のソケットだけを使う。
# 起動のしかた（利用者、読み取り専用、待ち受け先など）は runtime/run.sh web にまとめてある
FROM node:24-slim AS build
WORKDIR /src
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build && cp -r public .next/standalone/ && cp -r .next/static .next/standalone/.next/

FROM node:24-slim
# 動かすときに要らない道具は入れておかない
RUN rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack /opt/yarn-* /usr/local/bin/yarn /usr/local/bin/yarnpkg
WORKDIR /app
COPY --from=build /src/.next/standalone ./
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=8120 FILEDESK_HOSTS=localhost:8120,127.0.0.1:8120
USER node
CMD ["node", "server.js"]
