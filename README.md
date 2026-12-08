# Bughunter AI — Bot do Telegram

Caça promoções, cupons e possíveis bugs de preço no Mercado Livre, Shopee, Amazon e AliExpress.

## O que eu analisei

Você me passou só o ID do bot (`899...` — não vou repetir o número completo aqui por segurança). Com só o ID não dá para ver o código antigo, porque o @BotFather só cria a identidade do bot, não o programa dele.

Então eu criei a v1 completa do zero, pronta para terminar e ligar.

## O que a v1 já faz

- `/start` — apresentação
- `/buscar air fryer` — links de busca nas 4 lojas
- `/cupons fone` — páginas oficiais de cupons
- `/alerta fone bluetooth 99` — salva alerta de preço
- `/meusalertas` — lista seus alertas
- Mandar `fone 299 99` — analisa se é bug, oferta forte ou desconto pequeno
- Classificação de bug: desconto a partir de 50% = oferta muito forte, a partir de 70% = possível bug

## Como rodar

1. No Telegram, fale com @BotFather e pegue o token do Bughunter AI. Não compartilhe ele no chat.
2. No computador/servidor:
```bash
cd bughunter-ai
python -m venv .venv
source .venv/bin/activate  # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# edite o .env e cole o token
python bot.py
```
3. Abra o bot no Telegram e mande `/start`.

## O que falta para ele postar sozinho 24h

Ligar as APIs oficiais de afiliados de cada loja. É de lá que vem preço real, estoque e link com comissão. Sem isso, o bot depende de você mandar o preço/link, ou de raspar o site — que quebra sempre que a loja muda.

Próximos passos sugeridos:
1. Criar conta de afiliado na Shopee, Mercado Livre, Amazon e AliExpress
2. Ligar uma loja por vez no arquivo `afiliados.py` (a criar)
3. Colocar o bot para rodar 24h num servidor (ex: VPS, Railway, Render)

## Arquivos

- `bot.py` — bot completo
- `requirements.txt` — dependências
- `.env.example` — modelo de configuração, sem token
- `alertas.db` — criado automaticamente ao rodar, guarda os alertas
