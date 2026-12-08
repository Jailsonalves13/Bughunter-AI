FROM python:3.12-slim
WORKDIR /app
COPY bot_simple.py ./
COPY bot.py ./
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# O token NUNCA vai no Dockerfile. Ele vai como variável de ambiente
# TELEGRAM_BOT_TOKEN na hospedagem (Railway / Render).
CMD ["python", "-u", "bot_simple.py"]
