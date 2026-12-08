"""
Bughunter AI - versão simples, sem httpx.
Usa só a biblioteca padrão do Python (urllib), que funciona atrás
do proxy deste ambiente. É a versão que fica ligada aqui para teste.

Mesmos comandos da v1: /start /buscar /cupons /alerta /meusalertas /ofertas
"""
import json
import os
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime

DB_PATH = "/data/alertas.db" if os.path.isdir("/data") else os.path.join(os.path.dirname(__file__), "alertas.db")

# Avisos automáticos no formato Wolf Ofertas / juao-cupons / Nerd Ofertas, que o usuário mandou COMO MODELO.
# Os produtos/cupons dos prints NÃO são para postar — são só o formato.
# Formato produto: 🔥 Nome - R$ preço + cupom da categoria + link específico do produto
# Formato cupom: 🔥 Cupom Loja em Selecionados + 🏷️ % OFF + código + 🔗 Lista
# Formato Shopee: ➡️ Nome + ✅ R$ preço + 🏷 Desconto na finalização ou com o cupom, se tiver disponível para esse produto dessa categoria + 🛒 link específico
# Cupons abaixo são os de hoje, 08/12/2026, encontrados em busca pública — não são dos prints.
PRODUTOS = [
    ("mop-spray", "➡️ Mop Spray Rodo Mágico com Reservatório\n\n✅ R$ 39,90 😱😱\n🏷 Desconto na finalização ou com o cupom, se tiver disponível para esse produto dessa categoria\nDe R$ 95,00 por R$ 39,90 - 58% OFF\n\n🛒 https://s.shopee.com.br/5LE5VvlXpx"),
    ("lixeira-suspensa", "➡️ Lixeira Suspensa 9 Litros com Tampa\n\n✅ R$ 30,99 😱😱\n🏷 Desconto na finalização ou com o cupom, se tiver disponível para esse produto dessa categoria\nDe R$ 91,15 por R$ 30,99 - 66% OFF\n\n🛒 https://s.shopee.com.br/2LaTmhTI4B"),
    ("mini-chapinha", "➡️ Mini Chapinha Prancha de Cabelo Portátil\n\n✅ R$ 13,99 😱😱\n🏷 Desconto na finalização ou com o cupom, se tiver disponível para esse produto dessa categoria\nDe R$ 53,81 por R$ 13,99 - 74% OFF\n\n🛒 https://s.shopee.com.br/LpOo4yTSa"),
    ("mochila-notebook", "➡️ Mochila Grande Unissex Impermeável para Notebook\n\n✅ R$ 59,90 😱😱\n🏷 Desconto na finalização ou com o cupom, se tiver disponível para esse produto dessa categoria\nDe R$ 199,67 por R$ 59,90 - 70% OFF\n\n🛒 https://s.shopee.com.br/4qHo61F8o2"),
    ("liquidificador-philco", "➡️ Liquidificador Philco 1200W 3L PH900\n\n✅ R$ 108,90 😱😱\n🏷 Desconto na finalização ou com o cupom, se tiver disponível para esse produto dessa categoria\nDe R$ 160,15 por R$ 108,90 - 32% OFF\n\n🛒 https://s.shopee.com.br/LpPYgF3zP"),
    ("escorredor-louca", "➡️ Escorredor de Louça 19 Pratos 2 Andares\n\n✅ R$ 59,94 😱😱\n🏷 Desconto na finalização ou com o cupom, se tiver disponível para esse produto dessa categoria\nDe R$ 108,98 por R$ 59,94 - 45% OFF\n\n🛒 https://s.shopee.com.br/1155bKqf1c"),
    ("caixinha-som", "➡️ Caixinha de Som Bluetooth Portátil Speaker\n\n✅ R$ 32,96 😱😱\n🏷 Desconto na finalização ou com o cupom, se tiver disponível para esse produto dessa categoria\nDe R$ 55,86 por R$ 32,96 - 41% OFF\n\n🛒 https://s.shopee.com.br/BVyimLiLL"),
    ("nivea-labial", "➡️ NIVEA Hidratante Labial Amora Shine 4,8g\n\n✅ R$ 16,99 😱😱\n🏷 Desconto na finalização ou com o cupom, se tiver disponível para esse produto dessa categoria\nDe R$ 27,85 por R$ 16,99 - 39% OFF\n\n🛒 https://s.shopee.com.br/2qWjsDhZuZ"),
]

