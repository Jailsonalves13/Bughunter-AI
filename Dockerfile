FROM node:20-bookworm-slim AS node
FROM python:3.12-slim
# Node 20 só para o serviço do canal de WhatsApp (Baileys, sem navegador).
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
WORKDIR /app
COPY bot_simple.py bot.py requirements.txt ./
COPY whatsapp/package.json whatsapp/package-lock.json ./whatsapp/
RUN pip install --no-cache-dir -r requirements.txt \
    && cd whatsapp && npm ci --omit=dev
COPY whatsapp/index.js whatsapp/helpers.mjs whatsapp/config.json whatsapp/recipients.json ./whatsapp/
COPY start.sh ./
# O token NUNCA vai no Dockerfile. Ele vai como variável de ambiente
# TELEGRAM_BOT_TOKEN na hospedagem (Railway / Render).
# start.sh roda o bot do Telegram (principal) + o serviço do WhatsApp.
CMD ["sh", "start.sh"]
