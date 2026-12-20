#!/bin/sh
# Bughunter AI: bot do Telegram (principal) + serviço do canal de WhatsApp
# no MESMO serviço/container, dividindo o volume /data (caixa de saída,
# estado e sessão do WhatsApp). Se o WhatsApp cair, ele reinicia sozinho
# em 30s SEM derrubar o Telegram. Se o Telegram cair, o container cai e
# a Railway reinicia tudo.
( while true; do
    node whatsapp/index.js
    echo "[start] serviço WhatsApp encerrou; reiniciando em 30s (Telegram segue no ar)"
    sleep 30
  done ) &
exec python -u bot_simple.py