# CUPONS: cada cupom é enviado UMA VEZ só. Depois que esgota, não repete.
# Só volta a mandar se o código for novo / reativado (código que ainda não foi enviado).
# Formato: (código, texto)
CUPONS = [
    ("MELIOFF35", "🔥Cupom Mercado Livre em Selecionados\n\n🏷️ 35% OFF, Limite de R$ 500 OFF\n\nCupom para copiar:\n`MELIOFF35`\n\n🔗 Lista: https://www.mercadolivre.com.br/cupons"),
    ("CUPOMPARAVOCE", "🔥Cupom Mercado Livre em Selecionados\n\n🏷️ 30% OFF, Limite de R$ 500 OFF\n\nCupom para copiar:\n`CUPOMPARAVOCE`\n\n🔗 Lista: https://www.mercadolivre.com.br/cupons"),
    ("MELIPROMOJA", "🔥Cupom Mercado Livre em Selecionados\n\n🏷️ 25% OFF, Limite de R$ 500 OFF\n\nCupom para copiar:\n`MELIPROMOJA`\n\n🔗 Lista: https://www.mercadolivre.com.br/cupons"),
    ("CASANATAL40", "🔥Cupom Amazon em Selecionados\n\n🏷️ 40% OFF em Casa e Natal\n\nCupom para copiar:\n`CASANATAL40`\n\n🔗 Lista: https://www.amazon.com.br/gp/goldbox"),
    ("ACELERA45", "🔥Cupom Amazon em Selecionados\n\n🏷️ 45% OFF em Presenteáveis de Natal\n\nCupom para copiar:\n`ACELERA45`\n\n🔗 Lista: https://www.amazon.com.br/gp/goldbox"),
    ("SHOPEE30-299", "🔥Cupom Shopee em Selecionados\n\n🏷️ R$ 30 OFF em compras acima de R$ 299\n\n🔗 Resgatar: https://shopee.com.br/"),
    ("TDP3", "🔥Cupom AliExpress em Selecionados\n\n🏷️ R$ 45 OFF em compras acima de R$ 350\n\nCupom para copiar:\n`TDP3`\n\n🔗 Lista: https://pt.aliexpress.com/"),
    ("TDP1", "🔥Cupom AliExpress em Selecionados\n\n🏷️ R$ 12 OFF em compras acima de R$ 95\n\nCupom para copiar:\n`TDP1`\n\n🔗 Lista: https://pt.aliexpress.com/"),
]

# Compatibilidade: OFERTAS_MODELO agora é só produtos + cupons ainda não enviados
OFERTAS_MODELO = [texto for _, texto in PRODUTOS] + [texto for _, texto in CUPONS]

LOJAS = {
    "Shopee": "https://shopee.com.br/search?keyword={q}",
    "Mercado Livre": "https://lista.mercadolivre.com.br/{q}",
    "Amazon": "https://www.amazon.com.br/s?k={q}",
    "AliExpress": "https://pt.aliexpress.com/wholesale?SearchText={q}",
}

def init_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        """CREATE TABLE IF NOT EXISTS alertas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, produto TEXT, preco_alvo REAL, criado_em TEXT
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS inscritos (
            user_id INTEGER PRIMARY KEY,
            username TEXT, criado_em TEXT
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS cupons_enviados (
            codigo TEXT PRIMARY KEY,
            enviado_em TEXT
        )"""
    )
    cur.execute(
        """CREATE TABLE IF NOT EXISTS produtos_enviados (
            produto TEXT PRIMARY KEY,
            enviado_em TEXT
        )"""
    )
    con.commit()
    con.close()

def salvar_inscrito(user_id, username):
    if not user_id:
        return
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        "INSERT OR REPLACE INTO inscritos (user_id, username, criado_em) VALUES (?, ?, ?)",
        (user_id, username or "", datetime.now().isoformat()),
    )
    con.commit()
    con.close()

def listar_inscritos():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT user_id FROM inscritos")
    rows = [r[0] for r in cur.fetchall()]
    con.close()
    return rows

def cupom_ja_enviado(codigo):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT 1 FROM cupons_enviados WHERE codigo = ?", (codigo,))
    ja = cur.fetchone() is not None
    con.close()
    return ja

def marcar_cupom_enviado(codigo):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("INSERT OR REPLACE INTO cupons_enviados (codigo, enviado_em) VALUES (?, ?)", (codigo, datetime.now().isoformat()))
    con.commit()
    con.close()

def produto_ja_enviado(pid):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT 1 FROM produtos_enviados WHERE produto = ?", (pid,))
    ja = cur.fetchone() is not None
    con.close()
    return ja

def marcar_produto_enviado(pid):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("INSERT OR REPLACE INTO produtos_enviados (produto, enviado_em) VALUES (?, ?)", (pid, datetime.now().isoformat()))
    con.commit()
    con.close()

