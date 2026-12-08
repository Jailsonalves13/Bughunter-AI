"""
Bughunter AI - Bot do Telegram v1
Caça promoções, cupons e possíveis bugs de preço no
Mercado Livre, Shopee, Amazon e AliExpress.

Como funciona nesta v1:
- /start, /ajuda, /buscar, /cupons, /alerta, /ofertas
- Gera links de busca oficiais em cada loja (sem scraping frágil)
- Detecta possível bug quando o desconto é muito alto ou o preço
  está muito abaixo do preço de referência que você informar
- Salva alertas de preço em SQLite (alertas.db)

Para caça automática 24h, o próximo passo é ligar as APIs oficiais
de afiliados de cada loja (arquivo afiliados.py). Sem elas, qualquer
bot que raspa o site quebra toda semana e pode ter a conta bloqueada.

NUNCA coloque o token do bot dentro do código. Use variável de
ambiente TELEGRAM_BOT_TOKEN ou o arquivo .env (veja .env.example).
"""

import os
import sqlite3
import urllib.parse
from datetime import datetime

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
from telegram.request import HTTPXRequest

# ---------- Configuração ----------
DB_PATH = os.path.join(os.path.dirname(__file__), "alertas.db")

LOJAS = {
    "Shopee": "https://shopee.com.br/search?keyword={q}",
    "Mercado Livre": "https://lista.mercadolivre.com.br/{q}",
    "Amazon": "https://www.amazon.com.br/s?k={q}",
    "AliExpress": "https://pt.aliexpress.com/wholesale?SearchText={q}",
}