def proximo_aviso(idx_produto):
    """Retorna (texto, novo_idx, codigo_cupom_ou_None, pid_produto_ou_None) ou (None, idx, None, None) se tudo já foi enviado.
    NADA repete: produto e cupom, uma vez só."""
    for codigo, texto in CUPONS:
        if not cupom_ja_enviado(codigo):
            return texto, idx_produto, codigo, None
    for pid, texto in PRODUTOS:
        if not produto_ja_enviado(pid):
            return texto, idx_produto, None, pid
    return None, idx_produto, None, None

def texto_aviso_automatico(idx):
    return PRODUTOS[idx % len(PRODUTOS)][1]

def auto_poster(tg):
    """Thread que manda avisos automáticos no formato Wolf Ofertas, 24h.
    Primeiro aviso 30 segundos depois de ligar, depois 1x a cada 1 minuto, em rodízio."""
    print("Avisos automáticos ligados: primeiro em 30s, depois a cada 1 min", flush=True)
    time.sleep(30)
    idx = 0
    while True:
        try:
            inscritos = listar_inscritos()
            if inscritos:
                texto, idx, codigo_cupom, pid_produto = proximo_aviso(idx)
                if texto is None:
                    print("Tudo já enviado uma vez só: aguardando novos produtos/cupons, sem repetir", flush=True)
                    time.sleep(60)
                    continue
                if codigo_cupom:
                    marcar_cupom_enviado(codigo_cupom)
                    print(f"Cupom enviado uma vez só: {codigo_cupom} - não vai repetir", flush=True)
                if pid_produto:
                    marcar_produto_enviado(pid_produto)
                    print(f"Produto enviado uma vez só: {pid_produto} - não vai repetir", flush=True)
                for user_id in inscritos:
                    try:
                        ok = tg.send(user_id, texto)
                        print(f"Aviso automático enviado para {user_id}: ok={ok}", flush=True)
                    except Exception as e:
                        print(f"Erro ao enviar aviso automático para {user_id}: {e}", flush=True)
            else:
                print("Avisos automáticos: ninguém inscrito ainda, aguardando /start", flush=True)
        except Exception as e:
            print(f"Erro no auto_poster: {e}", flush=True)
        time.sleep(60)

def salvar_alerta(user_id, produto, preco):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        "INSERT INTO alertas (user_id, produto, preco_alvo, criado_em) VALUES (?, ?, ?, ?)",
        (user_id, produto, preco, datetime.now().isoformat()),
    )
    con.commit()
    con.close()

def listar_alertas(user_id):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT produto, preco_alvo FROM alertas WHERE user_id = ?", (user_id,))
    rows = cur.fetchall()
    con.close()
    return rows

def analisar_preco(preco_atual, preco_original):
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

def links_busca(produto):
    q = urllib.parse.quote_plus(produto)
    return "\n".join(f"• {nome}: {url.format(q=q)}" for nome, url in LOJAS.items())

class Telegram:
    def __init__(self, token):
        self.base = f"https://api.telegram.org/bot{token}"

    def _post(self, method, payload):
        data = json.dumps(payload).encode()
        last_err = None
        for tentativa in range(1, 4):
            try:
                req = urllib.request.Request(
                    self.base + "/" + method,
                    data=data,
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    return json.loads(resp.read().decode())
            except Exception as e:
                last_err = e
                print(f"Tentativa {tentativa}/3 {method} falhou: {e}", flush=True)
                time.sleep(1 * tentativa)
        raise last_err

    def get_updates(self, offset=None, timeout=10):
        payload = {"timeout": timeout}
        if offset:
            payload["offset"] = offset
        return self._post("getUpdates", payload)

    def send(self, chat_id, text):
        result = self._post("sendMessage", {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"})
        print(f"Resposta enviada para {chat_id}: ok={result.get('ok')}", flush=True)
        return result

    def delete_webhook(self):
        try:
            return self._post("deleteWebhook", {"drop_pending_updates": False})
        except Exception as e:
            print(f"Aviso deleteWebhook: {e}", flush=True)
            return None

def texto_start():
    return (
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
        "✅ Você já está inscrito nos avisos automáticos: eu mando promoções "
        "e cupons sozinho, a cada 1 minuto, sem você precisar mandar comando.\n\n"
        "Dica: me mande também um preço assim: `fone 299 99` e eu digo "
        "se parece bug ou só promoção."
    )

def responder(tg, chat_id, user_id, texto, username=None):
    texto = texto.strip()
    if not texto:
        return
    partes = texto.split()
    cmd = partes[0].lower().split("@")[0]
    args = partes[1:]

    if cmd in ("/start", "/ajuda", "/help"):
        # Inscreve o chat (privado ou grupo) para receber avisos automáticos
        salvar_inscrito(chat_id, username)
        tg.send(chat_id, texto_start())
        return

    if cmd == "/buscar":
        if not args:
            tg.send(chat_id, "Me diz o que buscar. Ex: /buscar air fryer")
            return
        produto = " ".join(args)
        tg.send(chat_id, f"🔎 *Buscando: {produto}*\n\n{links_busca(produto)}\n\nCompare o preço nas 4 lojas antes de comprar. Se achar um preço muito abaixo do normal, me manda que eu analiso.")
        return

    if cmd == "/cupons":
        produto = " ".join(args) if args else "oferta"
        tg.send(chat_id,
            f"🎟️ *Cupons para: {produto}*\n\n"
            "• Shopee cupons: https://shopee.com.br/m/coupon\n"
            "• Mercado Livre cupons: https://www.mercadolivre.com.br/cupons\n"
            "• Amazon cupons: https://www.amazon.com.br/cupons\n"
            "• AliExpress cupons: https://pt.aliexpress.com/p/coupon-center/index.html\n\n"
            f"Busca direta: {links_busca(produto)}\n\n"
            "Sempre confira se o cupom é da loja oficial e a data de validade.")
        return

    if cmd == "/alerta":
        if len(args) < 2:
            tg.send(chat_id, "Use assim: /alerta fone bluetooth 99")
            return
        try:
            preco = float(args[-1].replace(",", "."))
            produto = " ".join(args[:-1])
        except ValueError:
            tg.send(chat_id, "O preço precisa ser um número. Ex: /alerta tv 999")
            return
        salvar_alerta(user_id, produto, preco)
        tg.send(chat_id, f"🔔 Alerta criado!\n\nProduto: {produto}\nPreço alvo: R$ {preco:.2f}")
        return

    if cmd == "/meusalertas":
        rows = listar_alertas(user_id)
        if not rows:
            tg.send(chat_id, "Você ainda não tem alertas. Use /alerta <produto> <preço>")
            return
        linhas = "\n".join(f"• {p} — R$ {v:.2f}" for p, v in rows)
        tg.send(chat_id, "🔔 *Seus alertas:*\n\n" + linhas)
        return

    if cmd == "/ofertas":
        tg.send(chat_id,
            "📡 *Como funciona a caça automática*\n\n"
            "✅ Já está ligada: eu mando promoções e cupons sozinho, a cada 1 minuto, "
            "para quem deu /start — incluindo este grupo, se você me adicionar nele "
            "e mandar /start aqui.\n\n"
            "Para preço real e link com comissão, o próximo passo é ligar as APIs "
            "oficiais de afiliados (Shopee, Mercado Livre, Amazon e AliExpress).")
        return

    # Texto livre: tenta achar dois números no final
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
        extra = "🚨 Preço muito fora do normal. Confira estoque, vendedor e avaliações antes de comprar, pode ser erro e ser cancelado.\n\n" if bug else "Preço dentro do esperado para uma promoção.\n\n"
        tg.send(chat_id,
            f"🔎 *{produto}*\nDe R$ {preco_original:.2f} por R$ {preco_atual:.2f}\n"
            f"Desconto: {desconto:.0f}% — {classificacao}\n\n{extra}{links_busca(produto)}")
        return

    tg.send(chat_id, "Posso buscar pra você. Use /buscar <produto> ou me mande assim:\n`fone 299 99` (nome, preço original, preço atual)")

def main():
    os.environ["NO_PROXY"] = "localhost,127.0.0.1"
    os.environ["no_proxy"] = "localhost,127.0.0.1"
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("ERRO: defina TELEGRAM_BOT_TOKEN")
        raise SystemExit(1)
    init_db()
    tg = Telegram(token)
    print("Bughunter AI (versão simples) rodando... Ctrl+C para parar", flush=True)
    try:
        me = tg._post("getMe", {})
        print(f"Conectado como: {me.get('result', {}).get('username')}", flush=True)
    except Exception as e:
        print(f"Aviso getMe: {e}", flush=True)
    tg.delete_webhook()
    threading.Thread(target=auto_poster, args=(tg,), daemon=True).start()

    offset = None
    while True:
        try:
            data = tg.get_updates(offset=offset, timeout=10)
            if not data.get("ok"):
                print(f"getUpdates não-ok: {data}", flush=True)
                time.sleep(2)
                continue
            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message") or {}
                chat = msg.get("chat", {})
                chat_id = chat.get("id")
                user = msg.get("from", {})
                text = msg.get("text", "")
                if chat_id and text:
                    print(f"Mensagem de {user.get('username')}: {text[:120]}", flush=True)
                    try:
                        responder(tg, chat_id, user.get("id"), text, username=user.get("username"))
                    except Exception as e:
                        print(f"Erro ao responder {user.get('username')}: {e}", flush=True)
        except Exception as e:
            print(f"Erro no polling, tentando de novo em 3s: {e}", flush=True)
            time.sleep(3)

if __name__ == "__main__":
    main()