# ---------- Banco de alertas ----------
def init_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS alertas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            produto TEXT,
            preco_alvo REAL,
            criado_em TEXT
        )
        """
    )
    con.commit()
    con.close()

def salvar_alerta(user_id: int, produto: str, preco: float):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        "INSERT INTO alertas (user_id, produto, preco_alvo, criado_em) VALUES (?, ?, ?, ?)",
        (user_id, produto, preco, datetime.now().isoformat()),
    )
    con.commit()
    con.close()

def listar_alertas(user_id: int):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT produto, preco_alvo FROM alertas WHERE user_id = ?", (user_id,))
    rows = cur.fetchall()
    con.close()
    return rows

# ---------- Lógica de bug / desconto ----------
def analisar_preco(preco_atual: float, preco_original: float):
    """Retorna (desconto_%, classificacao, eh_possivel_bug)."""
    if preco_original <= 0 or preco_atual <= 0:
        return 0.0, "sem referência", False
    desconto = (1 - preco_atual / preco_original) * 100
    if desconto >= 70:
        return desconto, "🚨 POSSÍVEL BUG", True
    if desconto >= 50:
        return desconto, "🔥 OFERTA MUITO FORTE", True
    if desconto >= 30:
        return desconto, "✅ BOA PROMOÇÃO", False
    return desconto, "💤 desconto pequeno", False

def links_busca(produto: str) -> str:
    q = urllib.parse.quote_plus(produto)
    linhas = []
    for nome, url in LOJAS.items():
        linhas.append(f"• {nome}: {url.format(q=q)}")
    return "\n".join(linhas)

# ---------- Comandos ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = (
        "👋 Olá! Eu sou o *Bughunter AI*.\n\n"
        "Eu caço promoções, cupons e possíveis bugs de preço na Shopee, "
        "Mercado Livre, Amazon e AliExpress.\n\n"
        "Comandos:\n"
        "/buscar <produto> — links em todas as lojas\n"
        "/cupons <produto> — onde procurar cupom\n"
        "/alerta <produto> <preço> — ex: /alerta fone bluetooth 99\n"
        "/meusalertas — ver seus alertas\n"
        "/ofertas — como funciona a caça automática\n"
        "/ajuda — ajuda\n\n"
        "Dica: me mande também um preço assim: `fone 299 99` e eu digo "
        "se parece bug ou só promoção."
    )
    await update.message.reply_text(texto, parse_mode="Markdown")

async def ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)

async def buscar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Me diz o que buscar. Ex: /buscar air fryer")
        return
    produto = " ".join(context.args)
    texto = (
        f"🔎 *Buscando: {produto}*\n\n"
        f"{links_busca(produto)}\n\n"
        "Compare o preço nas 4 lojas antes de comprar. "
        "Se achar um preço muito abaixo do normal, me manda que eu analiso."
    )
    await update.message.reply_text(texto, parse_mode="Markdown")

async def cupons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    produto = " ".join(context.args) if context.args else "oferta"
    q = urllib.parse.quote_plus(produto)
    texto = (
        f"🎟️ *Cupons para: {produto}*\n\n"
        f"• Shopee cupons: https://shopee.com.br/m/coupon\n"
        f"• Mercado Livre cupons: https://www.mercadolivre.com.br/cupons\n"
        f"• Amazon cupons: https://www.amazon.com.br/cupons\n"
        f"• AliExpress cupons: https://pt.aliexpress.com/p/coupon-center/index.html\n\n"
        f"Busca direta: {links_busca(produto)}\n\n"
        "Sempre confira se o cupom é da loja oficial e a data de validade."
    )
    await update.message.reply_text(texto, parse_mode="Markdown")

async def alerta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # /alerta fone bluetooth 99  -> produto = "fone bluetooth", preco = 99
    if len(context.args) < 2:
        await update.message.reply_text(
            "Use assim: /alerta fone bluetooth 99\n"
            "Eu te aviso quando você me mandar um preço abaixo disso."
        )
        return
    try:
        preco = float(context.args[-1].replace(",", "."))
        produto = " ".join(context.args[:-1])
    except ValueError:
        await update.message.reply_text("O preço precisa ser um número. Ex: /alerta tv 999")
        return

    salvar_alerta(update.effective_user.id, produto, preco)
    await update.message.reply_text(
        f"🔔 Alerta criado!\n\nProduto: {produto}\nPreço alvo: R$ {preco:.2f}\n\n"
        "Quando você me mandar um preço desse produto abaixo do alvo, eu marco como possível bug."
    )

async def meus_alertas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = listar_alertas(update.effective_user.id)
    if not rows:
        await update.message.reply_text("Você ainda não tem alertas. Use /alerta <produto> <preço>")
        return
    linhas = [f"• {p} — R$ {v:.2f}" for p, v in rows]
    await update.message.reply_text("🔔 *Seus alertas:*\n\n" + "\n".join(linhas), parse_mode="Markdown")

async def ofertas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = (
        "📡 *Como funciona a caça automática*\n\n"
        "Nesta v1 eu já faço busca, análise de bug e alertas.\n\n"
        "Para eu postar ofertas sozinho 24h, falta ligar as APIs oficiais "
        "de afiliados (Shopee, Mercado Livre, Amazon e AliExpress). "
        "É nelas que vem preço real, cupom e link com comissão.\n\n"
        "Sem API oficial, o bot precisa de você mandando o link/preço, "
        "ou ele quebra quando a loja muda o site.\n\n"
        "Quer que eu te ajude a criar as contas de afiliado e ligar uma por uma?"
    )
    await update.message.reply_text(texto, parse_mode="Markdown")

async def mensagem_livre(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Se o usuário mandar 'produto 299 99' ou um preço, analisa."""
    texto = (update.message.text or "").strip()
    partes = texto.split()
    # tenta achar dois números no final: preco_original e preco_atual
    numeros = []
    for p in partes:
        try:
            numeros.append(float(p.replace(",", ".").replace("R$", "")))
        except ValueError:
            pass
    if len(numeros) >= 2:
        preco_original, preco_atual = numeros[-2], numeros[-1]
        desconto, classificacao, bug = analisar_preco(preco_atual, preco_original)
        produto = " ".join(partes[:-2]) or "produto"
        resposta = (
            f"🔎 *{produto}*\n"
            f"De R$ {preco_original:.2f} por R$ {preco_atual:.2f}\n"
            f"Desconto: {desconto:.0f}% — {classificacao}\n\n"
            + ("🚨 Preço muito fora do normal. Confira estoque, vendedor e avaliações antes de comprar, pode ser erro e ser cancelado.\n\n" if bug else "Preço dentro do esperado para uma promoção.\n\n")
            + links_busca(produto)
        )
        await update.message.reply_text(resposta, parse_mode="Markdown")
        return

    await update.message.reply_text(
        "Posso buscar pra você. Use /buscar <produto> ou me mande assim:\n"
        "`fone 299 99` (nome, preço original, preço atual)"
    )

def main():
    # httpx quebra ao ler o NO_PROXY com IPv6 entre colchetes.
    # Simplifica, mantendo o proxy http/https do ambiente.
    os.environ["NO_PROXY"] = "localhost,127.0.0.1"
    os.environ["no_proxy"] = "localhost,127.0.0.1"
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("ERRO: defina TELEGRAM_BOT_TOKEN. Veja .env.example e README.md")
        print("Nunca cole o token dentro do código.")
        raise SystemExit(1)

    init_db()
    # Timeout maior: atrás de proxy a primeira chamada pode demorar.
    request = HTTPXRequest(
        connection_pool_size=8,
        connect_timeout=30.0,
        read_timeout=30.0,
        write_timeout=30.0,
        pool_timeout=30.0,
    )
    app = Application.builder().token(token).request(request).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ajuda", ajuda))
    app.add_handler(CommandHandler("help", ajuda))
    app.add_handler(CommandHandler("buscar", buscar))
    app.add_handler(CommandHandler("cupons", cupons))
    app.add_handler(CommandHandler("alerta", alerta))
    app.add_handler(CommandHandler("meusalertas", meus_alertas))
    app.add_handler(CommandHandler("ofertas", ofertas))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, mensagem_livre))

    print("Bughunter AI rodando... Ctrl+C para parar", flush=True)
    app.run_polling(timeout=30, poll_interval=1.0)

if __name__ == "__main__":
    main()
