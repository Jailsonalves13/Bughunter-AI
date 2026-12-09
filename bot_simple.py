"""
Bughunter AI - versão simples, sem httpx.
Usa só a biblioteca padrão do Python (urllib), que funciona atrás
do proxy deste ambiente. É a versão que fica ligada aqui para teste.

Mesmos comandos da v1: /start /buscar /cupons /alerta /meusalertas /ofertas
"""
import json
import os
import re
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
# Formato produto, curto: ➡️ Nome + ✅ R$ preço + 🛒 link específico
# Regra: só coloca cupom se o produto tiver desconto com cupom da plataforma; se não tiver, só o valor real.
# Cupons abaixo são os de hoje, 08/12/2026, encontrados em busca pública — não são dos prints.
# Formato Wolf Ofertas, curto: foto (preview do link) + 🔥 Nome - R$ preço + cupom se tiver + link específico
# Regra: só coloca cupom se o produto tiver desconto com cupom da plataforma; se não tiver, só o valor real. Sem descrição de finalização.
PRODUTOS = [
    # Links Mercado Livre com a etiqueta de afiliado do Jailson (matt_tool=62475151, matt_word=alvesjailson56) — trocados em 08/12/2026; links meli.la antigos eram de outros afiliados.
    ("laikou-sakura", "🔥 LAIKOU Sakura Skin Care Set 4pcs - R$ 33,99\n\nhttps://shopee.com.br/search?keyword=laikou%20sakura%20skin%20care"),
    ("kit-organizador-banheiro", "🔥 Kit Organizador Banheiro Pia Bandeja Porta Escova - R$ 39,90\n\nhttps://s.shopee.com.br/qlfzqfxga"),
    ("creme-tododia", "🔥 Creme para o Corpo Tododia Ameixa e Flor de Baunilha 400ml - R$ 48,69\n\nhttps://shopee.com.br/search?keyword=creme%20tododia%20ameixa%20baunilha"),
    ("shampoo-vichy", "🔥 Shampoo Antiqueda Vichy Dercos Energy+ Refil 200g - R$ 52,00\n\nhttps://www.amazon.com.br/dp/B0C3SM52XX", "https://m.media-amazon.com/images/I/510kJxbATiL._AC_SL400_.jpg"),
    ("wd40", "🔥 WD-40 Fórmula Original Aerossol 300ml - R$ 35,00\n\nhttps://www.amazon.com.br/dp/B07CV2JXNH", "https://m.media-amazon.com/images/I/51W5xx8E-JL._AC_SL400_.jpg"),
    ("maquina-brastemp", "🔥 Máquina de Lavar Brastemp 14kg BWJ14A9 220v - R$ 1.691,00\n\nhttps://www.amazon.com.br/dp/B0G4WLCTDW", "https://m.media-amazon.com/images/I/41yCEtKOYwL._AC_SL400_.jpg"),
    ("ar-electrolux", "🔥 Ar-condicionado Split Electrolux MaxComfort 12.000 BTUs - R$ 1.898,00\n\nhttps://www.amazon.com.br/s?k=ar+condicionado+electrolux+12000+btus"),
    ("calca-legging", "🔥 Calça Legging Yoga Flare Wide Leg Treino - R$ 52,99\n\nhttps://shopee.com.br/search?keyword=calca%20legging%20yoga%20flare"),
    # Novos 08/12/2026 (busca rápida 13:53) — todos com 40%+ OFF, verificados em posts de hoje
    ("mop-centrifuga", "🔥 Mop c/ Cabo 140cm + 2 Refis - Balde Centrífuga Inox - R$ 59,90\n\nhttps://s.shopee.com.br/9zzv0HYQ3U"),
    ("kit-mantas-bebe", "🔥 Kit 2 Mantas Bebê Cobertor Macia Quentinha Enxoval - R$ 29,99\n\nhttps://s.shopee.com.br/3VmQck3FYe"),
    ("percarbonato-sodio", "🔥 Percarbonato de Sódio Oxy Power Limpeza Remove Manchas - R$ 7,99\n\nhttps://s.shopee.com.br/9zzvFKMIib"),
    ("extensao-filtro-linha", "🔥 Extensão Filtro de Linha Segurança 5 Tomadas - R$ 31,99\n\nhttps://s.shopee.com.br/3qPHnpgB0X"),
    ("mouse-vertical", "🔥 Mouse Vertical Sem Fio Bluetooth 2.4G Ergonômico Recarregável - R$ 34,95\n\nhttps://s.shopee.com.br/4VexhRArJf"),
    ("caixa-organizadora-94l", "🔥 Caixa Organizadora 94L p/ Roupas c/ Tampa Anti-Poeira - R$ 22,47\n\nhttps://s.shopee.com.br/70MIhU0fJL"),
    ("kit-lego-pokemon", "🔥 Kit LEGO Pokémon - R$ 839,00\n-Cupom: `NATALFELIZ` (40% OFF no APP)\n\nhttps://link.amazon/B0g038xl8"),
    # Novos 08/12/2026 (busca rápida 14:01) — todos com 40%+ OFF, verificados em posts de hoje
    ("frigideira-tramontina-24cm", "🔥 Frigideira Funda Antiaderente Tramontina 24cm - R$ 72,99\n\nhttps://s.shopee.com.br/9fN4m7pBJE"),
    ("bone-rabo-cavalo", "🔥 Boné De Beisebol De Rabo De Cavalo Alto - R$ 19,98\n\nhttps://s.shopee.com.br/9pgUwnPHWB"),
    ("detergente-percarbonato-1kg", "🔥 Detergente em Pó Lava Louça c/ Percarbonato 1kg - R$ 18,00\n\nhttps://s.shopee.com.br/7AfixwWXRt"),
    ("octopath-traveler-2-switch2", "🔥 Octopath Traveler II Nintendo Switch 2 - R$ 149,00\n-Somente no APP (assinante Prime)\n\nhttps://link.amazon/B08ecQn8u"),
    ("play-doh-dentista", "🔥 Play-Doh Massinha Dentista com Acessórios e 2 Potes - R$ 23,00\n\nhttps://link.amazon/B02AryWuE"),
    ("play-doh-mini-safari", "🔥 Conjunto de Massinha Play-Doh Mini Safari - R$ 19,00\n\nhttps://link.amazon/B02brrd6i"),
    ("kit-chocotone-panettone", "🔥 Kit Chocotone 400g + Panettone Frutas Bauducco 400g - R$ 32,99\n\nhttps://s.shopee.com.br/1gK3uFot5H"),
    ("carrinho-graco-outpace", "🔥 Carrinho de Bebê Graco Outpace LX Cohen Cinza - R$ 658,00\n\nhttps://link.amazon/B0f0xih0m"),
    ("headphone-i2go-550", "🔥 Headphone Bass 550 i2GO ANC 33h de bateria - R$ 78,00\n\nhttps://link.amazon/B0gKBxxhv"),
    ("balanca-digital-sf400", "🚨 BUG DE PREÇO 🔥 Balança Digital de Cozinha SF-400 até 10kg - R$ 1,00\n\nhttps://link.amazon/B09u4hzeS"),
    ("lattafa-khamrah", "🔥 Lattafa Khamrah Qahwa Eau de Parfum 100ml - R$ 173,00\n\nhttps://link.amazon/B01WYzljY"),
    ("camisa-puma-teamrise", "🔥 Camisa Puma Team Rise Masculina - R$ 31,00\n\nhttps://ofertou.ai/XNdy-Magalu"),
    ("fritadeira-oster-6l", "🔥 Fritadeira DiamondTech Oster 6L com Visor Transparente 220V - R$ 348,00\n\nhttps://link.amazon/B0dZk1ykf"),
    ("escova-secadora-dfjn", "🔥 Escova Secadora Profissional Seca Alisa E Modela Cabelo Com Cabo - R$ 30,00\n-Cupom: `CUPOMESCOVA10`\n-Somente no APP\n\nhttps://ofertou.ai/wt37-Magalu"),
    # Novos 08/12/2026 (busca rápida 15:14) — 40%+ OFF, verificados em posts de hoje
    ("casa-barbie-sonhos", "🔥 Casa dos Sonhos da Barbie - R$ 829,00\n\nhttps://link.amazon/B0ecNl7WF"),

    ("protetor-solar-fps70", "🔥 Protetor Solar Facial FPS 70 Antissinais Toque Seco 50g - R$ 35,00\n\nhttps://shopee.com.br/Protetor-Solar-Facial-FPS-70-Antissinais-Clareia-a-pele-Toque-Seco-50g-i.1755668890.58271891685"),
    ("ima-pesca-neodimio", "🚨 BUG DE PREÇO 🔥 Ímã de Pesca Esportiva de Neodímio Tração 200kg com Corda - R$ 54,99\n\nhttps://shopee.com.br/Ímã-de-Pesca-Esportiva-de-Neodímio-com-Tração-de-200-kg-e-Corda-Resistente-i.1741565525.58270421298"),
    ("protetor-timmi-50fps", "🔥 Protetor Solar TIMMI Beauty 50 FPS Aloe Vera 50g - R$ 66,99\n\nhttps://shopee.com.br/Protetor-Solar-TIMMI-Beauty-50-FPS-PA-Aloe-Vera-50g-Proteção-UVB-UVA-i.1926409865.58270521939"),
    ("mascara-cilios-sace", "🔥 Máscara para Cílios SACE LADY Efeito Volumizador à Prova d'Água - R$ 56,99\n\nhttps://shopee.com.br/Máscara-para-Cílios-SACE-LADY-Efeito-Volumizador-e-à-Prova-d'Água-i.1926409865.58268887861"),
    ("lapis-sobrancelha-sace", "🔥 Lápis de Sobrancelhas em Gel SACE LADY à Prova d'Água - R$ 66,99\n\nhttps://shopee.com.br/Lápis-de-Sobrancelhas-em-Gel-SACE-LADY-À-Prova-d’Água-e-de-Longa-Duração-i.1926409865.58268896683"),
    ("kit-pneu-westlake", "🔥 Kit 4 Pneu 175/75r14 Westlake Aro 14 - R$ 1.090,11\n\nhttps://shopee.com.br/Kit-4-Pneu-175-75r14-87t-Z-108-Westlake-Aro-14-i.1311725041.58265313478"),
    ("chinelo-havaianas", "🔥 Chinelo Havaianas Brasil Bandeira Original - R$ 39,00\n\nhttps://produto.mercadolivre.com.br/MLB-5300504104-chinelo-havaianas-brasil-bandeira-bandeirinha-original-cores-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("patinete-honeywhale", "🔥 Patinete Elétrico Honeywhale M1 Lite 500W - R$ 1.007,00\n\nhttps://www.mercadolivre.com.br/honeywhale-m1-lite-patinete-eletrico-adulto-500w-25kmh-16km-120kg-scooter-eletrica-velocidade-juvenil-dobravel-autonomia-de-aplicativo-bluetooth-carge-pneus-solidos-de-85-polegadas-preto-vermelho/p/MLB56689122?matt_tool=62475151&matt_word=alvesjailson56"),
    ("piscina-inflavel-mor", "🔥 Piscina Inflável Fun Redonda 1400L com Kit Reparo Mor - R$ 125,28\n\nhttps://www.mercadolivre.com.br/piscina-inflavel-fun-redonda-1400l-com-kit-reparo-mor/p/MLB10923645?matt_tool=62475151&matt_word=alvesjailson56"),
    ("kit-cuecas-boxer", "🔥 Kit com 5 Cuecas Boxer Masculina Microfibra - R$ 39,99\n\nhttps://produto.mercadolivre.com.br/MLB-2758900183-kit-com-5-cuecas-boxer-masculina-microfibra-original-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 15:18) — 40%+ OFF, preços conferidos hoje no Honest Price / Bluesky
    ("fone-dapon-h02d", "🔥 Fone de Ouvido Bluetooth Dapon H02D - R$ 75,00\n\nhttps://www.mercadolivre.com.br/fone-de-ouvido-bluetooth-dapon-h02d-bluetooth-51-modo-sem-fio-e-p2-35mm-dobravel-almofadas-maciasmicrofone-integrado-controle-no-fone-carregamento-tipo-c-preto/p/MLB24117280?matt_tool=62475151&matt_word=alvesjailson56"),
    ("whey-core-70", "🔥 Whey Core 70% Proteína Concentrada Chocolate 900g - 30 Doses - R$ 72,90\n\nhttps://www.mercadolivre.com.br/whey-core-70-proteina-concentrada-chocolate-900g-30-doses/p/MLB74125006?matt_tool=62475151&matt_word=alvesjailson56"),
    ("tormented-souls-2-ps5", "🔥 Tormented Souls 2 PS5 Mídia Física - R$ 149,99\n\nhttps://www.mercadolivre.com.br/tormented-souls-2-ps5-midia-fisica/p/MLB57477793?matt_tool=62475151&matt_word=alvesjailson56"),
    ("pre-treino-evolution", "🔥 Pré-treino Evolution 300G Termogênico Melancia - Soldiers Nutrition - R$ 44,90\n\nhttps://www.mercadolivre.com.br/pre-treino-evolution-300g-termogenico-melancia-soldiers-nutrition/p/MLB29149224?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 15:22) — 40%+ OFF, preços conferidos hoje no Honest Price
    ("tenis-fila-maxxi-lite", "🔥 Tênis Masculino Fila Maxxi Lite Preto Corrida Leve - R$ 178,49\n-Cupom: `LOOKDODIA`\n\nhttps://produto.mercadolivre.com.br/MLB-4208176193-tenis-masculino-fila-maxxi-lite-preto-corrida-leve-corrida-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("camiseta-termica-puma", "🔥 Camiseta Térmica Feminina UV50+ Puma Manga Curta Original - R$ 69,00\n\nhttps://produto.mercadolivre.com.br/MLB-3734948407-camiseta-termica-feminina-uv50-puma-manga-curta-original-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("kit-camisetas-academia-dryfit", "🔥 Kit 3 Camisetas Masculina Academia Dry Fit UV+ Anti Suor - R$ 105,00\n-Cupom: `LOOKDODIA`\n\nhttps://produto.mercadolivre.com.br/MLB-2659327084-kit-3-camisetas-masculina-academia-dry-fit-uv-anti-suor-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("kit-cronograma-lola", "🔥 Kit Cronograma Capilar Lola Cosmetics Be(m) Dita Ghee 3 Produtos - R$ 36,18\n-Cupom: `PORTO15OFF`\n\nhttps://www.amazon.com.br/dp/B0DKVJ1HWB", "https://m.media-amazon.com/images/I/71K-GAoX50L._AC_SL400_.jpg"),
    ("racao-origens-gatos-10kg", "🔥 Ração Origens Class Gatos Castrados Salmão e Frango 10 Kg - R$ 149,98\n\nhttps://www.mercadolivre.com.br/racao-origens-class-gatos-castrados-salmao-e-frango-10-kg/p/MLB50362749?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 15:28) — todos com 40%+ OFF, preços conferidos hoje no Honest Price
    ("tenis-fila-racer-speedzone", "🔥 Tênis Fila Racer Speedzone Feminino Corrida - R$ 340,00\n-Cupom: `LOOKDODIA`\n\nhttps://produto.mercadolivre.com.br/MLB-5813023234-tnis-fila-racer-speedzone-feminino-corrida-e-maratona-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("kit-camisetas-gola-v-polo", "🔥 Kit 3 Camisetas Gola V Polo Wear - R$ 89,00\n-Cupom: `LOOKDODIA`\n\nhttps://produto.mercadolivre.com.br/MLB-7589458214-kit-3-camisetas-gola-v-polo-wear-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("perfume-polo-blue-125ml", "🔥 Perfume Masculino Ralph Lauren Polo Blue 125ml - R$ 487,00\n\nhttps://www.mercadolivre.com.br/perfume-masculino-eau-de-toilette-ralph-lauren-polo-blue-125-ml/p/MLB6093095?matt_tool=62475151&matt_word=alvesjailson56"),
    ("rechaud-inox-3-cubas", "🔥 Rechaud Inox Retangular 3 Cubas 11L - R$ 179,90\n\nhttps://www.mercadolivre.com.br/rechaud-inox-retangular-3-cubas-13-11l-quente-frio-tampa-removivel-banho-maria-profissional-buffet-restaurante-self-service-evento-aniversario/p/MLB76494799?matt_tool=62475151&matt_word=alvesjailson56"),
    ("sache-gran-plus-caes", "🔥 Sachê Gran Plus Carne Cães Adultos 18 Sachês 100g - R$ 42,00\n\nhttps://www.mercadolivre.com.br/sache-gran-plus-carne-caes-adultos-caixa-com-18-saches-100g-cada/p/MLB22610009?matt_tool=62475151&matt_word=alvesjailson56"),
    ("espelho-organico-70x30", "🔥 Espelho Orgânico 70x30cm Moldura de Couro Café - R$ 75,00\n\nhttps://www.mercadolivre.com.br/espelho-organico-70x30cm-moldura-de-couro-cafe-decorativos-sala-premium-luxo-closet-corpo-inteiro-para-quarto-sala-camarim-hall-moderno-reforcado-prime-vmex/p/MLB68590004?matt_tool=62475151&matt_word=alvesjailson56"),
    ("mascara-matrix-food-soft", "🔥 Matrix Food For Soft Máscara Capilar Hidratante - R$ 99,00\n\nhttps://www.amazon.com.br/dp/B0C8BLTX28", "https://m.media-amazon.com/images/I/51orexokNmL._AC_SL400_.jpg"),
    ("secador-gama-eleganza-plus", "🔥 Secador de Cabelo GA.MA Italy Eleganza Plus Ceramic Ion 2100W 220v - R$ 118,73\n\nhttps://www.amazon.com.br/dp/B0C9G9KG7N", "https://m.media-amazon.com/images/I/61ldoe7m-2L._AC_SL400_.jpg"),
    # Novos 08/12/2026 (busca rápida 15:40) — 40%+ OFF, preços conferidos hoje no Honest Price, links verificados no navegador
    ("headset-fallen-morcego-pro", "🔥 Headset Gamer Fallen Morcego Pro Bluetooth e Wireless 2.4ghz 7.1 Branco e Preto - R$ 393,22\n\nhttps://www.mercadolivre.com.br/headset-gamer-fallen-morcego-pro-bluetooth-e-wireless-24ghz-71-branco-e-preto/p/MLB45123097?matt_tool=62475151&matt_word=alvesjailson56"),
    ("creatina-darklab-1kg", "🔥 Creatina Monohidratada 1kg 100% Pura - Dark Lab - R$ 63,00\n-Cupom: `MELISUPERCLUB`\n\nhttps://www.mercadolivre.com.br/creatina-monohidratada-1kg-100-pura-dark-lab/p/MLB25929487?matt_tool=62475151&matt_word=alvesjailson56"),
    ("caixa-som-basike-boombox", "🔥 Caixa De Som Portátil Bluetooth Potente 60w Basike Boombox Sem Fio 8000mah Led Rgb Ipx6 - R$ 285,00\n\nhttps://www.mercadolivre.com.br/caixa-de-som-portatil-bluetooth-potente-60w-basike-boombox-sem-fio-8000mah-led-rgb-ipx6-tws-radio-fm-hifi-para-churrasco-festa-praia-camuflagem/p/MLB81218032?matt_tool=62475151&matt_word=alvesjailson56"),
    ("vetnil-condroton-500mg", "🔥 Vetnil regenerador articular para cães Condroton 500mg 60 Cp - R$ 122,00\n\nhttps://www.mercadolivre.com.br/vetnil-regenerador-articular-para-caes-condroton-500mg-60-cp/p/MLB21622250?matt_tool=62475151&matt_word=alvesjailson56"),
    ("whey-isolate-darklab-900g", "🔥 Whey Isolate Protein Fuse 900g Dark Lab Sabor Baunilha - R$ 78,00\n\nhttps://www.mercadolivre.com.br/whey-isolate-protein-fuse-900g-dark-lab-sabor-baunilha/p/MLB19373961?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 15:43) — 40%+ OFF, preço conferido hoje no ComprarHD (-59,3% na Amazon BR)
    ("hd-toshiba-x300-14tb", "🔥 Disco Rígido Interno Toshiba X300 14TB Performance & Gaming 3,5\" SATA 7200 RPM 512MB - R$ 2.034,79\n\nhttps://www.amazon.com.br/dp/B03dASJsC"),
    # Novos 08/12/2026 (busca rápida 16:04) — BUG DE PREÇO verificado AO VIVO no navegador às 16:05 (R$ 97,72, 72% OFF, "Antes: R$ 349", sem cupom), confirmado por 3 contas independentes no Bluesky hoje
    ("tenis-vans-ultrarange-vr3", "🚨 BUG DE PREÇO 🔥 Tênis Vans Ultrarange Vr3 Neo Preto Azul Branco 34 Ao 43 - R$ 97,72\n\nhttps://produto.mercadolivre.com.br/MLB-7069019464-tnis-vans-ultrarange-vr3-neo-preto-azul-branco-34-ao-43-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novo 08/12/2026 (busca rápida 16:08) — 45% OFF, preço conferido AO VIVO no navegador às 16:10 (R$ 59,94, de R$ 109,90, selo -45% na página)
    # Novos 08/12/2026 (busca rápida 16:13) — jogos KaBuM com cupom JOGONAMAO (50% OFF em jogos selecionados), preços conferidos AO VIVO nas páginas KaBuM às 16:18–16:19; links diretos kabum.com.br/produto (sem afiliado)
    ("jogo-wwe-2k25-ps5", "🚨 BUG DE PREÇO 🔥 Jogo WWE 2K25, PS5 - R$ 72,00\n-Cupom: `JOGONAMAO` (50% OFF em jogos selecionados)\n\nhttps://www.kabum.com.br/produto/714258/jogo-wwe-2k25-ps5-tt000263ps5", "https://images.kabum.com.br/produtos/fotos/714258/jogo-wwe-2k25-ps5-tt000263ps5_1739898099_m.jpg"),
    ("jogo-borderlands-4-ps5", "🚨 BUG DE PREÇO 🔥 Jogo Borderlands 4, PS5 - R$ 102,00\n-Cupom: `JOGONAMAO` (50% OFF em jogos selecionados)\n\nhttps://www.kabum.com.br/produto/908152/jogo-borderlands-4-ps5-tt000265ps5", "https://images.kabum.com.br/produtos/fotos/908152/jogo-borderlands-4-ps5-tt000265ps5_1753820727_m.jpg"),
    ("jogo-death-stranding-2-ps5", "🚨 BUG DE PREÇO 🔥 Jogo Death Stranding 2: On The Beach, PS5 - R$ 106,00\n-Cupom: `JOGONAMAO` (50% OFF em jogos selecionados)\n\nhttps://www.kabum.com.br/produto/726389/jogo-death-stranding-2-on-the-beach-ps5-1000047637", "https://images.kabum.com.br/produtos/fotos/726389/jogo-death-stranding-2-on-the-beach-ps5-1000047637_1742926272_m.jpg"),
    ("jogo-pacman-world-2-repac-ps5", "🔥 Jogo PAC-MAN WORLD 2 Re-PAC, PS5 - R$ 95,00\n-Cupom: `JOGONAMAO` (50% OFF em jogos selecionados)\n\nhttps://www.kabum.com.br/produto/947294/jogo-pac-man-world-2-re-pac-ps5-nb000259ps5", "https://images.kabum.com.br/produtos/fotos/947294/jogo-pac-man-world-2-re-pac-ps5-nb000259ps5_1762967975_m.jpg"),
    ("jogo-final-fantasy-ix-switch", "🔥 Jogo Final Fantasy IX, Nintendo Switch - R$ 158,00\n-Cupom: `JOGONAMAO` (50% OFF em jogos selecionados)\n\nhttps://www.kabum.com.br/produto/1017068/jogo-final-fantasy-ix-nintendo-switch-se000294nsw", "https://images.kabum.com.br/produtos/fotos/1017068/jogo-final-fantasy-ix-nintendo-switch-se000294nsw_1778586886_m.jpg"),
    # Novo 08/12/2026 (busca rápida 16:48) — JOGONAMAO 50% OFF verificado AO VIVO na página KaBuM às 16:47 (R$ 205,90 → R$ 102,95 no PIX c/ cupom, válido 08/12–15/12, 500 unid.); Nerd Ofertas anunciou R$ 84, mas o preço real ao vivo é R$ 102,95 — usado o valor verificado
    ("jogo-horizon-zero-dawn-remastered-ps5", "🚨 BUG DE PREÇO 🔥 Jogo Horizon Zero Dawn Remastered, PS5 - R$ 102,95\n-Cupom: `JOGONAMAO` (50% OFF em jogos selecionados)\n\nhttps://www.kabum.com.br/produto/644468/jogo-horizon-zero-dawn-remastered-ps5-3005776", "https://images.kabum.com.br/produtos/fotos/644468/jogo-horizon-zero-dawn-remastered-ps5-3005776_1728419314_m.jpg"),
    # Novos 08/12/2026 (busca rápida 16:28) — 40%+ OFF, preços conferidos AO VIVO nas páginas ML às 16:29–16:32 (anúncios ativos, sem indicação de esgotado; página do produto exigiu login p/ confirmar estoque)
    ("vestido-longo-soltinho", "🔥 Vestido Longo Feminino Soltinho Com Alças Verão Moda Casual - R$ 56,42\n\nhttps://produto.mercadolivre.com.br/MLB-5237277476-vestido-longo-feminino-soltinho-com-alcas-vero-moda-casual-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("racao-colosso-gatos-10kg", "🔥 Ração Seca para Gatos Castrados Frango Arroz 10,1 Kg Premium Colosso - R$ 104,31\n\nhttps://www.mercadolivre.com.br/racao-seca-para-gatos-castrados-frango-arroz-101-kg-premium-colosso/p/MLB48014859?matt_tool=62475151&matt_word=alvesjailson56"),
    ("moedor-cafe-inox", "🔥 Moedor De Café Grãos Manual Compacto em Inox Ajuste De Moagem - R$ 46,99\n\nhttps://www.mercadolivre.com.br/moedor-de-cafe-graos-manual-compacto-em-inox-ajuste-de-moagem-inox-facil-limpeza-encaixe-marca-logda/p/MLB79139403?matt_tool=62475151&matt_word=alvesjailson56"),
    ("mala-bordo-sweet-studio-bege", "🔥 Mala de Bordo Rígida Sweet Studio Bege para Viagem 55 cm com Rodas Duplas e Cadeado - R$ 176,70\n\nhttps://www.mercadolivre.com.br/mala-de-bordo-rigida-sweet-studio-bege-para-viagem-55-cm-com-rodas-duplas-e-cadeado-bege-2080/p/MLB50127419?matt_tool=62475151&matt_word=alvesjailson56"),
    ("mochila-jiesipote-expansivel", "🔥 Mochila Jiesipote À Prova D'água Reforçada Expansível Preta - R$ 84,59\n\nhttps://www.mercadolivre.com.br/mochila-jiesipote-9242-prova-dagua-reforcada-expansivel-cor-preto/p/MLB74678961?matt_tool=62475151&matt_word=alvesjailson56"),
    ("relogio-casio-aq230a", "🔥 Relógio Casio Unissex Vintage Prata AQ-230A - R$ 97,81\n\nhttps://www.mercadolivre.com.br/relogio-casio-unissex-vintage-prata-aq-230a-1dmq/p/MLB19721946?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 16:41) — verificados AO VIVO no navegador às 16:35–16:41
    ("robo-aspirador-kabum-k800", "🔥 Robô Aspirador e Passa Pano KABUM! smart K800, Mapeia a Laser, 5 Modos de Limpeza, 5000Pa, APP, Recarga Automática, Preto KSAR800PT - R$ 599,99\n-Cupom: `LASTCHANCE` (20% OFF)\n\nhttps://www.kabum.com.br/produto/1007404/robo-aspirador-e-passa-pano-kabum-smart-k800-mapeia-a-laser-5-modos-de-limpeza-5000pa-app-recarga-automatica-preto-ksar800pt", "https://images.kabum.com.br/produtos/fotos/1007404/robo-aspirador-e-passa-pano-kabum-smart-k800-mapeia-a-laser-5-modos-de-limpeza-5000pa-app-recarga-automatica-preto-ksar800pt_1786988556_m.jpg"),
    ("kit-ventoinhas-acegeek-rw12", "🔥 Kit Ventoinhas Acegeek RW12 5x1, Rainbow, 5x120mm, Preto, AG-RW12-5X1-BK - R$ 62,90\n\nhttps://shopee.com.br/product/627750190/22299280606", "https://down-br.img.susercontent.com/file/br-11134207-820lv-mqeqor4n4mww65"),
    ("carregador-bateria-woosh", "🔥 Carregador Inteligente Bateria Automotiva 12v 6a Bivolt Recupera Baterias 4ah A 100ah Todos Veículos Moto Carro Caminhão Barco Woosh - R$ 36,53\n\nhttps://www.mercadolivre.com.br/carregador-inteligente-bateria-automotiva-12v-6a-bivolt-recupera-baterias-4ah-a-100ah-todos-veiculos-moto-carro-caminhao-barco-woosh/p/MLB65770538?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novo 08/12/2026 (busca rápida 16:58) — 41% OFF, preço conferido hoje pelo Tekimobile às 16:52 (R$ 949,05 à vista no Pix / R$ 999 no cartão, vendido pela Amazon, em estoque; loja oficial Samsung R$ 1.599)
    ("galaxy-buds-4", "🔥 Samsung Galaxy Buds 4 com ANC - R$ 949,05\n-à vista no Pix\n\nhttps://www.amazon.com.br/dp/B0GMKWQPH1", "https://m.media-amazon.com/images/I/41I4GNlRt1L._AC_SL400_.jpg"),
    # Novo 08/12/2026 (busca rápida 17:07) — BUG DE PREÇO verificado AO VIVO no navegador às 17:09 (R$ 32,99, de R$ 169, -80%, botão Comprar + entrega digital); cupom NUUGOTY NÃO existe no site (busca retornou "Sem resultados") — produto adicionado sem cupom
    ("resident-evil-4-remake-pc", "🚨 BUG DE PREÇO 🔥 Resident Evil 4 Remake (PC, Steam) - R$ 32,99\n\nhttps://www.nuuvem.com/br-pt/item/resident-evil-4-remake", "https://assets.nuuvem.com/image/upload/v1/products/635951f2bdc65c2b68ecb095/sharing_images/pfkn6qcrmcyhlzoxoqfv.jpg"),
    # Novo 08/12/2026 (busca rápida 17:19) — 44% OFF, preço conferido hoje pelo Tecnoblog (artigo 12:33, cartão da oferta R$ 1.287,08, de R$ 2.299, 44% OFF, lido no navegador às 17:15–17:19); link direto ML p/MLB77744875 obtido ao vivo seguindo o link do artigo; a página do ML exige login p/ ver o preço, então o valor é o do cartão do Tecnoblog
    ("huawei-watch-gt-7-41mm", "🔥 Huawei Watch GT 7 41mm Smartwatch - R$ 1.287,08\n-Cupom: `OFERTAS`\n\nhttps://www.mercadolivre.com.br/huawei-watch-gt-7-41mm-smartwatch-com-modos-de-esqui-e-ciclismo-smartwatch-com-pulseira-easycross-ate-14-dias-de-bateria-indice-de-prontidao-fisica-monitoramento-de-frequencia-cardiaca-branco/p/MLB77744875?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novo 08/12/2026 (busca rápida 17:33) — BUG DE PREÇO verificado AO VIVO no navegador às 17:35 (R$ 92,91 no Pix, de R$ 399,00, 77% OFF, vendido por Negociun Oficial, entregue por Magalu); post novo do Nerd Ofertas às 17:22 (20:22 UTC), link ofertou.ai resolvido p/ página direta Magalu
    ("fechadura-digital-positivo", "🚨 BUG DE PREÇO 🔥 Fechadura Digital de Sobrepor Positivo Casa Inteligente Preto - R$ 92,91\n-à vista no Pix\n\nhttps://www.magazineluiza.com.br/fechadura-digital-de-sobrepor-positivo-casa-inteligente-preto/p/dg19k9f6hg/ci/fdrd/"),
    # Novos 08/12/2026 (busca rápida 17:47) — Amazon bloqueou a verificação ao vivo (bot wall, erro "Desculpe! Algo deu errado" em todas as páginas, 17:39–17:46); preços conferidos em fontes públicas de hoje: Mousse R$ 25 no Nerd Ofertas (19:38 UTC), ref. ~R$ 70 (modices) = ~64% OFF; Melitta R$ 9 no Nerd Ofertas (20:03 UTC) + promosnafaixa 07/12, ref. R$ 14,99 Amazon / R$ 22,90 oficial Melitta = 40–61% OFF, com cupom do anúncio. Links dp/ resolvidos e conferidos no navegador (sem tag de afiliado do Nerd)
    ("mousse-john-frieda-dream-curls", "🔥 Mousse John Frieda Frizz Ease Dream Curls 204g - R$ 25,00\n\nhttps://www.amazon.com.br/dp/B008L2PCJI", "https://m.media-amazon.com/images/I/41UljKogUxL._AC_SL400_.jpg"),
    ("capsula-melitta-ristretto", "🔥 Capsula Melitta Ristretto Intensidade 11 Compativel Nespresso - R$ 9,00\n-Resgate o cupom do anúncio\n\nhttps://www.amazon.com.br/dp/B0C9JV3CY6", "https://m.media-amazon.com/images/I/618-O5O+x+L._AC_SL400_.jpg"),
    # Novos 08/12/2026 (busca rápida 17:56) — 40%+ OFF, preços conferidos AO VIVO nas páginas Shopee às 17:57–18:01 (em estoque; "De:" exibido na página)
    ("mini-ar-condicionado-usb", "🔥 Mini Ar Condicionado Umidificador Ventilador Portátil USB Led - R$ 38,99\n\nhttps://s.shopee.com.br/9zzvdMRa0S"),
    ("kit-meias-soquete", "🚨 BUG DE PREÇO 🔥 Kit 3/6/12/18 Pares de Meias Soquete Cano Curto Masculina Feminina Unissex - R$ 11,99\n\nhttps://s.shopee.com.br/gSGS2rLiP"),
    ("robo-varredora-3em1", "🔥 Robô Varredora/Aspirador De Pó Automática 3 Em 1 Limpeza Doméstica - R$ 49,98\n\nhttps://s.shopee.com.br/1CZit6U9x"),
    # Novos 08/12/2026 (busca rápida 18:13) — 40%+ OFF, preços conferidos hoje no Honest Price (18:09); links específicos resolvidos a partir da página (meli.la do produto; dp/ limpo, sem tag de afiliado de terceiros)
    ("fone-tws-gancho-esportivo", "🔥 Fone de Ouvido Bluetooth TWS Gancho Esportivo Academia - R$ 38,00\n\nhttps://www.mercadolivre.com.br/fone-de-ouvido-bluetooth-sem-fio-wireless-tws-antirruido-tipo-gancho-esportivo-academia-bike-ciclismo-corrida-compativel-ios-iphone-android-samsumg-xiaomi-motorola-preto-hardline/p/MLB83379427?matt_tool=62475151&matt_word=alvesjailson56"),
    ("smart-tv-lg-ua75-55", "🔥 Smart TV LG UHD AI UA75 55 polegadas HDR10 Pro webOS 25 - R$ 2.231,00\n-à vista no Pix\n\nhttps://www.amazon.com.br/dp/B0F8KQ2QXV", "https://m.media-amazon.com/images/I/51VHb3hbt0L._AC_SL400_.jpg"),
    # Novos 08/12/2026 (busca rápida 18:13) — 40%+ OFF, preços conferidos hoje no Honest Price (18:09); links meli.la específicos resolvidos no navegador às 21:15–21:17 UTC; combo Magalu verificado AO VIVO na página (R$ 3.309,87 no Pix, De R$ 8.798; R$ 3.009 = 3.309,87 − 300 do cupom 300PAYDAY, já no bot)
    ("areia-kadi-gatos-4kg", "🔥 Areia Higiênica Fina Biodegradável Para Gatos Kadi 4kg - R$ 34,00\n\nhttps://www.mercadolivre.com.br/areia-higienica-fina-biodegradavel-para-gatos-kadi-4kg/p/MLB51858893?matt_tool=62475151&matt_word=alvesjailson56"),
    ("versace-crystal-noir-50ml", "🔥 Versace Crystal Noir Parfum - Perfume Feminino 50ml - R$ 370,00\n-Cupom: `PELEILUMINADA`\n\nhttps://www.mercadolivre.com.br/versace-crystal-noir-parfum-perfume-feminino-50ml/p/MLB66694850?matt_tool=62475151&matt_word=alvesjailson56"),
    ("escrivaninha-maxi-home-office", "🔥 Escrivaninha Maxi Para Computador/notebook Home Office - R$ 184,00\n\nhttps://www.mercadolivre.com.br/escrivaninha-maxi-para-computadornotebook-home-office-com-porta-e-nicho-mesa-de-escritorio-compacta-para-estudo-cor-preto-canela/p/MLB65007277?matt_tool=62475151&matt_word=alvesjailson56"),
    ("kit-toalhas-banho-gigante", "🔥 Kit C/ 4 Toalha De Banho Gigante 80 X 150 Cm - R$ 73,00\n\nhttps://www.mercadolivre.com.br/kit-c-4-toalha-de-banho-gigante-80-x-150-cm-atacado-softmax/p/MLB29561684?matt_tool=62475151&matt_word=alvesjailson56"),
    ("racao-formula-natural-life-25kg", "🔥 Ração Fórmula Natural Life Super Premium para Cães Filhotes Minis e Pequenos 2,5 kg - R$ 69,00\n\nhttps://www.mercadolivre.com.br/racao-formula-natural-life-super-premium-para-caes-filhotes-minis-e-pequenos-25-kg/p/MLB19465044?matt_tool=62475151&matt_word=alvesjailson56"),
    ("whey-growth-100-900g", "🔥 Whey Protein Growth Supplements 100% Concentrado 900g Chocolate - R$ 156,65\n\nhttps://www.mercadolivre.com.br/whey-protein-growth-supplements-100-concentrado-900g-em-po-sabor-chocolate-x-900g/p/MLB70371193?matt_tool=62475151&matt_word=alvesjailson56"),
    ("shaker-academia-600ml", "🔥 Coqueteleira / Shaker Academia BPA Free - 600ml - R$ 19,00\n\nhttps://www.mercadolivre.com.br/coqueteleira-shaker-academia-bpa-free-600ml/p/MLB37809946?matt_tool=62475151&matt_word=alvesjailson56"),
    ("combo-a57-watch-ultra2", "🔥 A57 5G (128GB) Cinza + Watch Ultra2 47mm LTE Titânio Preto Samsung - R$ 3.009,00\n-Cupom: `300PAYDAY`\n\nhttps://www.magazineluiza.com.br/a57-5g-128gb-cinza-watch-ultra2-47mm-lte-titanio-preto-samsung/p/kae21754gj/te/ga57/"),
    # Novos 08/12/2026 (busca rápida 18:20) — 40%+ OFF, preços conferidos hoje em fontes públicas: Echo Dot R$ 389, de R$ 649 (Tekimobile 18:12, JornalBits 16:51, AdoroCinema 16:30); power bank i2go R$ 89,91 no Pix, de R$ 199,90, -55% (Aplicativos Android, conferido 18:17); links dp/ limpos, sem tag de afiliado
    ("echo-dot-5-azul-radar", "🔥 Echo Dot 5ª geração com Alexa Azul Radar - R$ 389,00\n\nhttps://www.amazon.com.br/dp/B09B8QFYZ2", "https://m.media-amazon.com/images/I/61uUYOB2lvL._AC_SL400_.jpg"),
    ("powerbank-i2go-pro-10000", "🔥 Power Bank i2GO Pro 10000mAh 20W USB-C - R$ 89,91\n-à vista no Pix\n\nhttps://www.amazon.com.br/dp/B094YV31R9", "https://m.media-amazon.com/images/I/51x6d0ZwylS._AC_SL400_.jpg"),
    # Novos 08/12/2026 (busca rápida 18:25) — CORREÇÃO: Notebook ASUS Vivobook 15, Smart TV Philips 65" e Smart TV TCL 65" foram REMOVIDOS às 18:32 — o "De" da Magalu (R$ 7.699 / R$ 4.999 / R$ 5.899) está inflado; o desconto real vs. preços de mercado é ~27% / ~23% / ~27%, abaixo dos 40% exigidos, como já avaliado nas rodadas 18:06/18:11/18:13/18:20. Monitor TCL 25G64 e RAM Silicon Power 32GB descartados (Amazon bloqueou a verificação ao vivo)
    # Novo 08/12/2026 (busca rápida 18:25) — 50% OFF; preço conferido hoje no Honest Price (R$ 65,00 às 18:19) e na vitrine do ML ao vivo às 18:29 (R$ 65,76, de R$ 133, frete grátis, ativo); página do anúncio exige login p/ confirmar estoque — padrão aceito nas rodadas anteriores. Link com os parâmetros de afiliado do Jailson (matt_tool/matt_word), NÃO o meli.la do Honest Price
    ("nex-gard-spectra-36-75kg", "🔥 Nex Gard Spectra Cães 3,6-7,5kg Antipulgas e Carrapatos 1 Tablete Mastigável - R$ 65,76\n\nhttps://www.mercadolivre.com.br/nex-gard-spectra-caes-36-75kg-antipulgas-e-carrapatos-1-tablete-mastigavel/p/MLB27839020?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 18:33) — 40%+ OFF, preços conferidos hoje em fontes públicas: Liquidificador R$ 80,59 −49% (POD, verificado 17:11, menor preço dos últimos 30 dias; Amazon bloqueou a verificação ao vivo — bot wall); Teclado Fire Phoenix R$ 252,99, de R$ 505,98, −50% (Pingtech, conferido ao vivo 18:35)
    ("liquidificador-multi-turbo-lq1211", "🔥 Liquidificador Multi Turbo 2,6L 1200W 8 Velocidades - LQ1211 - R$ 80,59\n\nhttps://www.amazon.com.br/dp/B0CHSGSJ2C", "https://m.media-amazon.com/images/I/51TtVqimXKL._AC_SL400_.jpg"),
    ("teclado-fire-phoenix-rapid-trigger", "🔥 Teclado Sem Fio Magnético Rapid Trigger 0,01mm 8000Hz RGB Fire Phoenix - R$ 252,99\n-Cupom: `M512`\n\nhttps://s.shopee.com.br/2BH2z0BC1U"),
    # Novos 08/12/2026 (busca rápida 18:33) — Pingtech, conferidos hoje: JOOAN R$ 113,40 no Pix (de R$ 229, −50%; Pingtech anunciava R$ 106,19, mas o preço visto ao vivo no ML foi R$ 113,40 no Pix / R$ 126 — usado o valor verificado); eufy C20 R$ 2.854 (de R$ 5.999, −52%; R$ 2.754 no Pix). Links diretos ML resolvidos dos meli.la + parâmetros de afiliado do Jailson; página do produto exigiu login p/ confirmar estoque (padrão aceito nas rodadas anteriores)
    ("camera-jooan-12mp-dupla-lente", "🔥 Câmera de Segurança JOOAN 12MP Dupla Lente Wi-Fi Visão Noturna - R$ 113,40\n-à vista no Pix\n-Cupom: `M515`\n\nhttps://www.mercadolivre.com.br/camera-de-seguranca-jooan-w3u-12mp-com-dupla-lente-wi-fi-245-ghz-cabo-rj45-rotacao-355-visao-noturna-audio-bidirecional-ip66-onvif-e-alexa/p/MLB47349266?matt_tool=62475151&matt_word=alvesjailson56"),
    ("robo-aspirador-anker-eufy-c20", "🔥 Robô Aspirador e Passa Pano Anker eufy C20 Autolimpante Base 3 em 1 - R$ 2.854,00\n-Cupom: `M524`\n\nhttps://www.mercadolivre.com.br/robo-aspirador-e-passa-pano-anker-eufy-c20-autolimpante-base-3-em-1-lava-e-seca-o-mop-mop-giratorio-mapeamento-laser-multinivel-succao-7000pa-antiembaraco-ideal-pets-silencioso-app-alexa-220v/p/MLB45873105?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 18:45) — 40%+ OFF, preços conferidos hoje no Honest Price: Cafeteira R$ 80 no Pix, de R$ 199, −60% (18:31); Monitor TCL R$ 854 no Pix, de R$ 1.599, −47% (18:28), mesmo preço confirmado pelo Nerd Ofertas às 18:16; links dp/ limpos, sem tag de afiliado
    ("cafeteira-mondial-smart-coffee", "🔥 Cafeteira Elétrica Smart Coffee Mondial C-42-2X-RI Vermelho/Inox 500W 220V - R$ 80,00\n-à vista no Pix\n\nhttps://www.amazon.com.br/dp/B08HZHH47D", "https://m.media-amazon.com/images/I/71hJtcy2-DL._AC_SL400_.jpg"),
    ("monitor-tcl-25g64-qd-mini-led", "🔥 Monitor Gamer TCL 25 Polegadas QD-Mini LED Full HD G64 300Hz 1ms Freesync HDR 600 nits 25G64 - R$ 854,00\n-à vista no Pix\n\nhttps://www.amazon.com.br/dp/B0FPDW9PLB", "https://m.media-amazon.com/images/I/91P194qjQmL._AC_SL400_.jpg"),
    # Novos 08/12/2026 (busca rápida 18:45) — Nerd Ofertas hoje: Kit Natura Faces R$ 10,00 (11:08) confirmado por 2ª fonte pública hoje (promosdopolvo, link.amazon/B0diwr3xa) — kit de 3 itens por R$ 10, preço muito abaixo do normal; Espremedor Cuisinart R$ 116,00 (16:00), 55% OFF no Esquenta (tudogostoso) e R$ 111,13 no Pechinchou
    ("kit-natura-faces-hidratante-mascara", "🚨 BUG DE PREÇO 🔥 Kit Natura Faces Hidratante Facial Intensivo 50ml + Máscara Facial Pré Make Hidratante 20ml + Bolsa Transparente - R$ 10,00\n\nhttps://link.amazon/B0diwr3xa"),
    ("espremedor-cuisinart-ccj500", "🔥 Espremedor de Cítricos em Aço Escovado com Controle de Polpa Cuisinart Inox 220V - R$ 116,00\n\nhttps://www.amazon.com.br/dp/B076PPVB8K", "https://m.media-amazon.com/images/I/41VFwAgv-1L._AC_SL400_.jpg"),
    # Novo 08/12/2026 — Wolf Ofertas, enviado pelo dono: SSD Silicon Power UD90 500GB R$ 285. Link curto link.amazon resolvido para o ASIN B0B218CQVD; página da Amazon bloqueou a conferência ao vivo, preço é o do post. Link dp/ limpo, sem tag de afiliado (Jailson ainda não tem etiqueta Amazon).
    ("ssd-silicon-power-ud90-500gb", "🔥 Silicon Power 500 Gb Ud90 Nvme 4.0 Gen4 Pcie M.2 Ssd R/W Até 5.000/2.700 Mb/S - R$ 285,00\n\nhttps://www.amazon.com.br/dp/B0B218CQVD"),
    # Novos 08/12/2026 (busca rápida 19:11) — preços conferidos AO VIVO nas páginas ML às 19:10 (cartão antes do login; Honest Price hoje): Headset Olafvi R$ 308,26 (de R$ 1.312, −76%, BUG; Honest Price R$ 268,26 c/ MELIUM); Bicicleta PANTHER-X R$ 480 (de R$ 1.500, −68%); Cuba Pia R$ 113,41 no Pix (de R$ 218,44, −48%); Whey 750g R$ 152 c/ VIDASAUDAVEL (de R$ 279,90, −46%); Vulcan Feu R$ 283,82 no Pix (de R$ 599,80, −53%, anúncio Lipx MLB80630141); Mochila Tática R$ 89,20 no Pix (de R$ 179,99, −50%); NB 520v9 R$ 281,81 (de R$ 666,66, −58%); Natura Una R$ 160 c/ MELIUM (de R$ 329, −51%); Biona Donna R$ 182,04 no Pix (de R$ 312,41, −42%). Links diretos ML + etiqueta do Jailson. Descartados: Máscara Elizavecca (de real R$ 109,90, só −32%), ARMAF Club De Nuit (de real R$ 345,90, só −25%), Eudora Club 6 (de real R$ 109,99, só −14%), Copos Canelados (de real R$ 49,99, só −26%), Cooktop Elgin (Amazon bloqueou), TVs TCL/Philips 65" e Vivobook (de Magalu inflado, já removidos antes), Harman Kardon (esgotado), SSDs Silicon Power (Amazon bloqueou). PROMOSCERTAS25 NÃO confirmado (meli.la/18c6bJP cai em perfil social, sem menção ao cupom) — NÃO adicionado.
    ("headset-olafvi-captain-780", "🚨 BUG DE PREÇO 🔥 Headset Gamer Olafvi Captain 780 2.4GHz 5.3GHz Bluetooth PS5 PC Xbox 7.1 LED RGB - R$ 308,26\n-Cupom: `MELIUM`\n\nhttps://www.mercadolivre.com.br/headset-gamer-24ghz-53ghz-com-microfone-fone-de-ouvido-bluetooth-sem-fio-ps5-pc-xbox-adaptador-receptor-71-led-rgb-olafvi-captain-780/p/MLB62802757?matt_tool=62475151&matt_word=alvesjailson56"),
    ("bicicleta-ergometrica-panther-x", "🔥 Bicicleta Ergométrica Bike Spinning 6kg de Inércia Fitness Preto LTX Fit Para Cardio e Musculação PANTHER-X - R$ 480,00\n\nhttps://www.mercadolivre.com.br/bicicleta-ergometrica-bike-spinning-6kg-de-inercia-fitness-preto-ltx-fit-para-cardio-e-musculacao-panther-x/p/MLB78083127?matt_tool=62475151&matt_word=alvesjailson56"),
    ("cuba-pia-apoio-sobrepor", "🔥 Cuba Pia De Apoio Sobrepor 37x27cm Branca Para Banheiro Lavabo Armário Gabinete Suspenso Luce - R$ 113,41\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/cuba-pia-de-apoio-sobrepor-37x27cm-branca-para-banheiro-lavabo-armario-gabinete-suspenso-luce/p/MLB51901843?matt_tool=62475151&matt_word=alvesjailson56"),
    ("whey-concentrado-750g-growth", "🔥 Whey Concentrado 750g Growth Supplements Variados Sabores Baunilha - R$ 152,00\n-Cupom: `VIDASAUDAVEL`\n\nhttps://www.mercadolivre.com.br/whey-concentrado-750g-growth-supplements-variados-sabores-baunilha/p/MLB78932687?matt_tool=62475151&matt_word=alvesjailson56"),
    ("perfume-french-avenue-vulcan-feu", "🔥 Perfume Árabe Vulcan Feu French Avenue EDP 100ml Masculino Feminino - R$ 283,82\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/perfume-arabe-vulcan-feu-french-avenue-edp-100ml-masculino-feminino-com-nf/p/MLB80630141?matt_tool=62475151&matt_word=alvesjailson56"),
    ("mochila-tatica-militar-50l", "🔥 Mochila Tática Impermeável Militar Reforçada Grande 50 Litros - R$ 89,20\n-à vista no Pix\n-Cupom: `LOOKDODIA`\n\nhttps://produto.mercadolivre.com.br/MLB-5004194280-mochila-tatica-impermeavel-militar-reforcada-grande-50litros-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("tenis-new-balance-520v9", "🔥 Tênis Masculino New Balance 520v9 Esportivo Fresh Foam Run - R$ 281,81\n-Cupom: `LOOKDODIA`\n\nhttps://produto.mercadolivre.com.br/MLB-5324186464-tnis-masculino-new-balance-520v9-esportivo-fresh-foam-run-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("natura-una-artisan-75ml", "🔥 Natura Una Artisan 75ml Feminino Eau de Parfum Spray - R$ 160,00\n-Cupom: `MELIUM`\n\nhttps://www.mercadolivre.com.br/natura-una-artisan-75ml-feminino-eau-de-parfum-spray/p/MLB22336804?matt_tool=62475151&matt_word=alvesjailson56"),
    ("jogo-jantar-cha-biona-donna", "🔥 Jogo de Jantar e Chá 20 Peças Biona Donna Cerâmica Amarelo Florido - R$ 182,04\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/jogo-de-jantar-e-cha-20-pecas-biona-donna-ceramica-amarelo-florido/p/MLB32445795?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 19:15) — Caminhão R$ 74,99, de R$ 309, −76% BUG, confirmado hoje por 3 fontes públicas (Achadinhos monitorado 18:39 InStock, Pechinchou R$ 74,99, Promora Bluesky 17:04); link direto ML resolvido no navegador (MLB51908441). iPhone Air 1TB R$ 6.839,10 no Pix, Antes R$ 13.499, 49% OFF, conferido AO VIVO nos cards do ML (loja oficial Apple, +100 vendidos, frete grátis); artigo Descoveron dizia 55% sobre R$ 15.499 (preço Apple), mas o "Antes" real do ML é R$ 13.499 — usado o valor verificado. Links ML + etiqueta do Jailson. Descartados: Club 6 Voyage (Antes real R$ 109,90, só ~5% — o "de R$ 199" do Honest Price não confere), SSD Patriot Burst Elite R$ 368 (sem "De" e Amazon bloqueou a verificação), DualSense (cupom sem código), Realme Note 80s (sem "De"), Motorola Edge 60 Fusion (sem link direto).
    ("caminhao-dinossauro-pista-carrinhos", "🚨 BUG DE PREÇO 🔥 Caminhão Dinossauro Pista com Carrinhos Maleta Transporte Azul - R$ 74,99\n\nhttps://www.mercadolivre.com.br/caminhao-dinossauro-pista-com-carrinhos-maleta-transporte-cor-azul/p/MLB51908441?matt_tool=62475151&matt_word=alvesjailson56"),
    ("iphone-air-1tb-azul-ceu", "🔥 iPhone Air 1TB Azul-céu (somente eSIM) - R$ 6.839,10\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/iphone-air-1tb-azul-ceu-somente-esim-distribuidor-autorizado/p/MLB1054107089?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novo 08/12/2026 (busca rápida 19:23) — 60% OFF, menor preço histórico; de R$ 249,50 por R$ 99,80, confirmado hoje pelo Adrenaline (artigo 07:47) e gameplayscassi; válido até 17/12. Link direto Steam.
    ("red-dead-redemption-steam", "🔥 Red Dead Redemption (PC, Steam) - R$ 99,80\n\nhttps://store.steampowered.com/app/2668510/Red_Dead_Redemption/", "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/2668510/header_brazilian.jpg?t=1781132266"),
    # Novo 08/12/2026 (busca rápida 19:29) — 54% OFF; preço R$ 110,00 confirmado AO VIVO no cartão do ML às 19:31 (Antes R$ 239,90, frete grátis, +500 vendidos); Honest Price dizia de R$ 182, mas o "Antes" ao vivo é R$ 239,90 — desconto real maior. Link direto ML + etiqueta do Jailson
    ("zoetis-apoquel-36mg-20cp", "🔥 Zoetis Apoquel Anti Coceira Dermatológico Cachorro 20 Comprimidos 3,6mg - R$ 110,00\n\nhttps://www.mercadolivre.com.br/zoetis-apoquel-anti-coceira-dermatologico-cachorro-20-comprimidos-36mg/p/MLB37253548?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 19:39) — verificados AO VIVO no navegador: Teclado+Mouse Shopee R$ 41,99 (de R$ 79, −47%, Bluesky ofertasemtemporeal 18:50, link direto product/1393395741/58266634550); Enfeite Sereia R$ 28,90 (de R$ 99,99, −71% BUG, 11 em estoque); Kit MBX R$ 31,66 (faixa R$ 29,99–31,66, de R$ 69–79, −57% exibido); Tênis Masculino R$ 49,90 (faixa R$ 49,90–69,90, de R$ 139,90, −64%); Ventilador Teto R$ 43,95 no Pix (de R$ 99, −55%, cartão do perfil ML, página exige login — padrão aceito); Cordão Pisca-Pisca R$ 299,99 (de R$ 599,90, −49% — Speed anunciava R$ 199,90, preço ao vivo é R$ 299,99); Banheira Burigotto Kit Banho Branco R$ 239,00 (de R$ 510, −53%, +10 mil vendidos, 4.9). Links ML diretos + etiqueta do Jailson
    ("teclado-mouse-bluetooth-recarregavel", "🔥 Teclado e Mouse Bluetooth Recarregável, Compatível com Smartphone, Notebook e Tablet, Sem Fio e Prático - R$ 41,99\n\nhttps://shopee.com.br/product/1393395741/58266634550", "https://down-br.img.susercontent.com/file/sg-11134201-825b5-ms58zs8dh6h2e5"),
    ("enfeite-sereia-concha-3d", "🚨 BUG DE PREÇO 🔥 Enfeite Decorativo Sereia Com Concha 3D Porta-Anéis e Objetos Branco Pérola - R$ 28,90\n\nhttps://shopee.com.br/product/1097181035/58216913593", "https://down-br.img.susercontent.com/file/br-11134207-820lb-msbkxanmn9xi23"),
    ("kit-garrafas-mbx-3pecas", "🔥 Kit 3 Peças MBX Garrafa de Água Squeeze Academia 800ml 300ml e Copo 1,2L com Canudo e Alça + Adesivos - R$ 31,66\n\nhttps://shopee.com.br/product/1079030158/58219606975", "https://down-br.img.susercontent.com/file/br-11134207-820l4-mtttc3aphu6924"),
    ("tenis-masculino-esportivo-leve", "🔥 Tênis Masculino Esportivo Leve para Academia e Treino 34 ao 43 - R$ 49,90\n\nhttps://shopee.com.br/product/1923547868/58222326167", "https://down-br.img.susercontent.com/file/br-11134207-820ls-mv3qkztm8zk203"),
    ("ventilador-teto-60w-commlite", "🔥 Ventilador de Teto 60W Silencioso com LED, Controle e 6 Pás Soquete E27 Commlite - R$ 43,95\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/ventilador-de-teto-60w-silencioso-lampada-forte-com-led-controle-e-6-pas-soquete-e27-para-residencial-comercial-interno-externo-quarto-sala-cozinha-escritorio-gourmet-apartamento-casa-commlite/p/MLB66128181?matt_tool=62475151&matt_word=alvesjailson56"),
    ("cordao-pisca-pisca-natal-50m", "🔥 Cordão Pisca-Pisca de Natal 50m com 1600 LEDs Strobo Branco Frio Bivolt - R$ 299,99\n\nhttps://www.mercadolivre.com.br/cordao-pisca-pisca-de-natal-50m-com-1600-leds-strobo-branco-frio-bivolt/p/MLB79208332?matt_tool=62475151&matt_word=alvesjailson56"),
    ("burigotto-kit-banho-branco", "🔥 Burigotto Kit Banho Branco - R$ 239,00\n\nhttps://www.mercadolivre.com.br/burigotto-kit-banho-branco/p/MLB26851070?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 19:55) — verificados AO VIVO no navegador (vitrine ML, 19:47–19:54; página do produto exigiu login — padrão aceito): NOVANTE R$ 119,99 (de R$ 299, −59%, Oferta Relâmpago até 09/12 02h59, cupom M545 Pingtech); Honeywhale M2 Pro R$ 1.799 no Pix (de R$ 3.998, −55% — Pingtech anunciava R$ 1.655, preço ao vivo é R$ 1.799); Walkie Talkie R$ 101,45 no Pix (de R$ 186,90, −45%); JBL Partybox 120 R$ 1.646 no Pix (de R$ 2.999, −45% — Pingtech anunciava R$ 1.682); Galaxy Watch8 R$ 1.072 no Pix (de R$ 2.707, −60%); Microfone Duplo UHF R$ 119,70 (de R$ 250, −52%); Galaxy A57 256GB R$ 2.499 no Pix (de R$ 4.299, −42% — Pingtech anunciava R$ 2.416); Mochila adidas R$ 116,00 c/ LOOKDODIA (vitrine R$ 128,99, −35% sem cupom; 128,99 − 10% = R$ 116,09 confere; Oferta Relâmpago até 09/12 02h59). Links diretos ML + etiqueta do Jailson. Vonder R$ 47,44 e vonixx REVOX R$ 17,16: Amazon bloqueou a verificação ao vivo (bot wall); preços do Nerd Ofertas hoje (19:23/19:24) + posts de 07/12 com o mesmo cupom APROVEITA50 nos mesmos produtos (Vonder R$ 51,05, REVOX R$ 17,16); ASINs resolvidos dos links curtos. Descartados: Logitech M170 R$ 44 (só 1 fonte, link fora do ar, ASIN não resolvido, Amazon bloqueada); SSD Patriot R$ 368 (sem "De" e Amazon bloqueada); WD-40 Specialist, Lixadeira Menegotti, RAM Silicon Power 32GB (sem "De"); Lenovo Ideapad (desconto < 40%).
    ("relogio-smartwatch-novante", "🔥 Relógio Inteligente Smartwatch Alexa Chamadas NOVANTE Masculino - R$ 119,99\n-Cupom: `M545`\n\nhttps://www.mercadolivre.com.br/relogio-inteligente-smartwatch-alexa-chamadas-novante-masculino-feminino-esportivo-ip68-bluetooth-notificacoes-instantaneas-tela-hd-183-300mah-10dias-monitor-cardiaco-spo2-sono-ecg-pagamento-offline/p/MLB64244402?matt_tool=62475151&matt_word=alvesjailson56"),
    ("patinete-honeywhale-m2-pro", "🔥 Patinete Elétrico Honeywhale M2 Pro Adulto 500W Scooter Elétrica 32km/h 22km Autonomia com App Bluetooth - R$ 1.799,00\n\nhttps://www.mercadolivre.com.br/honeywhale-m2-pro-patinete-eletrico-adulto-500w-scooter-eletrica-velocidade-maxima-de-32-kmh-22-km-de-autonomia-honey-whale-com-app-bluetooth-36v-78ah/p/MLB50022319?matt_tool=62475151&matt_word=alvesjailson56"),
    ("kit-walkie-talkie-ht-uhf", "🔥 Kit 2 Rádios Comunicadores Walkie Talkie Profissional Eventos HT UHF com Fone e Microfone - R$ 101,45\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/kit-2-radios-comunicadores-walkie-talkie-profissional-eventos-ht-uhf-radinho-walk-talk-com-fone-microfone-e-acessorios-comunicacao-segura-longo-distancia-seguranca-garcom-portatil-antena-ptt-davely/p/MLB67737386?matt_tool=62475151&matt_word=alvesjailson56"),
    ("jbl-partybox-120", "🔥 Caixa de Som JBL Partybox 120 160W RMS Bluetooth - R$ 1.646,00\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/caixa-de-som-jbl-partybox-120-com-160w-rms-bluetooth/p/MLB37335243?matt_tool=62475151&matt_word=alvesjailson56"),
    ("galaxy-watch8-40mm", "🔥 Samsung Galaxy Watch8 Smartwatch 40mm BT Galaxy AI Grafite - R$ 1.072,00\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/samsung-galaxy-watch8-smartwatch-40mm-bt-galaxy-ai-grafite/p/MLB52053098?matt_tool=62475151&matt_word=alvesjailson56"),
    ("microfone-duplo-uhf-karaoke", "🔥 Microfone Sem Fio Duplo UHF Profissional Recarregável LED Karaokê Palestras Shows Igrejas - R$ 119,70\n\nhttps://www.mercadolivre.com.br/microfone-sem-fio-duplo-uhf-profissional-preto-recarregavel-led-karaoke-palestras-shows-igrejas-apresentacoes-techseller/p/MLB53871179?matt_tool=62475151&matt_word=alvesjailson56"),
    ("galaxy-a57-256gb-lilas", "🔥 Samsung Galaxy A57 256GB 8GB RAM Dual Sim Lilás - R$ 2.499,00\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/samsung-galaxy-a57-256-gb-e-8-ram-dual-sim-lilas/p/MLB69983495?matt_tool=62475151&matt_word=alvesjailson56"),
    ("mochila-linear-adidas", "🔥 Mochila Linear adidas - R$ 116,00\n-Cupom: `LOOKDODIA`\n\nhttps://www.mercadolivre.com.br/mochila-linear-adidas/p/MLB69344562?matt_tool=62475151&matt_word=alvesjailson56"),
    ("parafusadeira-vonder-36v", "🔥 Parafusadeira a Bateria Vonder 3,6V com Carregador Bivolt Jogo com 12 Peças - R$ 47,44\n-Resgate o cupom APROVEITA50 (50% OFF) — o valor de R$ 47,44 só aparece depois de resgatar o cupom\n\nhttps://www.amazon.com.br/dp/B0BGNMF1WW", "https://m.media-amazon.com/images/I/71ZQEMq8N7L._AC_SL400_.jpg"),
    ("vonixx-revox-500ml", "🔥 vonixx REVOX 500ML - R$ 17,16\n-Resgate o cupom APROVEITA50 (50% OFF) — o valor de R$ 17,16 só aparece depois de resgatar o cupom\n\nhttps://www.amazon.com.br/dp/B07Y5M2YXJ", "https://m.media-amazon.com/images/I/51vUKfQAMEL._AC_SL400_.jpg"),
    # Novos 08/12/2026 (busca rápida 20:16) — 40%+ OFF, preços conferidos AO VIVO na vitrine ML às 20:02–20:16 (página do produto exigiu login — padrão aceito; Honest Price hoje): Tapete R$ 44,69 (de R$ 78,90, −43%); Banderas R$ 187,00 (de R$ 358,85, −48%); Legging Koenig R$ 29,90 (de R$ 59,90, −50%); Malbec R$ 49,40 (de R$ 84,80, −42%); Quatree Cão Filhote R$ 156,96 no Pix (de R$ 314,46, −50%); Carregador 60W R$ 27,49 (de R$ 69,99, −61%); Mochila adidas R$ 138,50 c/ LOOKDODIA 10% sobre R$ 153,89 no Pix (de R$ 249,99, −45%); Oakley Halftrack R$ 189,95 (de R$ 379,90, −50%); Porta Temperos R$ 69,99 (de R$ 199,99, −65%); Gloss Lip Bunny R$ 22,99 (de R$ 99,99, −77% BUG — preço voltou a cair, produto removido antes por alta de preço); Panelas Vitrex R$ 248,31 no Pix (de R$ 699,00, −64% — idem). Links diretos ML + etiqueta do Jailson. Descartados: Lattafa Art Of Arabia (preço ao vivo R$ 259,90, sem "De" — HP R$ 197 não confere); Armaf Club de Nuit (ao vivo R$ 260,91 no Pix, de R$ 289,90, só ~10% — HP R$ 181 não confere); Quatree Gatos (ao vivo R$ 231,90, HP R$ 199,90 não confere); Philos Pura (ao vivo R$ 139,00, sem "De"); Harman Kardon Soundsticks 4 (ao vivo na KaBuM R$ 2.499,99 no Pix, sem "De" — o R$ 1.264 do Nerd não confere; ESQUENTA é só 5% OFF); Carrinho de Bebê Freso (Amazon bloqueou a verificação, ASIN B0H6N27L4V, sem preço verificado).
    ("tapete-higienico-cachorro-50un", "🔥 Tapete Higiênico para Cachorro 50 Unidades 60x55cm com Gel Absorvente - R$ 44,69\n\nhttps://www.mercadolivre.com.br/tapete-higienico-para-cachorro-50-unidades-60x55cm-com-gel-absorvente-fralda-manta-pet-cao-com-fitas-adesivas-anti-odor-atrativo-canino-borda-absorvente/p/MLB28131416?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796770412450-9y6t.webp"),
    ("perfume-banderas-the-icon-200ml", "🔥 Perfume Masculino Banderas The Icon Eau de Toilette 200ml - R$ 187,00\n\nhttps://www.mercadolivre.com.br/perfume-masculino-banderas-the-icon-eau-de-toilette-200-ml/p/MLB1024693613?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796770341227-tjkp.webp"),
    ("calca-legging-fitness-koenig", "🔥 Calça Legging Fitness Zero Transparência Cintura Alta Koenig - R$ 29,90\n\nhttps://produto.mercadolivre.com.br/MLB-4240314159-calca-legging-fitness-zero-transparncia-cintura-alta-koenig-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("malbec-kit-cuidados-2-itens", "🔥 Malbec Kit Cuidados 2 Itens - O Boticário - R$ 49,40\n\nhttps://www.mercadolivre.com.br/malbec-kit-cuidados-2-itens-o-boticario/p/MLB2125902645?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796770293652-y915.webp"),
    ("racao-quatree-cao-filhote-101kg", "🔥 Alimento Quatree Super Premium Supreme para Cão Filhote Raça Média e Grande 10,1kg - R$ 156,96\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/alimento-quatree-super-premium-supreme-para-cao-filhote-de-raca-media-e-grande-sabor-frango-e-batata-doce-em-saco-de-101kg/p/MLB38192450?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796769726738-vl6y.webp"),
    ("carregador-super-rapido-60w-samsung", "🔥 Carregador Super Rápido 60W Tipo-C para Samsung Galaxy S24 S23 S22 S21 S20 FE Ultra Motorola Xiaomi LG - R$ 27,49\n\nhttps://www.mercadolivre.com.br/carregador-super-rapido-60w-para-samsung-galaxy-s24-s23-s22-s21-s20-fe-ultra-motorola-m22-m31-m32-m62-m63-m64-g15-xiaomi-redmi-note-12-13-14-15-lg-super-fast-cabo-blindado-tipo-usb-c-fast-plug/p/MLB80706033?matt_tool=62475151&matt_word=alvesjailson56"),
    ("mochila-essentials-adidas", "🔥 Mochila Essentials Back To Campus Bars adidas - R$ 138,50\n-Cupom: `LOOKDODIA`\n\nhttps://www.mercadolivre.com.br/mochila-essentials-back-to-campus-bars-adidas/p/MLB62452148?matt_tool=62475151&matt_word=alvesjailson56"),
    ("tenis-oakley-halftrack", "🔥 Tênis Oakley Halftrack Masculino - R$ 189,95\n\nhttps://produto.mercadolivre.com.br/MLB-6891070828-tenis-oakley-halftrack-masculino-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("porta-temperos-4-prateleiras", "🔥 Porta Temperos Preto 4 Prateleiras Estante Organizadora para Cozinha - R$ 69,99\n\nhttps://www.mercadolivre.com.br/porta-temperos-preto-4-prateleiras-estante-organizadora-para-cozinha/p/MLB78938712?matt_tool=62475151&matt_word=alvesjailson56"),
    ("gloss-lip-bunny-triple-fran", "🚨 BUG DE PREÇO 🔥 Gloss Lip Bunny Triple Fran By Franciny - R$ 22,99\n\nhttps://www.mercadolivre.com.br/gloss-lip-bunny-triple-fran-by-franciny/p/MLB76415362?matt_tool=62475151&matt_word=alvesjailson56"),
    ("jogo-panelas-vitrex-ecoglid", "🔥 Jogo de Panelas Cerâmico Triplo Indução Vitrex Ecoglid 5 Peças Preto Granito - R$ 248,31\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/jogo-de-panelas-cermico-triplo-inducao-vitrex-ecoglid-5-pecas-cor-preto-granito/p/MLB66891534?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796762764032-yuig.webp"),
    # Novo 08/12/2026 (busca rápida 20:27) — 49% OFF (de R$ 399,90 na Leroy Merlin); preço R$ 203,66 confirmado hoje por 2 fontes públicas independentes (Nerd Ofertas post 159048 às 19:27 + Promobit Bluesky R$ 203,00). Amazon bloqueou a verificação ao vivo (bot wall, 20:24–20:27); sem foto capturada — sai com texto + prévia do link, conforme a regra.
    ("lixadeira-menegotti-mlp710", "🔥 Lixadeira de Parede Menegotti MLP710 LED 710W 220V - R$ 203,66\n-Resgate o cupom APROVEITA50 (50% OFF) — o valor de R$ 203,66 só aparece depois de resgatar o cupom\n\nhttps://www.amazon.com.br/dp/B08JC328C3", "https://m.media-amazon.com/images/I/51+PKLJpsVL._AC_SL400_.jpg"),
    # Novo 08/12/2026 (busca rápida 20:47) — 61% OFF (de R$ 249,00); preço R$ 96,00 no Pix confirmado hoje por 4 fontes públicas (Tom Niemand 18:50, promosdopolvo 18:13, Pelando, TudoCelular); cupom 15OFFELETRO 15% OFF exclusivo Prime, resgate na página do produto — valor só aparece depois de resgatar (regra do dono 20:30). Amazon bloqueou a verificação ao vivo (bot wall); ASIN B0BTYCRJSS resolvido do link curto; sem foto capturada — sai com texto + prévia do link.
    ("fone-soundcore-p20i-anker", "🔥 Fone de Ouvido Bluetooth soundcore P20i da Anker, 5.3 Sem Fio, 2 Mics IA, Graves Potentes, 30H - R$ 96,00\n-à vista no Pix\n-Resgate o cupom 15OFFELETRO (15% OFF, exclusivo Prime) — o valor de R$ 96,00 só aparece depois de resgatar o cupom na página do produto\n\nhttps://www.amazon.com.br/dp/B0BTYCRJSS", "https://m.media-amazon.com/images/I/51Ze-SzYKFL._AC_SL400_.jpg"),
    # Novos 08/12/2026 (busca rápida 20:49) — 40%+ OFF, preços conferidos AO VIVO na vitrine ML às 20:50–20:55 (página do produto exigiu login — padrão aceito; Honest Price hoje): Sodastream Gaia R$ 529,90 (de R$ 999, −47%); Fórmula Natural Pro 15kg R$ 182,00 (de R$ 350, −48%); Kit Cadiveu Quartzo Shine R$ 40,85 (de R$ 89,90, −54%). Fotos conferidas abrindo a imagem: Sodastream e Cadiveu certas; a foto do HP da Fórmula Natural era de outro produto (cômoda trocador) e NÃO foi gravada. Links diretos ML + etiqueta do Jailson. Descartados: Notebook Asus TUF F16 R$ 4.640 (só 9% OFF, De R$ 5.099); Cadeira Jadel (ao vivo R$ 229,90, −32%, HP R$ 89 não confere); Olympikus Voa 2 (ao vivo R$ 249,99 sem "De", HP R$ 168,43 não confere); Natura Hoje (anúncio pausado); Kit 3 Blusa Plus Size (De ao vivo R$ 71,98, só −22%); Khadlaj (ao vivo R$ 210 sem "De"); Bravecto (De ao vivo R$ 199,90, só −32%); Philips TAH2300 e UNO All Wild (Amazon bloqueou — bot wall, sem verificação).
    ("sodastream-gaia", "🔥 Sodastream Gaia Máquina+Gás Para Gaseificar Água Preto - R$ 529,90\n\nhttps://www.mercadolivre.com.br/sodastream-gaia-maquinagas-para-gaseificar-agua-preto/p/MLB25707533?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796772069904-rxa6.webp"),
    ("formula-natural-pro-cao-15kg", "🔥 Fórmula Natural Pro Cão Adulto Médio e Grande 15kg - R$ 182,00\n\nhttps://www.mercadolivre.com.br/formula-natural-pro-cao-adulto-medio-e-grande-15kg/p/MLB23806653?matt_tool=62475151&matt_word=alvesjailson56"),
    ("kit-cadiveu-quartzo-shine", "🔥 Kit Shampoo Condicionador Cadiveu Quartzo Shine 250ML - R$ 40,85\n\nhttps://www.mercadolivre.com.br/kit-shampoo-condicionador-cadiveu-quartzo-shine-250ml/p/MLB19796343?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796771745837-jvkq.webp"),
    # Novos 08/12/2026 (busca rápida 21:22) — 40%+ OFF, preços conferidos AO VIVO no navegador às 21:05–21:21 (vitrine ML e páginas Shopee; ML bloqueou no início com captcha wall, depois liberou): Travesseiros R$ 35,99 (de R$ 63,20, −43%); Potes 750ml R$ 31,98 (de R$ 55,90, −42%); Cascata Natal R$ 65,99 (de R$ 119,90, −45%, ÚLTIMA UNIDADE — preço ao vivo menor que o anunciado R$ 69,90); Móbile Centopeia R$ 29,00 (de R$ 49,00, −41%); Cozinha Infantil R$ 64,90 (de R$ 119,90, −46%); Bebê Reborn R$ 134,00 (de R$ 359,80, −63%); Mala Sweet Studio Preta R$ 170,63 no Pix (de R$ 395,08, −57%); Laptop Candide R$ 56,90 no Pix (de R$ 99,99, −43%); Potes 1L R$ 28,89 (de R$ 55,90, −48%); Utensílios Silicone Shopee R$ 34,98 (de R$ 69,00, −49%, oferta relâmpago); Garrafa Romantic Crown R$ 44,99 (de R$ 99,99, −55%); UNO All Wild R$ 15,39 (de R$ 31,00, −50%, promosnafaixa + Honest Price hoje; ASIN B09MSB4X2G). Links diretos ML + etiqueta do Jailson; Shopee com link direto product/. Sem fotos capturadas — saem com texto + prévia do link. Descartados: KIT 2 Pares Tênis R$ 48,99 (não achado ao vivo, menor preço R$ 64,90) e Armaf Milestone R$ 181 (não achado ao vivo; mais próximos R$ 193–199, de R$ 299).
    ("kit-2-travesseiros-70x50-oaktex", "🔥 Kit 2 Travesseiros 70x50 Antialérgico Lavável Fibra Siliconada Toque de Pluma de Ganso OAKTEX - R$ 35,99\n\nhttps://www.mercadolivre.com.br/kit-2-travesseiros-70x50-antialergico-lavavel-fibra-siliconada-toque-de-pluma-de-ganso-oaktex-cor-branco/p/MLB43954645?matt_tool=62475151&matt_word=alvesjailson56"),
    ("kit-10-potes-750ml-tampa-trava", "🔥 Kit 10 Potes 750ml com Tampa Trava Plástico Transparente para Mantimentos - R$ 31,98\n\nhttps://www.mercadolivre.com.br/kit-10-potes-750ml-com-tampa-trava-plastico-transparente-para-mantimentos-e-alimentos-marmita-organizador-de-cozinha-geladeira-e-freezer-jogo-de-potes-para-organizacao-ponte-lar-utilidades/p/MLB74912596?matt_tool=62475151&matt_word=alvesjailson56"),
    ("cascata-natal-400-leds-10m", "🔥 Cascata de Natal 400 LEDs 10m Branco Quente 8 Funções - R$ 65,99\n\nhttps://www.mercadolivre.com.br/cascata-natal-com-8-funcoes-400-leds-10-metros-branco-quente-extensivel-macho-femea-a-prova-dagua-area-interna-e-externo-para-casa-e-apartamento-laruno/p/MLB78874863?matt_tool=62475151&matt_word=alvesjailson56"),
    ("mobile-centopeia-bebe-chocalho", "🔥 Móbile Centopeia em Espiral para Carrinho e Berço com Chocalho Multisensorial - R$ 29,00\n\nhttps://www.mercadolivre.com.br/mobile-centopeia-em-espiral-bebe-para-carrinho-berco-com-chocalho-multisensorial-1-infancia-bebe-conforto-marca-d-dose/p/MLB64866580?matt_tool=62475151&matt_word=alvesjailson56"),
    ("cozinha-infantil-luz-33-acessorios", "🔥 Cozinha Infantil Brinquedo com Luz 33 Acessórios Sai Água Rosa - R$ 64,90\n\nhttps://www.mercadolivre.com.br/cozinha-infantil-brinquedo-com-luz-33-acessorios-sai-agua-rosa/p/MLB67746701?matt_tool=62475151&matt_word=alvesjailson56"),
    ("bebe-reborn-menina-48cm", "🔥 Bebê Reborn Boneca Realista de Silicone Menina 48cm - R$ 134,00\n\nhttps://www.mercadolivre.com.br/bebe-reborn-bonecas-realista-de-silicone-menina-48-cm/p/MLB65579852?matt_tool=62475151&matt_word=alvesjailson56"),
    ("mala-sweet-studio-abs-preta-2090", "🔥 Mala de Viagem Sweet Studio Bordo ABS Rodinhas 360 Preta - R$ 170,63\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/mala-de-viagem-sweet-studio-bordo-com-ziper-extensor-abs-rodinhas-360-leva-na-cabine-do-avisao-resistente-preto-2090/p/MLB51230190?matt_tool=62475151&matt_word=alvesjailson56"),
    ("laptop-infantil-candide-patrulha-canina", "🔥 Laptop Infantil Candide da Patrulha Canina Bilíngue - R$ 56,90\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/laptop-infantil-candide-da-patrulha-canina-bilingue/p/MLB26213266?matt_tool=62475151&matt_word=alvesjailson56"),
    ("kit-10-potes-1l-bpa-free", "🔥 Kit 10 Potes 1 Litro Transparente Marmita Fitness BPA Free Tampa Hermética - R$ 28,89\n\nhttps://www.mercadolivre.com.br/kit-10-potes-1-litro-transparente-marmita-fitness-bpa-free-tampa-hermetica-reutilizavel-micro-e-freezer-mantimentos-ponte-lar-utilidades/p/MLB27146487?matt_tool=62475151&matt_word=alvesjailson56"),
    ("jogo-utensilios-cozinha-silicone", "🔥 Jogo Completo de Utensílios de Cozinha de Silicone Itens Essenciais para sua Casa KITC/12 - R$ 34,98\n\nhttps://shopee.com.br/product/1748958014/58206542430", "https://down-br.img.susercontent.com/file/sg-11134201-8261o-mll05f35jb4073"),
    ("garrafa-termica-romantic-crown-800ml", "🔥 Garrafa Térmica ROMANTIC CROWN 800ml Aço Inox 304 com 2 Formas de Beber - R$ 44,99\n\nhttps://shopee.com.br/product/1350045638/55666184367", "https://down-br.img.susercontent.com/file/br-11134207-820m6-muvpgy6h648z59"),
    ("uno-all-wild-112-cartas", "🔥 UNO Jogo de Cartas All Wild com 112 cartas Mattel - R$ 15,39\n\nhttps://www.amazon.com.br/dp/B09MSB4X2G", "https://m.media-amazon.com/images/I/61MgQDbLuyL._AC_SL400_.jpg"),
    # Novo 08/12/2026 (busca rápida 21:24) — 59% OFF, verificado AO VIVO na página Shopee às 21:25 (R$ 40,89, de R$ 99,90, selo -59% Ofertas Relâmpago, em estoque, 8mil+ vendidos, 4,8); link direto product/ resolvido do s.shopee.com.br/9pgVdoqHd6
    ("rodo-mop-magico-limpeza-geral-plus", "🔥 Rodo Mop Mágico Fácil Limpeza Geral Plus Lava E Seca REFORÇADO - R$ 40,89\n\nhttps://shopee.com.br/product/338166673/19098878376", "https://down-br.img.susercontent.com/file/br-11134207-820md-mub1mxwnlr7k43"),
    # Novos 08/12/2026 (busca rápida 21:28) — 40%+ OFF, preços conferidos hoje em fontes públicas + ao vivo no navegador; TODOS com foto conferida visualmente (regra da foto obrigatória do dono, 21:27): Torradeira R$ 80,92 (de R$ 179,90, −55%, POD verificado hoje 20:38 + Bluesky POD 11:20; ASIN B09LD7YKGZ); Toyster R$ 30,36 (de R$ 54,90, −45%, POD verificado hoje 19:02; ASIN B0BYL159CY); Sanduicheira R$ 64,89 (de R$ 199,90, −68%, conferida AO VIVO na página Shopee às 21:33 — em estoque; preço da 127V, 220V indisponível; link direto product/ resolvido do s.shopee.com.br/7AfkLkzKWR). Fotos: Torradeira e Toyster conferidas abrindo a imagem (torradeira inox Oster; jogo de encaixe de números em madeira); Sanduicheira conferida abrindo a imagem (grill com 2 sanduíches). Links dp/ limpos, sem tag de afiliado de terceiros. Descartados: Mouse Vertical R$ 38,99 (mesmo produto já no bot mais barato, R$ 34,95, link 4VexhRArJf); iPhone Air R$ 5.414 c/ DESCONTABF300 (TudoCelular bloqueou com Cloudflare Turnstile, 6 tentativas — sem link específico, sem foto, sem verificação; fica p/ próxima); MELIVIP35 (termos — mínimo/limite — não confirmados em nenhuma fonte de hoje); I2GO Sound Go R$ 79,90 (sem "de" p/ confirmar 40%+); Cadeira Longarina R$ 115 (Nerd 159052, sem "de" e sem foto).
    ("torradeira-oster-simple-life-otor600", "🔥 Torradeira Simple Life Oster 220V Inox 650W OTOR600 - R$ 80,92\n\nhttps://www.amazon.com.br/dp/B09LD7YKGZ", "https://m.media-amazon.com/images/I/51xnI3C5AGL._AC_SL400_.jpg"),
    ("toyster-encaixando-numeros-madeira", "🔥 Toyster Encaixando Números Jogo de Encaixe Madeira - R$ 30,36\n\nhttps://www.amazon.com.br/dp/B0BYL159CY", "https://m.media-amazon.com/images/I/61UaVVzDjEL._AC_SL400_.jpg"),
    ("sanduicheira-grill-2em1-750w", "🔥 Sanduicheira Grill Elétrica Antiaderente 2 em 1 110V Ou 220V 750W - R$ 64,89\n-Somente 127V\n\nhttps://shopee.com.br/product/1251375938/53618323813", "https://down-br.img.susercontent.com/file/br-11134207-820li-mth341vplkhva2"),
    # Novos 08/12/2026 (busca rápida 21:41) — 40%+ OFF, preços conferidos AO VIVO na vitrine do ML às 21:44–21:49 (página do produto pediu login — padrão aceito; Honest Price hoje) e na página Shopee (Fruteira, sem login). TODOS com foto conferida visualmente (aberta a imagem do Honest Price): Conjunto Blackout R$ 89,99 (Antes R$ 179,90, −49%); Rayhaan Pacific Aura R$ 210,00 (de R$ 399 HP, −47%, sem "Antes" visível na vitrine); Sandália Papete R$ 39,45 (Antes R$ 78,90, −50%); Lancôme La Vie Est Belle L'Elixir R$ 458,67 (Antes R$ 969, −52%); Escrivaninha Berlim R$ 189,91 (Antes R$ 399,90, −52%); Mini Compressor R$ 59,29 (Antes R$ 157,98, −62%); Afnan 9pm R$ 199,90 (Antes R$ 363,45, −44%); Defenza R$ 55,80 no Pix (Antes R$ 137,90, −59%); Gel Darrow Actine R$ 52,38 no Pix (Antes R$ 96,99, −45%); Fruteira Acrílico R$ 24,90 (De R$ 49,80, −50%, Shopee, 4.9, 486 avaliações). Links diretos ML + etiqueta do Jailson; Shopee product/ direto. Descartados: Aparelho Jantar Saturno ("Antes" ao vivo R$ 132,30, só 15% OFF — o "de R$ 189" do HP não confere); Creatina Dark Lab 500g (foto do HP é de sandália anabela — foto trocada, sem foto certa); CK Be (preço ao vivo R$ 238,90, não R$ 198, e foto do HP é de facas); Mercedes-Benz Club Black (preço ao vivo R$ 312, não R$ 259, e foto mostra caixa de 50ml p/ anúncio de 100ml); Kit 2x Creatina Max Titanium (Amazon bloqueou — bot wall, preço não conferido ao vivo, só 1 fonte); INLAND SSD QN450 R$ 670 (Amazon bloqueou; Magalu R$ 1.545,78 e ML R$ 1.538,33 hoje — preço do Nerd não confirmado em nenhuma outra fonte, fica p/ próxima).
    ("conjunto-treino-blackout-top-legging", "🔥 Conjunto Feminino Para Treino Blackout Top E Legging - Arm - R$ 89,99\n\nhttps://produto.mercadolivre.com.br/MLB-5691193082-conjunto-feminino-para-treino-blackout-top-e-legging-arm-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796776563850-4uas.webp"),
    ("perfume-rayhaan-pacific-aura-100ml", "🔥 Perfume Árabe Rayhaan Pacific Aura Eau De Parfum 100 Ml - R$ 210,00\n\nhttps://www.mercadolivre.com.br/perfume-arabe-rayhaan-pacific-aura-eau-de-parfum-100-ml/p/MLB62498423?matt_tool=62475151&matt_word=alvesjailson56"),
    ("sandalia-papete-strass-moratta", "🔥 Sandália Papete Feminina Rasteira Confortável Strass Brilho - R$ 39,45\n\nhttps://produto.mercadolivre.com.br/MLB-4022703101-sandalia-papete-feminina-rasteira-confortavel-strass-brilho-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796776502421-ibm0.webp"),
    ("perfume-lancome-la-vie-est-belle-elixir-50ml", "🔥 Perfume Feminino Lancôme La Vie Est Belle L\"Elixir Eau de Parfum 50ml - R$ 458,67\n\nhttps://www.mercadolivre.com.br/perfume-feminino-lancome-la-vie-est-belle-lelixir-eau-de-parfum-50ml/p/MLB43277539?matt_tool=62475151&matt_word=alvesjailson56"),
    ("escrivaninha-industrial-l-berlim", "🔥 Escrivaninha Industrial Em L Berlim Mesa Escritório Home Office Para Estudo De Canto Em MDF Cor Canela Preto - R$ 189,91\n\nhttps://www.mercadolivre.com.br/escrivaninha-industrial-em-l-berlim-mesa-escritorio-home-office-para-estudo-de-canto-em-mdf-cor-canela-preto/p/MLB50107021?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796775830346-83a6.webp"),
    ("mini-compressor-ar-digital-portatil", "🔥 Mini Compressor De Ar Digital Portátil Bomba Elétrica Sem Fio Para Carro Moto E Bicicleta Calibrador De Pneus - R$ 59,29\n\nhttps://www.mercadolivre.com.br/mini-compressor-de-ar-digital-portatil-bomba-eletrica-sem-fio-para-carro-moto-e-bicicleta-calibrador-de-pneus/p/MLB56962915?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796774434564-xrj8.webp"),
    ("perfume-afnan-9pm-edp-100ml", "🔥 Perfume Árabe - Afnan 9pm Edp 100ml - Perfume Masculino - R$ 199,90\n\nhttps://www.mercadolivre.com.br/perfume-arabe-afnan-9pm-edp-100ml-perfume-masculino/up/MLBU5552300664?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796774334401-29th.webp"),
    ("defenza-antipulgas-msd-20-40kg", "🔥 Defenza Antipulgas E Carrapatos Msd Cães 20 A 40 Kg Cor Azul - R$ 55,80\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/defenza-antipulgas-e-carrapatos-msd-caes-20-a-40-kg-cor-azul/p/MLB36465796?matt_tool=62475151&matt_word=alvesjailson56"),
    ("gel-darrow-actine-400g", "🔥 Gel de Limpeza Facial Darrow Actine Oil Control Pele Mista Oleosa 400g - R$ 52,38\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/gel-de-limpeza-facial-darrow-actine-oil-control-pele-mista-oleosa-400g/p/MLB29886328?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796774962062-8m7j.webp"),
    ("fruteira-acrilico-borda-dourada-255cm", "🔥 Fruteira de Acrílico Transparente Borda Dourada 25,5cm Premium | Tigela Fruteira Grande Decorativa para Mesa Cozinha - R$ 24,90\n\nhttps://shopee.com.br/product/766187556/58218542455", "https://honestprice.com.br/img/ofertas/1796776056078-xo93.jpg"),
    # Novo 08/12/2026 (busca rápida 21:58) — 43% OFF (de R$ 399,90, preço de lançamento); R$ 267,90 na Amazon confirmado hoje pelo Tekimobile (conferido 08/12 21:57, vendido e enviado pela Amazon, em estoque) e R$ 227,71 = 267,90 × 0,85 com o cupom 15MARVEL, confirmado hoje por 4 fontes (Promotec Games 00:05 e 07/12, Jogo Barato, Caramelo, Big Ofertas). Foto conferida visualmente: capa do jogo Marvel's Wolverine PS5 (imagem da Amazon, m.media-amazon.com). Link curto link.amazon resolvido — página do produto confirmada ("Marvel's Wolverine - PlayStation 5"). Descartados nesta rodada: INLAND SSD QN450 R$ 670 (Amazon bloqueou a verificação ao vivo, sem "De" confirmado e sem foto verificada — fica p/ próxima); iPhone Air R$ 5.414 c/ DESCONTABF300 (TudoCelular 08/12 20:20 confirma o preço, mas sem link específico do produto e sem foto — fica p/ próxima; cupom DESCONTABF300 sem mínimo/validade confirmados — não adicionado); SSD Patriot R$ 368 e WD-40 Specialist R$ 59,09 (sem "De" p/ confirmar 40%+); Carrinho Freso R$ 351 (Amazon bloqueou, sem preço verificado); todos os demais posts do Nerd Ofertas de hoje já estavam no bot ou já descartados em rodadas anteriores.
    ("jogo-marvels-wolverine-ps5", "🔥 Marvel's Wolverine - PlayStation 5 - R$ 227,71\n-Cupom: `15MARVEL` (15% OFF) — o valor de R$ 227,71 só aparece depois de aplicar o cupom\n\nhttps://link.amazon/B0a9EheSg", "https://m.media-amazon.com/images/I/81HieNgPHTL._AC_SL400_.jpg"),
    # Novos 08/12/2026 (busca rápida 22:09) — 40%+ OFF, preços conferidos AO VIVO na vitrine ML às 22:08 (página do produto pediu login — padrão aceito) + fotos conferidas visualmente (aberta a imagem do Honest Price): Vestido Midi R$ 65,54 no Pix (de R$ 119,90, −45%); Creatina Dark Lab 500g R$ 49,90 (de R$ 99,80, −50%, loja oficial Dark Lab; o R$ 39,00 do HP era com VIDASAUDAVEL, que exige mínimo R$ 129 e não se aplica a 1 unidade — usado o preço base verificado ao vivo, sem cupom). Links diretos ML + etiqueta do Jailson. Descartados: Bronzer Lancôme (foto do HP é de bronzer compacto, não de sérum — sem foto certa); Perfume Aurora Vanilla (foto do HP é de chinelo Rider + preço ao vivo R$ 296,00, não R$ 236,00); CK Be 200ml (foto do HP continua sendo de facas + preço ao vivo R$ 238,90, não R$ 198,00). INLAND SSD QN450 R$ 670 (Nerd 159053, sem "de" e sem foto — fora).
    ("vestido-midi-modelador-vazado-festa", "🔥 Vestido Midi Modelador Elegante Vazado Moderno Festa - R$ 65,54\n-à vista no Pix\n\nhttps://produto.mercadolivre.com.br/MLB-4254490877-vestido-midi-modelador-elegante-vazado-moderno-festa-_JM?matt_tool=62475151&matt_word=alvesjailson56"),
    ("creatina-dark-lab-premium-pure-500g", "🔥 Creatina Dark Lab Premium Pure em Pó Sem Sabor 500g - R$ 49,90\n\nhttps://www.mercadolivre.com.br/creatina-dark-lab-premium-pure-em-po-sem-sabor-x-500g/p/MLB26796581?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novo 08/12/2026 (busca rápida 22:13) — 🚨 BUG DE PREÇO verificado AO VIVO no navegador às 22:17 (R$ 6,10, em estoque, botões de compra ativos, vendido por Larechurrasco/entregue por Magalu; JSON-LD da página confirma R$ 6,10 InStock). Preço de referência: a mesma linha Suvinil Piso 18L custa R$ 379–665 em outras lojas e R$ 432,48 na própria Magalu — ~98% OFF. Post novo do Nerd Ofertas 159054 às 22:11. Foto conferida visualmente (lata Suvinil "PISOS / PISO PREMIUM / CONTEÚDO 18 L"). Link direto Magalu, sem afiliado de terceiros. Descartado nesta rodada: INLAND SSD QN450 R$ 670 (Nerd 159053; Amazon bloqueou a verificação ao vivo — bot wall, sem "De" e sem foto — fica p/ próxima).
    # REMOVIDO 09/12/2026 (auditoria de fotos): link p/cfe0f10051 continua 404 (confirmado
    # 03:13 e 03:50); o anúncio ativo do mesmo produto (p/hee4ghj930, Lojamarelago) está
    # R$ 652,98 no Pix — o bug de R$ 6,10 não existe mais, então o item sai do bot.
    # Novo 08/12/2026 (busca rápida 22:26) — 60% OFF (de R$ 299,97); preço R$ 119,96 verificado AO VIVO na página Shopee às 22:29 (R$ 113,97 no Pix; 8.510 em estoque, 4,8, 72,5 mil avaliações, 100 mil+ vendidos, loja Ankco Shop; Pingtech #M547 hoje 21:18). Foto conferida visualmente (caixa de som vertical preta, 2 alto-falantes, anel LED RGB — XTrad CS-29), URL da imagem do produto na Shopee. Link direto product/ resolvido do s.shopee.com.br/6AnDIZ6bh7. Descartados p/ próxima (preço conferido, mas sem URL da foto — ML exige login): Echo Spot 2024 R$ 464,63 (MLB38277443) e Monitor 21,5" R$ 322,34 (MLB61766227).
    ("caixa-som-bluetooth-led-rgb-30w", "🔥 Caixa de Som Bluetooth Portátil com LED RGB FM USB TWS 30W - R$ 119,96\n-R$ 113,97 no Pix\n\nhttps://shopee.com.br/product/717396632/20997608223", "https://cf.shopee.com.br/file/br-11134207-7r98o-lqo1mmf95gcjc2"),
    # Novos 08/12/2026 (busca rápida 22:42) — 40%+ OFF, preços conferidos hoje no Honest Price (22:08) e títulos/preços conferidos no perfil ML ao vivo às 22:39–22:42 (página do produto pediu login — padrão aceito); TODOS com foto conferida visualmente (aberta a imagem do Honest Price): Meias Wilson R$ 37,00 (de R$ 119,00, −69%); Hugo Boss Bottled Night R$ 329,90 (de R$ 599,90, −45% — HP dizia R$ 329,00, usado o valor ao vivo); Whey Beijinho R$ 139,90 (de R$ 429,90, −67%, vendedor Soldiers Nutrition — a foto é do pote Soldiers, confere); Versace Eros Energy R$ 556,99 (de R$ 1.154, −52% — HP dizia R$ 516,00, usado o valor ao vivo); Armani Sì Passione R$ 425,88 no Pix (de R$ 909,00, −53%); Babuche Infantil R$ 34,90 (de R$ 59,90, −42%). Links diretos ML + etiqueta do Jailson. Descartados: Rayhaan Dark Leather R$ 163,00 (anúncio PAUSADO no ML e preço ao vivo R$ 204, não confere); Rasasi Hawas Ice R$ 185,00 (foto do HP é de chuteira Umbro — foto trocada, sem foto certa). Nerd Ofertas sem post novo após 159054 (Tinta Suvinil, já no bot); INLAND SSD QN450 R$ 670 (ASIN B02ayURhd) sem "De" e sem foto — fica p/ próxima.
    ("kit-9-meias-wilson-cano-medio", "🔥 Kit 9 Pares Meias Wilson Cano Médio Masculino Adulto - R$ 37,00\n\nhttps://produto.mercadolivre.com.br/MLB-5331250450-kit-9-pares-meias-wilson-cano-medio-masculino-adulto-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796778086150-zxnd.webp"),
    ("perfume-hugo-boss-bottled-night-100ml", "🔥 Perfume Hugo Boss Bottled Night Masculino Eau De Toilette 100ml - R$ 329,90\n\nhttps://www.mercadolivre.com.br/perfume-hugo-boss-bottled-night-masculino-eau-de-toilette-100ml/p/MLB6093027?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796830161732-q4t7.webp"),
    ("whey-concentrado-beijinho-1kg", "🔥 Whey Protein Concentrado 100% Puro - On / Optimum Sabor Beijinho 1kg - R$ 139,90\n\nhttps://www.mercadolivre.com.br/whey-protein-concentrado-100-puro-on-optimum-sabor-beijinho/p/MLB47679434?matt_tool=62475151&matt_word=alvesjailson56"),
    ("perfume-versace-eros-energy-200ml", "🔥 Perfume Versace Eros Energy EDP Masculino 200ml Cítrico Frutado - R$ 556,99\n\nhttps://www.mercadolivre.com.br/perfume-versace-eros-energy-edp-masculino-200ml-citrico-frutado/p/MLB43774625?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796821507037-ncy3.webp"),
    ("perfume-armani-si-passione-50ml", "🔥 Armani Beauty Perfume Feminino Sì Passione Eau de Parfum 50ml - R$ 425,88\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/armani-beauty-perfume-feminino-s-passione-eau-de-parfum-50ml/p/MLB18965803?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796777446232-ss9u.webp"),
    ("sandalia-babuche-infantil-cereja", "🔥 Sandália Babuche Infantil Menina Cereja Leve E Confortável - R$ 34,90\n\nhttps://produto.mercadolivre.com.br/MLB-4716077965-sandalia-babuche-infantil-menina-cereja-leve-e-confortavel-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796777429857-la7l.webp"),
    # Novos 08/12/2026 (busca rápida 22:50) — 40%+ OFF, preços conferidos AO VIVO nos cartões da vitrine ML às 22:52–22:56 (página do produto pediu login — padrão aceito) e TODAS as fotos conferidas visualmente (aberta a imagem do Honest Price): Cesto Bambu R$ 49,99 (Antes R$ 179,90, −72% BUG); Relógio Technos R$ 459,26 (Antes R$ 799, −42%); Kit 4 Shorts R$ 53,01 no Pix (Antes R$ 99,90, −46%); Kit de Pesca R$ 66,90 (Antes R$ 159,90, −58% — o R$ 41,00 do HP NÃO confere nem com o TOPACHADO: 66,90 × 0,7 = R$ 46,83); Rayhaan Elixir R$ 199,99 (Antes R$ 398,90, −49% — o R$ 175,00 do HP não confere); Top Whey R$ 179,00 com VIDASAUDAVEL (base R$ 199,00, Antes R$ 299,00; 199 × 0,9 = R$ 179,10; cupom já no bot). Links diretos ML + etiqueta do Jailson. Descartados: Lattafa Fahad R$ 249,90 ao vivo (Antes R$ 749,90 inflado; vs. de real R$ 399 do HP, só ~37%); Assala Malik R$ 225,11 ao vivo (Antes R$ 259,94, só 13%); Liquid Brun R$ 275,00 sem "Antes" no card (outros anúncios R$ 245–272, sem desconto claro); Kit Bermuda Lobo R$ 72,00 ao vivo (Antes R$ 119,80, só ~40% — 39,9%, abaixo do mínimo); Kit Potes Starhouse R$ 96,90 ao vivo (Antes R$ 129,90, só 25%).
    ("cesto-bambu-dobravel-texfine-60l", "🚨 BUG DE PREÇO 🔥 Cesto para Roupas Bambu Dobrável com Tampa Bege 60L Texfine - R$ 49,99\n\nhttps://www.mercadolivre.com.br/cesto-para-roupas-bambu-dobravel-com-tampa-bege-60l-texfine/p/MLB59142788?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796779753656-n9d1.webp"),
    ("relogio-technos-golf-cronografo-js25bcl1a", "🔥 Relógio Technos Masculino Golf Cronógrafo Aço Dourado Mostrador Azul JS25BCL/1A - R$ 459,26\n\nhttps://www.mercadolivre.com.br/relogio-technos-masculino-golf-cronografo-aco-dourado-mostrador-azul-js25bcl1a/p/MLB66118241?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796779713224-qe3v.webp"),
    ("kit-4-shorts-tactel-masculino", "🔥 Kit 4 Shorts Tactel Masculino Academia Treino Praia Casual - R$ 53,01\n-à vista no Pix\n\nhttps://produto.mercadolivre.com.br/MLB-5983716736-kit-4-shorts-tactel-masculino-academia-treino-praia-casual-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796779688258-j2g5.webp"),
    ("kit-pesca-completo-pescamping", "🔥 Kit de Pesca Completo Pescamping com Vara Telescópica de 1.7 m e Molinete - R$ 66,90\n\nhttps://www.mercadolivre.com.br/kit-de-pesca-completo-pescamping-com-vara-telescopica-de-17-m-e-molinete/p/MLB38127871?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796780499518-n2wn.webp"),
    ("perfume-rayhaan-elixir-100ml", "🔥 Perfume Rayhaan Elixir Eau De Parfum 100ml Spray Unisex - R$ 199,99\n\nhttps://www.mercadolivre.com.br/perfume-rayhaan-elixir-eau-de-parfum-100ml-spray-unisex/p/MLB39888963?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796778853554-v1bh.webp"),
    ("top-whey-3w-max-titanium-900g", "🔥 Top Whey Protein 3w 900g Whey Concentrado Max Titanium Sabor Chocolate - R$ 179,00\n-Resgate o cupom `VIDASAUDAVEL` (10% OFF) — o valor de R$ 179,00 só aparece depois de resgatar o cupom\n\nhttps://www.mercadolivre.com.br/top-whey-protein-3w-900g-whey-concetrado-max-titanium-sabor-chocolate/p/MLB40760753?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796778867740-z816.webp"),
    # Novo 08/12/2026 (busca rápida 23:03) — 42% OFF (de R$ 399,00, ref. real do Honest Price); preço R$ 230,00 verificado AO VIVO no cartão da vitrine ML às 23:10–23:14 (às 22:52 era R$ 249,90, só ~37% — o preço caiu e o desconto cruzou os 40%); foto conferida visualmente (frasco e caixa FAHAD Lattafa 80ml). Link direto ML + etiqueta do Jailson. Descartados nesta rodada: Assala Malik (ao vivo R$ 225,11, só 13%; foto do HP é de sabão OMO), Liquid Brun (ao vivo R$ 273,00, sem "Antes" — vs R$ 399 só ~32%), Kit Bermuda Lobo (ao vivo R$ 72,00, 39,9%; foto do HP é de pijama Stitch), Kit Potes Starhouse (ao vivo R$ 96,90, só 25%), Máscara Kérastase (ao vivo R$ 294,81, 31%; foto do HP é do perfume Scandal — com KERASTASE20 daria ~R$ 235,85, mas sem foto verificada não entra). Nerd Ofertas sem post novo acima de 159054 até 23:07.
    ("perfume-lattafa-fahad-80ml", "🔥 Perfume Lattafa Fahad Masculino Árabe Original 80ml - R$ 230,00\n\nhttps://www.mercadolivre.com.br/perfume-lattafa-fahad-masculino-arabe-original-80ml/p/MLB80113696?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novos 08/12/2026 (busca rápida 23:22) — verificados AO VIVO no navegador às 23:25–23:30: Pelúcia Stitch R$ 38,02 (de R$ 119,99, −68%, Shopee, 10 em estoque, foto conferida — Stitch azul com sorvete rosa); Pijama R$ 47,64 (Antes R$ 89,90, −47%, cartão da vitrine ML, +10 mil vendidos, MAIS VENDIDO, foto conferida); Eros Flame R$ 543,86 (Antes R$ 988,85, −45%, cartão da vitrine ML, foto conferida — HP dizia R$ 447, preço ao vivo é R$ 543,86); Emarati R$ 223,00 (Antes R$ 399,00, −44%, cartão da vitrine ML, foto conferida — HP dizia R$ 183, preço ao vivo é R$ 223,00). Links diretos ML + etiqueta do Jailson; Shopee product/ direto. Descartados: Shaker 3vs (ao vivo R$ 20,99, Antes R$ 27,99, só −25%; TOPACHADO não confirmado); Rayhaan Nocturno (ao vivo R$ 209,00, sem "Antes" no cartão — desconto não confirmado ao vivo); Pré Treino Prohibido (base ao vivo R$ 78,99, Antes R$ 125,99, só −37%; VOLTAAQUI não verificado — só VOLTAAQUI25 25% OFF existe, sem confirmação do código exato); Kit Potes Starhouse (foto do HP é de um tênis — foto trocada, sem foto verificada).
    ("pelucia-stitch-sorvete-16cm", "🔥 Pelúcia Stitch com Sorvete de 16cm - Squishmallows Disney - R$ 38,02\n\nhttps://shopee.com.br/product/341622697/23898425804", "https://down-br.img.susercontent.com/file/sg-11134201-7rffx-m960dntv7ezt10"),
    ("pijama-feminino-alcinha-baby-doll", "🔥 Pijama Feminino Alcinha Verão Baby Doll Blogueira Com Botões - R$ 47,64\n\nhttps://produto.mercadolivre.com.br/MLB-5633559242-pijama-feminino-alcinha-vero-baby-doll-blogueira-com-botoes-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796782766792-jlp8.webp"),
    ("perfume-versace-eros-flame-200ml", "🔥 Versace Eros Flame Eau de Parfum Masculino 200ml - R$ 543,86\n\nhttps://www.mercadolivre.com.br/versace-eros-flame-eau-de-parfum-masculino-200ml/p/MLB48644940?matt_tool=62475151&matt_word=alvesjailson56"),
    ("perfume-emarati-classic-stone-100ml", "🔥 Perfume Niche Emarati Classic Stone Edp 100ml - R$ 223,00\n\nhttps://www.mercadolivre.com.br/perfume-niche-emarati-classic-stone-edp-100ml/p/MLB63437659?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796780849645-arjv.webp"),
    # Novos 08/12/2026 (busca rápida 23:22) — 🚨 BUG Droga Raia, Nerd Ofertas post 159059 (23:18); preços conferidos AO VIVO nas páginas da Droga Raia às 23:31–23:32, iguais aos do post; fotos conferidas visualmente (og:image product-data.raiadrogasil.io). Referências: Kit Cadiveu 4 prod R$ 17 vs R$ 119,99 na Drogasil (kit igual, −86%); Cronograma Wella 500g R$ 7,70 vs R$ 499,90 na Época (mesmo produto, −98%); Kit Cadiveu 3 prod R$ 13,80 vs R$ 96,90 na Amazon (kit 3 prod, −86%); Wella Oil Reflections 500ml R$ 28,00, De R$ 54,99 na própria página (−49%), único com botão de compra sem CEP. ATENÇÃO: os 3 kits mostram "Sem estoque para o CEP informado" sem CEP preenchido — disponibilidade varia por CEP; entram como bug mesmo assim (preço confirmado ao vivo + referência muito acima).
    ("kit-cadiveu-bye-bye-frizz-4-produtos", "🚨 BUG DE PREÇO 🔥 Kit Cadiveu Professional Bye Bye Frizz Shampoo Máscara Selagem Gradativa e Açaí Oil 110 (4 Produtos) - R$ 17,00\n\nhttps://www.drogaraia.com.br/kit-cadiveu-professional-bye-bye-frizz-shampoo-mascara-selagem-gradativa-e-acai-oil-110-4-produtos-994471.html", "https://product-data.raiadrogasil.io/images/6744947.webp"),
    ("cronograma-capilar-wella-500g", "🚨 BUG DE PREÇO 🔥 Cronograma Capilar Wella Professionals 500g - R$ 7,70\n\nhttps://www.drogaraia.com.br/cronograma-capilar-wella-professionals-500g-824665.html", "https://product-data.raiadrogasil.io/images/4096863.webp"),
    ("kit-cadiveu-bye-bye-frizz-3-produtos", "🚨 BUG DE PREÇO 🔥 Kit Cadiveu Professional Bye Bye Frizz Shampoo Selagem Gradativa e Açaí Oil 110 (3 Produtos) - R$ 13,80\n\nhttps://www.drogaraia.com.br/kit-cadiveu-professional-bye-bye-frizz-shampoo-selagem-gradativa-e-acai-oil-110-3-produtos-994478.html", "https://product-data.raiadrogasil.io/images/6744956.webp"),
    ("mascara-wella-oil-reflections-500ml", "🔥 Wella Professionals Oil Reflections Luminous Reboost - Máscara Capilar 500ml - R$ 28,00\n\nhttps://www.drogaraia.com.br/wella-professionals-oil-reflections-luminous-reboost-mascara-capilar-500ml-777180.html", "https://product-data.raiadrogasil.io/images/4110936.webp"),
    # Novo 08/12/2026 (busca rápida 23:45) — 40% OFF, preço conferido AO VIVO na página Nuuvem às 23:47 (de R$ 269,90 por R$ 161,94, selo -40%, chave Steam); foto da capa conferida visualmente (arte oficial TEKKEN 8, banner Nuuvem). Descartados: boné Shopee R$ 17,35 (ao vivo só -35%, de R$ 26,69); Espanador AliExpress R$ 4,99 (Welcome deal só p/ novos, sem foto grande); WD_BLACK SN850X 2TB R$ 2.623 (~27% OFF vs R$ 3.610, cupom sem código, Amazon bloqueia).
    ("tekken-8-pc-nuuvem", "🔥 TEKKEN 8 (PC, Steam) - R$ 161,94\n\nhttps://www.nuuvem.com/br-pt/item/tekken-8", "https://assets.nuuvem.com/image/upload/t_banner_big/v1/products/64778de7906ce600160145df/banners/ggqjdsyjcgb3k6iypcr6.jpg"),
    # Novo 09/12/2026 (busca rápida 00:10) — 49% OFF (de R$ 274,21 por R$ 139,90), preço conferido AO VIVO no card do ML às 00:02–00:09 (selo 48% OFF; cálculo dá 49%), anúncio ativo, +5 mil vendidos, MAIS VENDIDO, frete grátis; foto conferida visualmente (furadeira amarela/preta The Black Tools 12V com maleta preta aberta). Link direto ML + etiqueta do Jailson. Descartados nesta rodada: Issey Miyake (card ao vivo R$ 324,89, só 5% OFF — HP R$ 310 não confere), Bidaya Sex On The Rocks (card R$ 248,00, só 34% OFF), Khadlaj Island (card R$ 374,32, sem "Antes" — HP R$ 177 não confere), Protetor Dahuer (card R$ 78,99, sem "Antes" — HP R$ 45 não confere); combo A57+Watch 9 (De R$ 2.609 por R$ 2.168, só 17% OFF; KFMELI sem termos confirmados; TudoCelular bloqueou com captcha).
    ("furadeira-parafusadeira-black-tools-tb12e", "🔥 Furadeira Parafusadeira Sem Fio Bateria Tb-12E 12v 3/8 10mm Maleta E Acessórios The Black Tools + Jogo Soquetes 40 Peças - R$ 139,90\n\nhttps://www.mercadolivre.com.br/furadeira-parafusadeira-sem-fio-bateria-tb-12e-12v-38-10mm-maleta-e-acessorios-the-black-tools-jogo-soquetes-40-pecas/p/MLB42134305?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796757623840-6r6k.webp"),
    # Novos 09/12/2026 (busca rápida 00:18) — 45% OFF cada, preços conferidos AO VIVO nas páginas Shopee às 00:14–00:17 (Nerd Ofertas posts 159067/159068, 00:07–00:08): Salto Baixo R$ 32,94 com cupom de loja (sem cupom R$ 59,90, −45%); Salto Bloco R$ 54,94 com cupom (sem cupom R$ 99,90, −45%). Cupom de loja 45% OFF acima de R$ 1, sem código, válido até 18/02/2027 — o valor anunciado só aparece com o cupom resgatado na página. Fotos conferidas visualmente (aberta a imagem da Shopee): sandália marrom salto baixo com enfeite de pedra; sandália preta salto bloco com tiras de strass. Links diretos product/ resolvidos dos s.shopee.com.br. Descartados: WD_BLACK SN7100 2TB R$ 2.545 (Amazon bloqueou a verificação ao vivo — bot wall, preço não confirmado; KaBuM R$ 5.436,06 é de vendedor marketplace, sem "De" — fica p/ próxima); cupom de loja Lumiss 45% OFF (sem código — não entra como cupom do bot, já explicado nos produtos).
    ("sandalia-lumiss-salto-baixo-fino", "🔥 Sandália Feminina Lumiss Salto Baixo Fino Confortável Bico Quadrado Enfeite Pedra Fivela - R$ 32,94\n-Com cupom de loja 45% OFF (resgate na página) — sem cupom R$ 59,90\n\nhttps://shopee.com.br/product/323760756/56650417369", "https://down-br.img.susercontent.com/file/br-11134207-81z1k-mgfjfhy99hxhae"),
    ("sandalia-lumiss-salto-bloco-strass", "🔥 Sandália Feminina Lumiss Salto Bloco Tiras Strass Brilho Preto - R$ 54,94\n-Com cupom de loja 45% OFF (resgate na página) — sem cupom R$ 99,90\n\nhttps://shopee.com.br/product/323760756/23592915237", "https://down-br.img.susercontent.com/file/br-11134207-7r98o-m5iqhpdhv5vp19"),
    # Novos 09/12/2026 (busca rápida 00:34) — jogos Steam baratos, 80–90% OFF, preços conferidos hoje no Adrenaline (artigo 09/12 01:59) e nas próprias páginas Steam: POSTAL 2 R$ 3,29, de R$ 32,99, -90% (Reyter + playze + SteamDB, promoção até 12/12); Undertale R$ 3,99, -80% (US$ 9,99 → US$ 1,99, até 17/12); LIMBO R$ 3,64, -90% (US$ 12,49 → US$ 1,24, até 14/12); Green Hell R$ 4,74, -90% (US$ 24,99 → US$ 2,49, até 17/12). Fotos: capas oficiais Steam conferidas visualmente no navegador — cada uma é a arte do jogo certo.
    ("postal-2-steam", "🚨 BUG DE PREÇO 🔥 POSTAL 2 (PC, Steam) - R$ 3,29\n\nhttps://store.steampowered.com/app/223470/POSTAL_2/", "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/223470/header.jpg?t=1794195312"),
    ("undertale-steam", "🚨 BUG DE PREÇO 🔥 Undertale (PC, Steam) - R$ 3,99\n\nhttps://store.steampowered.com/app/391540/Undertale/", "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/391540/header.jpg"),
    ("limbo-steam", "🚨 BUG DE PREÇO 🔥 LIMBO (PC, Steam) - R$ 3,64\n\nhttps://store.steampowered.com/app/48000/LIMBO/", "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/48000/header.jpg"),
    ("green-hell-steam", "🚨 BUG DE PREÇO 🔥 Green Hell (PC, Steam) - R$ 4,74\n\nhttps://store.steampowered.com/app/815370/Green_Hell/", "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/815370/header.jpg"),
    # Novo 09/12/2026 (busca rápida 00:42) — 46% OFF (de R$ 2.999 por R$ 1.609,30 no Pix com cupom ELETRONATAL 20% OFF, só no app); preço confirmado hoje por 3 fontes públicas (TudoCelular atualizado 08/12 23:34, Promobit e Tecnoblog 07/12; CahPromos repostou hoje 09/12). Amazon bloqueou a verificação ao vivo (bot wall, 2 navegadores, 00:42–00:46); ASIN B0FCYJ336S resolvido do link curto. Foto conferida visualmente: Moto G86 (imagem principal do artigo do TudoCelular sobre esta oferta; a foto mostra a cor rosa/magenta e a oferta é Verde Escuro — mesmo modelo).
    ("moto-g86-512gb", "🔥 Smartphone Motorola Moto G86 5G 512GB 8GB RAM Tela pOLED 120Hz Câmera 50MP Sony OIS - R$ 1.609,30\n-à vista no Pix\n-Cupom: `ELETRONATAL` (20% OFF, somente no APP) — o valor de R$ 1.609,30 no Pix só aparece depois de aplicar o cupom\n\nhttps://www.amazon.com.br/dp/B0FCYJ336S", "https://t2.tudocdn.net/845591?w=646&h=284"),
    # Novos 09/12/2026 (busca rápida 00:50) — preços conferidos AO VIVO nas páginas Shopee às 00:50–00:59 (navegador): Toalhas 4 Peças R$ 75,40 (De R$ 129,99, −42%, loja ToalhasLemarju 4.9, 7 mil+ vendidos, em estoque; o "De R$ 130,00" anunciado era R$ 129,99 — diferença de R$ 0,01); Copos 6x 350ml R$ 28,90 (De R$ 139,90, −79% BUG, loja Suas Compras Shop 4.9, 10 mil+ vendidos, em estoque — o R$ 6,00 anunciado NÃO confere, usado o preço ao vivo). Fotos conferidas visualmente (aberta a imagem da Shopee): 4 toalhas dobradas branco/azul com bordado dourado; 6 copos de vidro transparentes modelo Sydney. Links diretos product/ resolvidos dos s.shopee.com.br. Descartados: Armário Bela (cartão ML R$ 484,90, De R$ 799, só 39% — abaixo dos 40%; página exige login), Poltrona Bouclé (ao vivo R$ 515,20 no Pix, sem "De"), Macacões (ao vivo R$ 59,30 c/ cupom, sem "De"), Tinta Suvinil Rende & Cobre (ao vivo R$ 316,27 no Pix, sem "De"), Câmera Intelbras IM3 C (cartão ML R$ 263, sem "De"), Escova Alisador (ao vivo R$ 84,55 no Pix, sem "De"). Ficam p/ próxima (Amazon bot wall em todo o site, 2 navegadores): Toalhas Aconchego 5 peças R$ 18 (ASIN B0H764VJ3V), Philco PMO24E R$ 379,24 (B0H5MN9Z7M), Grill Cadence R$ 143,92 (B077NY4LLT), INLAND 2TB R$ 1.501 (B09H2YHXDB), Coach For Men R$ 358,74 (B0DN1GXWSN, CURTENATAL sem % confirmado). Nerd Ofertas sem post novo após 159076 (Giovanna Baby R$ 13,50, já descartado: só −32%). Nenhum cupom novo hoje além do MELI81 (já no bot).
    ("jogo-toalhas-banho-rosto-4pecas-premium", "🔥 Jogos de Toalhas Banho e Rosto Algodão 4 Peças Premium 1,45m X 75cm - 100% Algodão Alta Absorção - R$ 75,40\n\nhttps://shopee.com.br/product/1720816065/58203800944", "https://down-br.img.susercontent.com/file/br-11134207-820lc-mryq1h5ju9s7b5"),
    ("jogo-6-copos-vidro-350ml-sydney", "🚨 BUG DE PREÇO 🔥 Jogo De 6 Copos 350ml Em Vidro Ideal Para Água Suco Drinks e Refrigerante - R$ 28,90\n\nhttps://shopee.com.br/product/338558924/23797601113", "https://down-br.img.susercontent.com/file/br-11134207-820md-msbg5mgwb9c690"),
    # Novo 09/12/2026 (busca rápida 01:03) — 48,7% OFF, preço conferido AO VIVO no cartão da vitrine ML às 01:04–01:07 (R$ 233,91 no Pix, Antes R$ 455,90, selo 48% OFF; com cupom do cartão R$ 210,52 — código do cupom não identificado, não usado). Honest Price dizia R$ 201,00 de R$ 499,00 — NÃO confere, usado o valor ao vivo. Foto conferida visualmente (frasco preto Lionheart com medalhão de leão, imagem HP wi3y.webp). Link /p/MLB45447868 + etiqueta do Jailson. Página do produto pediu login na 2ª tentativa de confirmação (01:08) — padrão aceito nas rodadas anteriores (preço da vitrine + foto conferida).
    ("club-de-nuit-lionheart-armaf-100ml", "🔥 Club De Nuit Lionheart Armaf Man 100 ml EDP Genuíno - R$ 233,91\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/club-de-nuit-lionheart-armaf-man-100-ml-edp-genuino/p/MLB45447868?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796783460536-wi3y.webp"),
    # Novo 09/12/2026 (busca rápida 01:11) — 43% OFF (de R$ 35,00 por R$ 19,99, Ofertas Relâmpago), preço conferido AO VIVO na página Shopee às 01:14–01:19 (em estoque, Estoque Promocional 60, loja Auvo Moda 4,6, 613 avaliações, 1mil+ vendidos, tamanhos P–GG, cor Preto); link direto product/ resolvido do encurtador botvaro.com (link de outro canal, NÃO postado). Foto conferida visualmente (modelo de costas com o short preto de suplex de cintura alta — 1ª foto da galeria, campo "image" dos dados do produto). Descartados nesta rodada: Escova Alisador (ao vivo R$ 84,55 no Pix, sem "De" na página — desconto não confirmável, mesmo descarte da rodada 00:50); Funko POP! Mira R$ 78,87 (ASIN B0GZYCPSGK resolvido, mas Amazon bot wall bloqueou a página — preço e foto não confirmados); Grill Cadence R$ 143,92 (ASIN B077NY4LLT resolvido, Amazon bot wall — preço e foto não confirmados); Nerd Ofertas sem post novo após 159076 (Giovanna Baby R$ 13,50 só −32%; INLAND 2TB R$ 1.501 e WD_BLACK SN7100 R$ 2.545 sem "de" e sem foto; Toalhas Aconchego cupom 50% ESGOTADO). Nenhum cupom novo hoje além do MELI81 (já no bot).
    ("short-feminino-suplex-auvo-moda", "🔥 Short Feminino Suplex Curto Academia Fitness Cintura Alta Zero Transparência Preto Treino - R$ 19,99\n\nhttps://shopee.com.br/product/296735539/23795877591", "https://down-br.img.susercontent.com/file/br-11134207-820mg-moebnohfrb4724"),
    # Novo 09/12/2026 (busca rápida 01:22) — 47% OFF (de R$ 172,90 no ML; ref. R$ 159,90 na Amazon = −42%); preço R$ 92,13 confirmado hoje por 2 fontes (Tá Barato? Tô Comprando! + WebBusca: "Mercado Livre R$ 92,13 menor preço"). ML bloqueou a verificação ao vivo (tela de login em todas as páginas de produto, 01:24–01:27) — preço da vitrine do agregador + 2ª fonte. Foto conferida visualmente (mlstatic, imagem do próprio anúncio: liquidificador preto Mondial Turbo Power, copo com frutas; código L-99 FB não legível na imagem, mas é a foto do anúncio MLB15578948). Link /p/MLB15578948 + etiqueta do Jailson. Descartados nesta rodada: Fralda Huggies XG 112un (desconto real ~26% por unidade vs Amazon, "De" inflado); Armani Stronger With You R$ 244 (preço em conflito: HP/Pechinchou R$ 421 em 08/12); Switch OLED R$ 1.755,39, Galaxy A27 R$ 1.169, Monitor Odyssey G5 R$ 971, Olympikus Corre Vento 3 R$ 267,99 (todos com "De" inflado — desconto real < 40%); Kit 3 Assadeiras Marinex R$ 53,90 c/ UD5OFF (preço verificado ao vivo na Magalu, −40,1% sobre o De R$ 90,00, mas a foto do produto NÃO existe nos endereços mlcdn 90x90/800x800 — NoSuchKey — e sem foto verificada não entra, regra do dono; fica p/ próxima); Jogo de Lençol Queen R$ 42,68 (preço anunciado não se reproduz nem com o cupom 15PCMDEC). Nerd Ofertas sem post novo acima do 159076 (confirmado ao vivo 01:23). Nenhum cupom novo hoje além do MELI81 (já no bot).
    ("liquidificador-mondial-turbo-power-l99-fb", "🔥 Liquidificador Turbo Power Mondial 550W - L-99 FB - R$ 92,13\n\nhttps://www.mercadolivre.com.br/p/MLB15578948?matt_tool=62475151&matt_word=alvesjailson56", "https://http2.mlstatic.com/D_Q_NP_2X_744049-MLA99539379058_122025-AB.webp"),
    # Novo 09/12/2026 (busca rápida 01:47) — 40% OFF, menor preço histórico (lançamento R$ 3.499); R$ 1.666,00 no Pix / R$ 1.999 parcelado confirmado hoje pelo TudoCelular (artigo atualizado 08/12 23:40) com o cupom CASANATAL40 (já no bot, só no APP); ASIN B0FTG9XN48 resolvido do link do artigo (tag de afiliado do TudoCelular NÃO postada — link dp/ limpo). Foto conferida visualmente: OPPO Reno 14 F branco perolado com o desenho "cauda de sereia" (imagem principal do artigo do TudoCelular sobre esta oferta, mesmo padrão do Moto G86). Nerd Ofertas sem post novo acima de 159076 (verificado AO VIVO 01:48). COLECIONAR20 segue com 1 fonte só — não entra. Philco PMO24E R$ 379,24, Grill Cadence R$ 143,92 e Funko POP! Mira R$ 78,87 (CahPromos hoje, 2ª fonte dos preços) seguem pendentes — sem foto verificada da página do próprio produto (Amazon com bot wall).
    ("oppo-reno-14-f-5g", "🔥 Smartphone OPPO Reno 14 F 5G - R$ 1.666,00\n-à vista no Pix\n-Cupom: `CASANATAL40` (40% OFF) — o valor de R$ 1.666,00 no Pix só aparece depois de resgatar o cupom na página do produto\n\nhttps://www.amazon.com.br/dp/B0FTG9XN48", "https://t2.tudocdn.net/780295?w=646&h=284"),
    # Novos 09/12/2026 (busca rápida 02:02) — jogos PC com 75–90% OFF, preços conferidos hoje por 2 fontes cada (Reyter Bluesky 08/12 + playze) e nas páginas das lojas AO VIVO: SOMA R$ 17,79, de R$ 88,99, −80%, oferta até 16/12 (página Steam ao vivo: "SPECIAL PROMOTION! Offer ends 16 December", 80% off); Pumpkin Jack R$ 5,79, de R$ 57,99, −90% (página GOG ao vivo: 90% off, $29.99 → $2.99); Nox R$ 6,75, de R$ 29,25, −77%, oferta termina 11/12 (página GOG ao vivo: 77% off, $5.99 → $1.39, "Offer ends on: 12/11/2026"); Solasta R$ 19,75, de R$ 79,00, −75% (playze: loja oficial Brasil R$ 19,75). Fotos conferidas visualmente (baixada a imagem e aberta): capa oficial SOMA, logo Pumpkin Jack (GOG), arte da caixa Nox (GOG), capa oficial Solasta. Links diretos Steam/GOG, sem afiliado de terceiros. Nerd Ofertas sem post novo acima de 159076 (verificado AO VIVO no navegador às 02:02–02:03; último post 159076, Giovanna Baby R$ 13,50, só −32% — descartado). Descartados: iPhone 16 ML R$ 4.828,76 (só 38% OFF), Galaxy S26 FE R$ 3.499 (só 36% OFF vs R$ 5.499), Shovel Knight grátis PS Store (bug de 07/12, sem confirmação de que ainda está ativo hoje). Nenhum cupom novo hoje além do MELI81 (já no bot). Pendentes p/ próxima: Philco PMO24E, Grill Cadence, Funko Mira (Amazon bot wall, sem foto), INLAND 2TB R$ 1.501 (sem "De" e sem foto), COLECIONAR20 (1 fonte só).
    ("soma-steam", "🚨 BUG DE PREÇO 🔥 SOMA (PC, Steam) - R$ 17,79\n\nhttps://store.steampowered.com/app/282140/SOMA/", "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/282140/header.jpg"),
    ("pumpkin-jack-gog", "🚨 BUG DE PREÇO 🔥 Pumpkin Jack (PC, GOG) - R$ 5,79\n\nhttps://www.gog.com/en/game/pumpkin_jack", "https://images.gog-statics.com/7a9db612cbccd0694ec2a4869ddc9a2a765b4ec73ed9b211526b70b4696d664d_product_card_v2_logo_960x570.png"),
    ("nox-gog", "🚨 BUG DE PREÇO 🔥 Nox™ (PC, GOG) - R$ 6,75\n\nhttps://www.gog.com/en/game/nox", "https://images.gog.com/8b0cc082dfaeca48e73c8561f23f0c781c282d9b6dd635908e48d01e47f24ad9.jpg"),
    ("solasta-crown-of-the-magister-steam", "🚨 BUG DE PREÇO 🔥 Solasta: Crown of the Magister (PC, Steam) - R$ 19,75\n\nhttps://store.steampowered.com/app/1096530/Solasta_Crown_of_the_Magister/", "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/1096530/header.jpg"),
    # Novos 09/12/2026 (busca rápida 02:13) — 50–51% OFF, preços conferidos AO VIVO nas páginas Shopee às 02:14–02:17 (navegador): Painel Redondo R$ 29,95 (De R$ 59,90, −50%, piso da faixa R$ 29,95–R$ 59,73 por tamanho); Kit Cabeceira R$ 24,40 (De R$ 50,00 ao vivo, −51%, Ofertas Relâmpago). Fotos conferidas visualmente (aberta a imagem da Shopee): painel redondo preto "2027 Ano Novo" com relógio e taça; cabeceira estofada bege + painel ripado sobre a cama. Links diretos product/ resolvidos dos encurtadores botvaro (não postados). Descartados: Fechadura Ibratec Wave R$ 193,50 (sem "De" na página e vendedor "De Férias" com botões de compra desabilitados — não dá para comprar); Escova Alisador (ao vivo R$ 84,55 no Pix, sem "De" — desconto não confirmável, mesmo descarte das rodadas 00:50/01:11). Nerd Ofertas sem post novo acima de 159076 (verificado ao vivo 02:14–02:17). Nenhum cupom novo hoje além do MELI81 (já no bot).
    ("painel-redondo-ano-novo-2027", "🔥 Painel Redondo Ano Novo | Festa Fim de Ano | Tecido - R$ 29,95\n\nhttps://shopee.com.br/product/1207387517/58222878580", "https://down-br.img.susercontent.com/file/sg-11134201-825ah-mvg5s5t9sq2q91"),
    ("kit-cabeceira-premium-painel-ripado-mdf", "🔥 Kit Completo Cabeceira Premium Modular + Painel Ripado MDF Cama Casal King Queen Solteiro Envio Full - R$ 24,40\n\nhttps://shopee.com.br/product/518931513/58201522771", "https://down-br.img.susercontent.com/file/br-11134207-81z1k-mhw0o6yac1dyfb"),
    # Novo 09/12/2026 (busca rápida 02:49) — 58% OFF (de R$ 201,85 por R$ 84,55 no Pix); preço conferido AO VIVO na página Shopee às 02:50–02:57 (em estoque, Estoque Promocional 24, 6mil+ vendidos, 4.8, R$ 89,00 em outros métodos). "De" R$ 201,85 publicado hoje pelo ofertasemtemporeal (01:53 UTC: "De R$ 201,85 por R$ 109,00, 46% OFF" — a conta confere: 109/201,85 = 54% → 46% OFF; o preço ao vivo está ainda menor, R$ 84,55 no Pix). A página não exibe o "De" (oferta relâmpago sem valor riscado) — por isso foi descartado nas rodadas 00:50/01:11/02:13; o "De" publicado hoje por fonte pública, com a conta conferindo, é a evidência nova que permite entrar agora. Foto conferida visualmente (escova modeladora preta/dourada-rosé com a caixa Baihuo MY-7660 — é o produto certo). Link direto product/ resolvido do s.shopee.com.br/70MKOcKczn. Pendente p/ próxima: Carro Dinossauro Robô 2 em 1 Shopee R$ 74,88 (de R$ 159,32, −53%, preço confirmado ao vivo 02:50–02:57, 2 em estoque) — a URL da foto (down-br.img.susercontent.com/file/br-11134207-820ly-mrroa8n3kcsq0e) dá 404 no fetch direto, não deu para conferir a foto visualmente — sem foto verificada não entra (regra do dono). Amazon segue com bot wall em todo o domínio (Philco PMO24E R$ 379,24, Funko Mira R$ 78,87, Grill Cadence R$ 143,92, INLAND 2TB R$ 1.501 — sem verificação); iPhone Air R$ 5.414 c/ DESCONTABF300 segue sem link específico (TudoCelular com Turnstile, ML com login). Nerd Ofertas sem post novo após 159076 (verificado 02:47). Nenhum cupom novo hoje além do MELI81 (já no bot).
    ("escova-alisador-eletrica-2em1-shopee", "🔥 Escova Alisador Elétrica Quente Cabelo Com 2 Em1 Modelador 110V 220V - R$ 84,55\n-à vista no Pix\n\nhttps://shopee.com.br/product/919254450/23498856670", "https://down-br.img.susercontent.com/file/br-11134207-820lu-mub2tvg5wwzm26"),
    # Novo 09/12/2026 (busca rápida 03:08) — 61% OFF (de R$ 200,00 por R$ 78,99), preço conferido AO VIVO na página Shopee às 03:11–03:15 (botões Comprar Agora ativos, 99 disponíveis, cor Vermelha — Verde esgotada; loja KPJ IMPORTS, entrega 11–12/dez). Pendente desde 02:49 (preço então R$ 74,88, de R$ 159,32, com a URL da foto dando 404); agora a foto principal carrega (HTTP 200, 94KB) e foi conferida visualmente — carro-dinossauro robô vermelho com partes mecânicas cinza, é o produto certo. Link direto product/ resolvido da busca Shopee.
    ("carro-dinossauro-robo-2em1-shopee", "🔥 Carro Dinossauro Robô 2 em 1 Transformação Automático com Luzes e Som Eletrônico - R$ 78,99\n\nhttps://shopee.com.br/Carro-Dinossauro-Rob%C3%B4-Dois-Em-Um-Transfoma%C3%A7%C3%A3o-Autom%C3%A1tico-Com-Luzes-E-Som-Eletr%C3%B4nico-i.1036186330.22898124801", "https://down-br.img.susercontent.com/file/br-11134207-7r98o-m4ou3lrr2ddt07"),
    # Novo 09/12/2026 (busca rápida 03:18) — 40,1% OFF (de R$ 90,00 por R$ 53,90 com o cupom UD5OFF R$ 5 OFF; sem cupom R$ 58,90 no Pix, −35%); preço conferido AO VIVO na página Magalu às 03:20–03:29 (em estoque, botão ativo, vendido por lojasmillu/entregue por Magalu; JSON-LD confirma R$ 58,90 InStock) e reconfirmado por fetch da página às 03:30; mesmo preço já verificado ao vivo na rodada 01:22. Foto conferida visualmente no navegador (3 travessas de vidro empilhadas com rótulo Marinex, imagem da própria página do produto no CDN Magalu) — o CDN devolve 403 ao curl (proteção anti-hotlink), mas o bot cai para texto com prévia se o sendPhoto falhar. OBS: avaliação do produto é 1,0 (3 avaliações) — texto das avaliações não exposto na página; sem regra de nota no bot, entra assim mesmo e fica registrado. UD5OFF NÃO entra em CUPONS (mínimo não confirmado — só a linha de resgate no produto, como o cupom de loja Lumiss).
    ("kit-3-assadeiras-marinex-vidro-600ml", "🔥 Kit 3 Assadeira De Vidro Redonda Filetada Forma Marinex Com Aba 600ml - R$ 53,90\n-Resgate o cupom `UD5OFF` (R$ 5 OFF) — o valor de R$ 53,90 só aparece depois de aplicar o cupom\n\nhttps://www.magazineluiza.com.br/kit-3-assadeira-de-vidro-redonda-filetada-forma-marinex-com-aba-600ml/p/jeaj7eh712/ud/cjfa/?seller_id=lojasmillu"),
    # Novo 09/12/2026 (busca rápida 03:39) — 63% OFF no Pix (de R$ 2.499 na loja oficial Samsung, ref. Tekimobile conferido 09/12 03:43); preço R$ 919,08 no Pix / R$ 999,00 outros métodos verificado AO VIVO na página Shopee às 03:43–03:45 (loja Magalu, Lojas Oficiais, 4,9, 155 vendidos, em estoque). Foto conferida visualmente 2x (navegador + download): Galaxy Watch8 grafite, mostrador SAT 28. Link direto product/ resolvido do artigo Tekimobile. Bot já tem o Watch8 no ML (R$ 1.072) — este é outro anúncio/loja, preço menor, link e preço diferentes. Descartados: 8 itens da Honest Price — nenhum preço conferiu ao vivo na vitrine ML (Issey só 5% OFF; Bidaya 34%; Shaker 25% sem cupom verificado; demais sem "Antes" e com preço ao vivo maior que o da HP); fotos da HP de Rifaaqat (carrinho de bebê), Khadlaj (pegador de churrasco) e Dahuer (perfume Khadlaj) estavam trocadas.
    ("galaxy-watch8-40mm-shopee", "🔥 Smartwatch Samsung Galaxy Watch8 40mm Grafite 32GB Bluetooth - R$ 919,08\n-à vista no Pix\n\nhttps://shopee.com.br/product/1929663743/58270475390", "https://down-br.img.susercontent.com/file/sg-11134201-825aj-mu9oqztovuh142"),
    # Novo 09/12/2026 (busca rápida 03:49) — 47% OFF (de R$ 269,90 por R$ 143,92 com o cupom ELETRONATAL 20% OFF, só no APP — já no bot); preço confirmado hoje pelo CahPromos (09/12 01:51 UTC) e o "De" R$ 269,90 corroborado por crawls da própria página Amazon do ASIN B077NY4LLT; 2ª fonte (PromoTechBR/Pechinchou) mostra o mesmo produto com ELETRONATAL. Foto conferida visualmente (grill redondo com tampa de vidro, imagem da Amazon). Link dp/ limpo, sem tag de afiliado. Nerd Ofertas sem post novo acima de 159076 (verificado ao vivo 03:53); Honest Price: os 20 candidatos 40%+ já estão no bot ou já descartados — nada novo de lá.
    ("grill-cadence-perfect-taste-220v", "🔥 Grill Cadence Perfect Taste - 220V - R$ 143,92\n-Cupom: `ELETRONATAL` (20% OFF, somente no APP) — o valor de R$ 143,92 só aparece depois de aplicar o cupom\n\nhttps://www.amazon.com.br/dp/B077NY4LLT", "https://m.media-amazon.com/images/I/41Q4qiCIgzL._AC_SL400_.jpg"),
    # Novos 09/12/2026 (busca rápida manual, a pedido do dono) — preços conferidos AO VIVO nas páginas da Amazon (curl, 11:01): Ferro Arno Steamgliss 110V R$ 94,05 (De R$ 219,99, −57%); NexGard Spectra 7,6-15kg 3 tabletes R$ 185,04 (De R$ 379,00, −51%); Kit 12 Pares Meia Lupo R$ 66,49 (De R$ 206,99, −68%). Preços do Nerd (R$ 84 / R$ 149 / R$ 69) NÃO conferiram ao vivo — usados os preços ao vivo. Fotos conferidas visualmente (imagens da própria página Amazon): ferro verde Arno Steamgliss; caixa NexGard Spectra 3 tabletes 7,6-15kg; 12 pares de meias Lupo (4 pretas + 4 cinza claro + 4 chumbo). Links dp/ limpos, sem tag de afiliado.
    ("ferro-vapor-arno-steamgliss-fsgp-110v", "🔥 Ferro a Vapor Arno Steamgliss Base Antiaderente 1200W Verde FSGP 110V - R$ 94,05\n\nhttps://www.amazon.com.br/dp/B085M2NKKY", "https://m.media-amazon.com/images/I/61nJhLTwomL._AC_SL400_.jpg"),
    ("nexgard-spectra-76-15kg-3-tabletes", "🔥 NexGard SPECTRA Antipulgas e Vermífugo para Cães 7,6 a 15kg - 3 Tabletes - R$ 185,04\n\nhttps://www.amazon.com.br/dp/B0CP4FWQW9", "https://m.media-amazon.com/images/I/61mMe5KVjnL._AC_SL400_.jpg"),
    ("kit-12-pares-meia-lupo-sapatilha-invisivel", "🔥 Kit 12 Pares Meia Lupo Sapatilha Soquete Invisível Original Unissex - R$ 66,49\n\nhttps://www.amazon.com.br/dp/B0GXLZ1Z88", "https://m.media-amazon.com/images/I/71QLXERVEZL._AC_SL400_.jpg"),
    # Novos 09/12/2026 (busca rápida 11:13) — 40%+ OFF, preços conferidos AO VIVO nos cartões da vitrine ML às 11:07–11:12 (página do produto pediu login — padrão aceito) + fotos conferidas visualmente (imagens do Honest Price, todas do produto certo): Chinelos R$ 59,99 (Antes R$ 99,99, -40%, no limite); Carregador 25W R$ 29,49 (Antes R$ 78,90, -62%); TV Hisense 40 pol R$ 1.229 no Pix (Antes R$ 2.599, -52% — o R$ 1.093 c/ AQUITEMPROMO não foi testado sem login, usado o Pix verificado); Banderas King R$ 142,90 (Antes R$ 239, -40%); Banderas Golden Secret R$ 148,90 (Antes R$ 249, -40%); Creatina Growth 250g R$ 37,90 (Antes R$ 64,90, -41%); Fogão Consul R$ 902,00 só c/ M9MELI (base R$ 1.022 no Pix - R$ 120 = R$ 902, -41% sobre Antes R$ 1.539; sem cupom só 33%); Micro-ondas Electrolux 34L R$ 1.546 no Pix (Antes R$ 3.099, -50%). Links diretos ML + etiqueta do Jailson. Descartados: Eudora Club 6 (sem "Antes" ao vivo), Animale (sem "Antes"), Dr. Peanut (ao vivo R$ 39,16 no Pix, só 37%), Liquid Brun (ao vivo R$ 275, sem "Antes" — igual às rodadas anteriores), Galaxy A57 128GB (anúncio PAUSADO), Cervejeira Midea (ao vivo R$ 1.805, só 24% sobre Antes R$ 2.399). Cupons MELI03/MELIVC/M9MELI/AQUITEMPROMO já estavam no bot (rodada manual 11:05) — não repetidos.
    ("kit-2-chinelos-polo-wear", "🔥 Kit 2 Chinelos Estampados Polo Wear - R$ 59,99\n\nhttps://produto.mercadolivre.com.br/MLB-5292468551-kit-2-chinelos-estampados-polo-wear-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796824631895-53yr.webp"),
    ("carregador-super-rapido-25w-samsung", "🔥 Carregador Super Rápido 25W para Samsung Galaxy S24 S23 S22 S21 S20 FE Ultra Motorola Xiaomi LG - R$ 29,49\n\nhttps://www.mercadolivre.com.br/carregador-super-rapido-25w-para-samsung-galaxy-s24-s23-s22-s21-s20-fe-ultra-motorola-m22-m31-m32-m62-m63-m64-g15-xiaomi-redmi-note-12-13-14-15-lg-super-fast-cabo-blindado-tipo-usb-c-dtimp/p/MLB47889235?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796824478805-xut3.webp"),
    ("smart-tv-hisense-40a4nv-fhd", "🔥 Smart TV Hisense FHD 40 Polegadas 40A4NV com HDR10, DTS Virtual X, Compatibilidade Alexa - R$ 1.229,00\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/smart-tvhisense-fhd-40-polegadas-40a4nv-com-hdr10-dts-virtual-x-compatibilidade-alexa/p/MLB50911983?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796824452755-1num.webp"),
    ("perfume-banderas-king-of-seduction-absolute-100ml", "🔥 Perfume Banderas King of Seduction Absolute Eau de Toilette 100ml - R$ 142,90\n\nhttps://www.mercadolivre.com.br/perfume-banderas-king-of-seduction-absolute-eau-de-toilette-100-ml/p/MLB42135256?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796824406736-yne9.webp"),
    ("perfume-banderas-the-golden-secret-100ml", "🔥 Perfume Banderas The Golden Secret Eau de Toilette 100ml - R$ 148,90\n\nhttps://www.mercadolivre.com.br/perfume-banderas-the-golden-secret-eau-de-toilette-100-ml/p/MLB38497638?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796824394843-tzyh.webp"),
    ("creatina-growth-monohidratada-250g", "🔥 Creatina Growth Supplements Monohidratada em Pó Sem Sabor 250g - R$ 37,90\n\nhttps://www.mercadolivre.com.br/creatina-growth-supplements-monohidratada-em-po-sem-sabor-x-250g/p/MLB19603205?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796823787576-eoc9.webp"),
    ("fogao-consul-cfo4nar-4-bocas", "🔥 Fogão Consul CFO4NAR 4 Bocas Acendimento Automático Inox - R$ 902,00\n-à vista no Pix\n-Cupom: `M9MELI` (R$ 120 OFF acima de R$ 999) — o valor de R$ 902,00 só aparece depois de aplicar o cupom\n\nhttps://www.mercadolivre.com.br/fogao-consul-cfo4nar-4-bocas-acendimento-aut-inox/p/MLB6331388?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796821536718-b3o6.webp"),
    ("micro-ondas-embutir-electrolux-34l-me3bc", "🔥 Micro-ondas de Embutir Electrolux 34L Experience ME3BC - R$ 1.546,00\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/micro-ondas-de-embutir-electrolux-34l-experience-me3bc/p/MLB19642143?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796822218127-0fqd.webp"),
    # Novos 09/12/2026 (busca rápida 11:37) — Nerd Ofertas posts 159105/159096 + pendente PMO24E: Ferro Arno 220V R$ 85,00 (De R$ 219,99, −61%, preço ao vivo na página Amazon + Nerd); Whisky Jack Daniel's R$ 79,91 (De R$ 144,90, −45%, priceToPay ao vivo na página Amazon + Nerd); Micro-ondas Philco PMO24E 127V R$ 379,24 com ELETRONATAL 20% OFF (De R$ 640, −41%, preço ao vivo R$ 474,05 na página Amazon + cupom ELETRONATAL na página + 3 fontes hoje); Chave de Impacto Sigma SGT-7507-PRO R$ 289,00 EXCLUSIVO PRIME (de R$ 729, −60%, Nerd + Honest Price hoje; preço ao vivo sem Prime R$ 729). Fotos conferidas visualmente (imagens da própria página Amazon). Links dp/ limpos, sem tag de afiliado. Descartados: Bola Umbro R$ 39 (ao vivo R$ 126,22); Suco de Uva R$ 8 (sem preço ao vivo); Funko Mira R$ 78,87 (ao vivo R$ 112,73, De R$ 149,99, só −25%); INLAND 2TB R$ 1.501 (sem buybox na Amazon, sem "De"); iPhone 17 Pro Max R$ 10.299, Café Pilão R$ 11, Johnson's Baby R$ 35,27, Memória Multilaser R$ 248, TV TCL 50\" R$ 1.899 (sem 40%+).
    ("ferro-vapor-arno-steamgliss-fsgp-220v", "🔥 Ferro a Vapor Arno Steamgliss com Base Antiaderente, 1200W, Verde, FSGP 220V - R$ 85,00\n\nhttps://www.amazon.com.br/dp/B085M29TKS", "https://m.media-amazon.com/images/I/51+0kG4m5BL._AC_SL1200_.jpg"),
    ("whisky-jack-daniels-old-no7-700ml", "🔥 Whisky Jack Daniel's Old No. 7 Tennessee Whiskey 700ml - R$ 79,91\n\nhttps://www.amazon.com.br/dp/B000TVHK26", "https://m.media-amazon.com/images/I/71CTe+rARVL._AC_SL1500_.jpg"),
    ("micro-ondas-philco-pmo24e-127v", "🔥 Micro-ondas Philco 20L Espelhado Pintura Limpa Fácil PMO24E 127V - R$ 379,24\n-Cupom: `ELETRONATAL` (20% OFF, somente no APP) — o valor de R$ 379,24 só aparece depois de aplicar o cupom\n\nhttps://www.amazon.com.br/dp/B0H5MN9Z7M", "https://m.media-amazon.com/images/I/61PthfYJiIL._AC_SL1500_.jpg"),
    ("chave-impacto-sigma-sgt7507-pro", "🔥 Chave de Impacto a Bateria 21V 4Ah 1/2\" Brushless com 2 Baterias SGT-7507-PRO Sigma (110V/220V) - R$ 289,00\n-Somente Prime\n\nhttps://www.amazon.com.br/dp/B0F38S7VVY", "https://m.media-amazon.com/images/I/614j0I+LPKL._AC_SL1200_.jpg"),
    # Novo 09/12/2026 (busca rápida 11:37) — Nerd Ofertas post 159108 + Honest Price hoje: Caixa de Som Aiwa SP-05-LB R$ 344,00 (Antes R$ 599, −42%, preço ao vivo na vitrine ML, loja oficial, +5 mil vendidos; o R$ 251 com AQUITEMPROMO NÃO foi confirmado ao vivo — cupom sem valor visível sem login). Foto conferida visualmente (imagem do Honest Price: caixa Aiwa preta com LED). Link direto ML + etiqueta do Jailson.
    ("caixa-som-aiwa-sp-05-lb-30w", "🔥 Caixa De Som Speaker Bluetooth Aiwa SP-05-LB 30W IPX5 - R$ 344,00\n\nhttps://www.mercadolivre.com.br/caixa-de-som-speaker-aiwa-sp-05-lb-30w-bluetooth-ipx5/p/MLB53397326?matt_tool=62475151&matt_word=alvesjailson56"),
    # Novo 09/12/2026 (busca rápida 11:37) — Honest Price hoje: Balança Bioimpedância R$ 26,91 no Pix (Antes R$ 84,90, −68%), preço verificado AO VIVO na vitrine ML (anúncio MAIS VENDIDO, loja oficial Gatão, 4,8, +10 mil vendidos, frete grátis); foto do Honest Price conferida visualmente (balança smart de bioimpedância com app). Link direto ML + etiqueta do Jailson. Itens 2–17 do HP NÃO verificados — ML passou a bloquear com verificação de conta + reCAPTCHA (sem login, sem rota permitida); ficam p/ próxima. Galaxy A57 128GB (R$ 1.998,90 no Pix, −47%) e Cadeira Mônaco (R$ 967,91 no Pix, −46%) NÃO entram nesta rodada — preços verificados, mas sem foto (ML bloqueou as páginas, og:image não obtido).
    ("balanca-digital-bioimpedancia-smart-imc", "🔥 Balança Digital Bioimpedância Profissional smart IMC Bluetooth Corporal Aparelho Alta Capacidade aplicativo App para Android e para IOS - R$ 26,91\n-à vista no Pix\n\nhttps://produto.mercadolivre.com.br/MLB-4189368533?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796826282663-fv3a.webp"),
    # Novos 09/12/2026 (busca rápida 12:12) — 40%+ OFF, preços conferidos AO VIVO nos cartões da vitrine ML às 12:18–12:28 (página do produto pediu login — padrão aceito) + fotos conferidas visualmente (imagens do Honest Price, todas do produto certo): Azzaro R$ 509,00 base (Antes R$ 999, −49%; o R$ 479 do HP é com cupom não nomeado no cartão — usado o preço base verificado); Creatina Integral R$ 29,56 (Antes R$ 58, −49%, MAIS VENDIDO, +250 mil vendidos); Noor R$ 227,05 no Pix (Antes R$ 389,90, −41%; o R$ 209 do HP é com cupom — usado o preço base); Tapete 40un R$ 32,19 (Antes R$ 59, −45% — preço ao vivo menor que o R$ 39 do HP); Run 72 R$ 290,99 (Antes R$ 499,99, −41%, confere com o HP). Panela Mimo Style R$ 134,00 c/ CUPOMUD30 (somente no APP; página Magalu De R$ 412,48, 60% OFF, R$ 164,99 no Pix — 164,99 − 30 = 134,99 confere; Nerd + Pechinchou hoje confirmam R$ 134 com o cupom; foto é a imagem principal da própria página Magalu — CDN dá 403 ao curl, mesmo caso do kit Marinex). Links diretos ML + etiqueta do Jailson; link Magalu limpo (params de afiliado do Nerd removidos). Descartados: Duramo Rc2 (ao vivo só 32% OFF; R$ 172 c/ LOOKDODIA não aparece no cartão e não confere na conta), Switch + Mario Wonder (sem "De" na página Shopee), Trevalla (Amazon com bot wall em 2 navegadores — preço HP não verificado ao vivo, fica p/ próxima), MELIM1 e J4T3VI (só 1 fonte cada), Motorola Signature 27 (sem "de").
    ("perfume-azzaro-most-wanted-intense-100ml", "🔥 Perfume Masculino Eau de Parfum Azzaro The Most Wanted Intense 100ml - R$ 509,00\n\nhttps://www.mercadolivre.com.br/perfume-masculino-eau-de-parfum-azzaro-the-most-wanted-intense-100-ml/p/MLB19612966?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796827011144-xljq.webp"),
    ("creatina-integralmedica-hardcore-105g-120un", "🔥 Creatina Integralmédica Hardcore em Cápsula Sem Sabor 105g - 120 un - R$ 29,56\n\nhttps://www.mercadolivre.com.br/creatina-integralmedica-hardcore-em-capsula-sem-sabor-x-105g-de-120-un/p/MLB19540092?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796826263222-d6lt.webp"),
    ("perfume-noor-niche-avenue-100ml", "🔥 Perfume Árabe Noor Niche Avenue 100ml - R$ 227,05\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/perfume-arabe-noor-niche-avenue-100ml/p/MLB66789938?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796825643773-4hov.webp"),
    ("tapete-higienico-cachorro-40un-praid", "🔥 Tapete Higiênico Para Cachorro Super Absorvente 40 Unidades 60x60 Descartável Pet Cão Proteção Piso Alta Absorção - R$ 32,19\n\nhttps://www.mercadolivre.com.br/tapete-higienico-para-cachorro-super-absorvente-40-unidades-60x60-descartavel-pet-cao-protecao-piso-alta-absorcao/p/MLB67818621?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796825631868-wxe4.webp"),
    ("tenis-run-72-adidas", "🔥 Tênis Run 72 adidas - R$ 290,99\n\nhttps://produto.mercadolivre.com.br/MLB-5519805264-tnis-run-72-adidas-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796825605690-fcua.webp"),
    ("panela-pressao-mimo-style-pp42m", "🔥 Panela de Pressão Mimo Style Presscook 4,2L Antiaderente Indução Mármol PP42M - R$ 134,00\n-Somente no APP\n-Cupom: `CUPOMUD30` — o valor de R$ 134,00 só aparece depois de aplicar o cupom no APP\n\nhttps://www.magazineluiza.com.br/panela-de-pressao-mimo-style-presscook-42l-antiaderente-inducao-marmol-pp42m/p/cch136j1bb/ud/udpp/"),
    # Novos 09/12/2026 (busca rápida 12:33) — 40%+ OFF, preços conferidos AO VIVO na vitrine ML às 12:41–12:49 (página do produto pediu login — padrão aceito) + fotos conferidas visualmente (imagens do Honest Price, todas do produto certo): Escorredor R$ 78,99 (Antes R$ 189, −58%); Kit 12 Potes R$ 89,90 (Antes R$ 214,90, −58% — HP dizia R$ 89,59/de R$ 241,90, usado o valor ao vivo); Kit 3 Calça Country R$ 167,99 (Antes R$ 479,90, −64%); Kit 3 Regata R$ 69,99 (Antes R$ 128,91, −45%); Comedouro Looxopet R$ 149,98 (Antes R$ 258, −41%); Palmilha 4D R$ 24,40 no Pix (Antes R$ 58,90, −58%). Links diretos ML + etiqueta do Jailson. Descartados: Whey Morango (ao vivo só 34% — Antes R$ 110,90, não R$ 129; anúncio diferente do whey chocolate do bot, MLB74125007 vs MLB74125006); Cooktop Braslar (34% sem cupom; R$ 332,56 c/ AQUITEMPROMO não confirmável sem login); Billion Exclusive (ao vivo só 5% — Antes R$ 78,90, não R$ 129); Kit 2 Shorts Linho (29% sem cupom; R$ 40 c/ VANTAGEMMELI não confirmado, termos desconhecidos); Creatina Soldiers 1kg (ao vivo só 31% — Antes R$ 99,90, não R$ 239,90); Kit 2 Cadeiras Roma (39,67%, abaixo dos 40%).
    ("escorredor-louca-grande-cozinha", "🔥 Escorredor De Louça Grande Cozinha Prato Copo Talheres - R$ 78,99\n\nhttps://www.mercadolivre.com.br/escorredor-de-louca-grande-cozinha-prato-copo-talheres/p/MLB63930365?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796829100070-kb7a.webp"),
    ("kit-12-potes-hermeticos-plasutil", "🔥 Kit 12 Potes Herméticos Com Travas Plástico Cinza Plasútil - R$ 89,90\n\nhttps://www.mercadolivre.com.br/kit-12-potes-hermeticos-com-travas-plastico-cinza-plasutil/p/MLB52675726?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796829050718-kp71.webp"),
    ("kit-3-calca-country-muladeira", "🔥 Kit 3 Calça Country Muladeira Carpinteira Masculina Rodeio - R$ 167,99\n\nhttps://produto.mercadolivre.com.br/MLB-4002624413-kit-3-calca-country-muladeira-carpinteira-masculina-rodeio-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796828613156-zdaj.webp"),
    ("kit-3-regata-dry-fit-sandrini", "🔥 Kit 3 Regata Dry-fit Lisa Masculina Sandrini Academia Casual - R$ 69,99\n\nhttps://produto.mercadolivre.com.br/MLB-5933730066-kit-3-regata-dry-fit-lisa-masculina-sandrini-academia-casual-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796828030370-5tyt.webp"),
    ("comedouro-bebedouro-looxopet", "🔥 Comedouro Bebedouro Elevado Cães Duplo Lento Inox Grandes Ajustável Looxopet Preto - R$ 149,98\n\nhttps://www.mercadolivre.com.br/comedouro-bebedouro-elevado-caes-duplo-lento-inox-grandes-ajustavel-looxopet-preto/p/MLB51545405?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796827991337-dkoi.webp"),
    ("palmilha-conforto-4d-ortopedica", "🔥 Palmilha De Altíssimo Conforto 4d Tênis Sapatos Ortopédica - R$ 24,40\n-à vista no Pix\n\nhttps://produto.mercadolivre.com.br/MLB-3751983147-palmilha-de-altissimo-conforto-4d-tnis-sapatos-ortopedica-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796827963466-hpv8.webp"),
    # Novos 09/12/2026 (busca rápida 12:33) — Shopee + Amazon: Conjunto Blazer R$ 130,11 (R$ 123,61 no Pix; HP de R$ 228,26, −43%; página Shopee ao vivo NÃO exibe "De" — desconto calculado sobre o "de" do HP, preço ao vivo confere exatamente; em estoque, 1mil+ vendidos, 4.8); Garnier R$ 23,74 (de R$ 42,49, −44%; HP hoje + Caramelo 07/12 mesmo preço + Tom Niemand/Suricate/Pechinchou R$ 23,96; ASIN B0GRCS1DNN; Amazon com bot wall, sem verificação ao vivo). Fotos conferidas visualmente. Links diretos, sem tag de afiliado de terceiros.
    ("conjunto-blazer-pantalona-marant", "🔥 Conjunto Feminino 2 Peças Blazer Cropped Transpassado Manga Longa + Calça Pantalona Alfaiataria Marant Cintura Alta - R$ 130,11\n-R$ 123,61 no Pix\n\nhttps://shopee.com.br/product/1009317201/46156289243", "https://honestprice.com.br/img/ofertas/1796828448273-c8ss.jpg"),
    ("hidratante-garnier-uniform-matte-85g", "🔥 Hidratante Facial Garnier Uniform & Matte Gel Creme Toque Seco, 85g | Ácido Hialurônico, Niacinamida, Aloe Vera - R$ 23,74\n\nhttps://www.amazon.com.br/dp/B0GRCS1DNN", "https://m.media-amazon.com/images/I/71AQkwI-BAL._AC_SL400_.jpg"),
    # Novos 09/12/2026 (busca rápida 13:45) — 40%+ OFF, preços conferidos AO VIVO nas páginas Shopee às 13:52–13:58 (em estoque, botões de compra ativos) e no cartão da vitrine ML (Watch8; página do produto pediu login — padrão aceito) + fotos conferidas visualmente (imagens do Honest Price, todas do produto certo): Areia Tiger Cats R$ 65,90 (Antes R$ 110,90, −41%, 4.9, 18,8 mil vendidos); Maleta Ferramentas R$ 40,00 (Antes R$ 90,00, −56%, 15 disponíveis); Watch8 Prateado R$ 996,52 no Pix (Antes R$ 2.707, −63% — o R$ 1.022,00 do HP não confere, usado o valor ao vivo; cor Prateado, anúncio diferente do Grafite já no bot, MLB52053574 vs MLB52053098). Links diretos product/ Shopee e ML + etiqueta do Jailson. Descartados: Whey FTW (ao vivo R$ 75,66 no Pix, Antes R$ 78 — só ~3%, o "de R$ 182" do HP é inflado); Areia Kadi (ao vivo R$ 35,19, sem "Antes" — o R$ 29,24 é de outro anúncio); Puma Darter Pro (ao vivo R$ 305,35, sem "Antes" — o R$ 249,90 é outra cor/numeração); Travesseiros Pluma de Ganso (preço R$ 23,90 confirmado ao vivo, mas a página só mostra selo "20% OFF", sem "Antes" — o "de R$ 108,64" não confirmado, desconto real ~20%); L'Oréal FPS 60 (Amazon com erro em todo o site, nenhum preço visto — fica p/ próxima). Nerd Ofertas sem post novo acima de 159124 (verificado ao vivo 13:46–13:47). TOYSPLUS10 segue com 1 fonte só; Nutella CUPOMNUT10 e Dr. Peanut sem confirmação — ficam p/ próxima. Nenhum cupom novo nesta rodada.
    ("kit-2-areia-tiger-cats-mandioca-4kg", "🔥 Kit 2 Areia Sanitária Higiênica pra Gatos Natural 100% Mandioca Biodegradável Tiger Cats 4kg - R$ 65,90\n\nhttps://shopee.com.br/product/783368850/46512754376", "https://honestprice.com.br/img/ofertas/1796834428495-2pxw.jpg"),
    ("kit-maleta-estojo-ferramentas-9-pecas", "🔥 Kit Maleta Estojo Ferramentas 9 Peças Martelo Alicate Chave de Fenda Trena Portátil - R$ 40,00\n\nhttps://shopee.com.br/product/1348415937/21299606028", "https://honestprice.com.br/img/ofertas/1796833197265-0rb2.jpg"),
    ("galaxy-watch8-40mm-prateado", "🔥 Smartwatch Samsung Galaxy Watch 8 40mm Prateado com Bluetooth e Wi-Fi - R$ 996,52\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/smartwatch-samsung-galaxy-watch-8-40mm-prateado-com-bluetooth-e-wi-fi/p/MLB52053574?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796832891228-ltpl.webp"),
    # Novos 09/12/2026 (busca rápida 14:08) — 40%+ OFF, preços conferidos AO VIVO no navegador às 14:11–14:23 (vitrine ML — a página do produto pediu login, padrão aceito — e páginas Shopee) + roteador Deco X50 conferido AO VIVO via curl na página Amazon às 14:26 (De R$ 1.499, priceToPay R$ 640,04 no Pix, displayPrice R$ 753). TODAS as fotos conferidas visualmente (baixadas e vistas): panela cinza granito c/ tampa inox; Sheba Melty Tuna 4 sachês; pacote Higienepet 50un 60x60 c/ cachorro; relógio OPK aço prateado mostrador preto; 10 potes de vidro c/ tampas pretas (a caixa da foto diz "5 PEÇAS" — é a caixa interna do conjunto; a foto mostra os 10 potes); cozedor branco c/ ovos; saia vermelha 90cm sob a árvore (foto diz "Modelo 90 cm"); 2 cilindros brancos Deco. Preços ao vivo usados (HP divergia em 3): Panela R$ 155,19 (R$ 147,43 no Pix, de R$ 309,90, −50%); Sheba R$ 14,99 (de R$ 25,50 ao vivo, −41%); Tapete R$ 45,59 no Pix (de R$ 89,90, −49% — HP dizia R$ 45,00/de R$ 89,00); Opk R$ 105,77 no Pix (de R$ 225,72, −53% — o R$ 84,00 c/ MELICOMPRAAI NÃO confere: Pechinchou marca a oferta como encerrada a R$ 60,48; MELICOMPRAAI sem termos confirmados — NÃO entra como cupom); Potes R$ 44,70 (de R$ 89,90, −50% — vitrine indicava "com cupom", cupom não identificado, preço do card mantido sem linha de cupom); Cozedor R$ 34,99 cor aleatória (de R$ 99,00, −65% — o R$ 30,98 do Bluesky NÃO confere; Branco 110V R$ 35,99); Saia 90cm R$ 17,44 (de R$ 59,90, −71% BUG — 40cm R$ 19,90 e 60cm R$ 17,90, preço do bug só no 90cm); Deco X50 R$ 640,04 no Pix (R$ 753,00 parcelado, de R$ 1.499, −57% no Pix). Links diretos ML + etiqueta do Jailson; Shopee product/ direto; Amazon dp/ limpo. Descartados: BOLD Wafer (ao vivo R$ 106,65, só 17% OFF — HP R$ 72,00 não confere); TOYSPLUS10 segue c/ 1 fonte só; Nutella CUPOMNUT10 e Dr. Peanut sem confirmação; L'Oréal FPS 60 sem verificação.
    ("panela-pressao-ceramica-42l-pratitudo", "🔥 Panela de Pressão Cerâmica Antiaderente Indução 4,2L 20cm 4 Válvulas de Segurança Fechamento Externo Tampa Inox Gás Elétrico Pratitudo Essencial Cinza Granito - R$ 155,19\n-R$ 147,43 no Pix\n\nhttps://www.mercadolivre.com.br/panela-de-pressao-ceramica-antiaderente-inducao-42-litros-20cm-4-valvulas-de-seguranca-fechamento-externo-tampa-inox-gas-eletrico-pratitudo-essencial-cinza-granito/p/MLB81420677?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796822697059-ovy2.webp"),
    ("petisco-sheba-cremoso-atum-4un", "🔥 Petisco Sheba Cremoso para Gatos Sabor Atum 4 Unidades - R$ 14,99\n\nhttps://shopee.com.br/product/398944029/28184782899", "https://down-br.img.susercontent.com/file/sg-11134201-7ren7-m8ytkhjdapht63"),
    ("tapete-higienico-higienepet-50un-60x60", "🔥 Tapete Higiênico para Cães 60x60cm 50 Unidades Premium Higienepet - R$ 45,59\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/tapete-higienico-pcaes-60x60cm-50-unidades-premium-higienepet/p/MLB52110393?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796822314145-bgkr.webp"),
    ("relogio-opk-quartz-6026", "🔥 Relógio Masculino Opk Quartz Original em Aço Inoxidável 6026 - R$ 105,77\n-à vista no Pix\n\nhttps://produto.mercadolivre.com.br/MLB-3970370255-opk-relogio-masculino-quartz-original-em-aco-inoxidavel-6026-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796822159417-sntq.webp"),
    ("conjunto-10-potes-vidro-organizadores", "🔥 Conjunto 10 Potes Vidro Organizadores de Cozinha Multiuso Transparente - R$ 44,70\n\nhttps://www.mercadolivre.com.br/conjunto-10-potes-vidro-organizadores-de-cozinha-multiuso-transparente/p/MLB68847931?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796821961754-ke4o.webp"),
    ("cozedor-ovos-eletrico-portatil-vapor", "🔥 Cozedor de Ovos Elétrico Portátil Cozinha à Vapor 110V/220V - R$ 34,99\n-Cor aleatória (Branco 110V R$ 35,99)\n\nhttps://shopee.com.br/product/1531826276/23199020709", "https://down-br.img.susercontent.com/file/br-11134207-81z1k-mft5kdlizpxj1d"),
    ("saia-arvore-natal-90cm-vermelha", "🚨 BUG DE PREÇO 🔥 Saia para Árvore de Natal 90cm Tapete Base Decorativa Vermelha Papai Noel - R$ 17,44\n\nhttps://shopee.com.br/product/907619591/46866768701", "https://down-br.img.susercontent.com/file/sg-11134201-8258c-mscq2ly3ke82c1"),
    ("roteador-deco-x50-2un-tp-link", "🔥 Deco X50 (2 un.) Roteador Mesh Wi-Fi 6 AX3000 Dual Band, Cobertura de até 400 m², Conexão para até 150 Dispositivos - R$ 640,04\n-à vista no Pix\n\nhttps://www.amazon.com.br/dp/B0D4ZLWZBW", "https://m.media-amazon.com/images/I/41GlrURm1+L._AC_SL400_.jpg"),
    # Novos 09/12/2026 (busca rápida 14:36) — Nerd Ofertas post 159126 (14:17): Cuecas R$ 29,90 ao vivo (Antes R$ 129,99, −77% BUG), verificado AO VIVO no cartão da vitrine social do Nerd no ML às 14:41–14:48 (anúncio ativo, +100 vendidos, 4.2, frete grátis; o R$ 29,00 anunciado/Pechinchou não confere — usado o valor ao vivo R$ 29,90). Link direto /up/MLBU4129930577 + etiqueta do Jailson. Foto conferida visualmente (6 cuecas boxer Náutica — teal, branca, marinho, azul, 2 pretas — imagem "Foto real do produto" do Pechinchou, mesmo produto do anúncio). Sérum Effaclar R$ 68,11 no Pix (R$ 93,29 outros), De R$ 119,90, −43%, preço conferido AO VIVO na página Amazon via curl às 14:39 (priceToPay R$ 68,11, basisPrice R$ 119,90); foto conferida visualmente (frasco Effaclar Supramolecular, imagem da própria página Amazon). Descartados: Bettdow SmartWatch (ao vivo R$ 129,20, sem "De" — o R$ 91 no Pix do HP não aparece); Jogo de Banho Camesa (ao vivo R$ 69,67, De R$ 84,90, só −17% — o de R$ 159 do HP não confere); 16 itens do HP (Chave Catraca, DualShock 4 preto/Magma, Body Splash, Attracione, Whey Dark Lab 900g, Pedigree, VYROX, Scalibor, Piscina Intex, Pneu Maxtrek, Camisetas Canelada, Armaf Urban Elixir, Rayhaan Aquatica, QRD Ferrox, Lava Jato) — ML bloqueou TODAS as verificações ao vivo com tela de verificação de conta (login), no navegador e no curl; sem verificação não entram (regra dura) — ficam p/ próxima. Cupom VESTIDOSMELI (Nerd 159127, 15% OFF acima de R$ 59, limite R$ 15) segue com 1 fonte só — não entra nesta rodada.
    ("kit-6-cuecas-boxer-nautica-microfibra", '🚨 BUG DE PREÇO 🔥 Kit 6 Cuecas Boxer Náutica Microfibra Adulto - R$ 29,90\n\nhttps://www.mercadolivre.com.br/kit-6-cuecas-boxer-nautica-microfibra-adulto/up/MLBU4129930577?matt_tool=62475151&matt_word=alvesjailson56'),
    ("serum-la-roche-posay-effaclar-40ml", "🔥 Sérum Facial La Roche-Posay Effaclar, 40ml | Com tecnologia supramolecular, Ácido Salicílico e Niacinamida que controla a oleosidade e reduz poros dilatados - R$ 68,11\n-à vista no Pix\n\nhttps://www.amazon.com.br/dp/B0HB73896M", "https://m.media-amazon.com/images/I/51188ONxL5L._AC_SL400_.jpg"),
    # Novos 09/12/2026 (busca rápida 14:57) — 40%+ OFF, preços conferidos AO VIVO no cartão da vitrine social do ML às 15:03–15:27 (página do produto bloqueada por verificação de conta — padrão aceito, mesmo da rodada 13:45) + fotos conferidas visualmente (imagens do Honest Price, baixadas e vistas, todas do produto certo). Preços AO VIVO usados (HP divergia em 5): Catraca R$ 29,90 (Antes R$ 81, −63% — HP dizia R$ 22,66); Body Splash R$ 66,77 (Antes R$ 125,99, −47% — HP dizia R$ 47,00); Magma Red R$ 99,90 (Antes R$ 199,90, −50% — HP dizia R$ 89,90); Pedigree R$ 51,99 (Antes R$ 108,99, −52%); Scalibor R$ 54,42 no Pix (Antes R$ 105,80, −49%); Piscina Intex R$ 78,30 (Antes R$ 154,99, −49%); Camisetas Canelada R$ 75,00 (Antes R$ 131,50, −43%); QRD Ferrox R$ 301,40 no Pix (Antes R$ 549,00, −45% — outros meios R$ 334,89, −39%). Descartados: Dualshock 4 Preto (sumiu da lista do HP; o preto que aparece é R$ 149,90); Whey Dark Lab 900g (ao vivo R$ 149,90 SÓ com cupom VIDASAUDAVEL — preço com cupom não confirmável sem login, fica p/ próxima); Attracione Men (Antes ao vivo R$ 59, só −5% — o "de R$ 149" do HP é inflado); VYROX (ao vivo R$ 24,69 no Pix, Antes R$ 39,99, só −38%); Armaf Urban Elixir (ao vivo R$ 222, sem Antes — o R$ 210 do HP era com cupom PELEILUMINADA, não verificado); Pneu Maxtrek (ao vivo R$ 298,92, Antes R$ 342,40, só −13%); Lava Jato (ao vivo R$ 90,97 no Pix, Antes R$ 129,99, só −30%). Foto das cuecas (14:36) NÃO recuperada — página do produto segue bloqueada; item segue sem foto no bot (já enviado, não dá para chamar de volta).
    ("jogo-chave-catraca-40-pecas", "🔥 Jogo De Chave Catraca Canhão Cachimbo Com 40 Peças Soquetes - R$ 29,90\n\nhttps://www.mercadolivre.com.br/jogo-de-chave-catraca-canhao-cachimbo-com-40-pecas-soquetes/p/MLB62182188?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796835559964-1dzu.webp"),
    ("kit-4-body-splash-arabe-200ml", "🔥 Kit 4 Body Splash Árabe Masculinos 200ml cada Qualidade Premium - R$ 66,77\n\nhttps://www.mercadolivre.com.br/kit-4-body-splash-arabe-masculinos-200ml-cada-qualidade-premium/p/MLB81084551?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796837142449-q42k.webp"),
    ("controle-dualshock-4-magma-red", "🔥 Controle Joystick Playstation Dualshock 4 Magma Red Sony - R$ 99,90\n\nhttps://www.mercadolivre.com.br/controle-joystick-playstation-dualshock-4-magma-red-sony/p/MLB10312333?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796837105590-sqqi.webp"),
    ("racao-pedigree-saches-18un", "🔥 Ração Úmida Pedigree para Cães Adultos Raças Pequenas Sachês Carne 100g - Caixa com 18 unidades - R$ 51,99\n\nhttps://www.mercadolivre.com.br/p/MLB19558377?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796835424802-0uuo.webp"),
    ("coleira-scalibor-48cm", "🔥 Coleira Antiparasitário Para Pulgas Msd Scalibor 48cm Unidade - R$ 54,42\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/p/MLB62110513?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796836505941-91fa.webp"),
    ("piscina-intex-cogumelo-45l", "🔥 Piscina Inflável cogumelo 45L - Intex - R$ 78,30\n\nhttps://www.mercadolivre.com.br/p/MLB15777772?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796835414718-5aer.webp"),
    ("kit-4-camisetas-canelada-americana", "🔥 Kit 4 Camisetas Canelada Americana Masculina Ribana Premium - R$ 75,00\n\nhttps://produto.mercadolivre.com.br/MLB-4349746603-kit-4-camisetas-canelada-americana-masculina-ribana-premium-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796837230289-5q67.webp"),
    ("controle-qrd-ferrox-m5", "🔥 QRD Ferrox M5 Controle Sem Fio Para Xbox Series X|S, Xbox One, Pc, Switch E Android Ios Preto - R$ 301,40\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/qrd-ferrox-m5-controle-sem-fio-para-xbox-series-xs-xbox-one-pc-switch-e-android-ios-preto/p/MLB54104994?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796837211423-c5qs.webp"),
    # Novos 09/12/2026 (busca rápida 15:33) — 40%+ OFF, preços conferidos AO VIVO no cartão da vitrine social do ML às 15:35–15:46 (página do produto pediu login — padrão aceito) e na página Amazon via curl (Watch Ultra 3, 15:48) + fotos conferidas visualmente (baixadas e vistas, todas do produto certo). ATENÇÃO: as imagens do Honest Price vieram com o índice deslocado em alguns itens — a foto da Prancha (ryh2) e da Kaiak (kt6w) foram confirmadas pelo navegador; Regata (jus2), Taiff (8t3g), Natura Homem (0jik), Quatree (mh8o), Nutrimais (rvgj), Gamesir (jpru) e Shorts (w59r) foram conferidas aqui abrindo o arquivo. Preços AO VIVO usados (HP divergia em 5): Prancha R$ 94,00 (Antes R$ 193,86, −51% — HP dizia R$ 89/de R$ 199); Regata R$ 64,99 (Antes R$ 143,45, −54% — HP dizia R$ 29,50/de R$ 64,14); DeWEN R$ 252,17 (Antes R$ 610, −58%); Taiff R$ 303,62 (Antes R$ 613,74, −50%, +50 em estoque); Natura Homem R$ 124,90 (Antes R$ 214,90, −41% — HP dizia R$ 109); Quatree Select R$ 166,00 (Antes R$ 277,90, −40%); Nutrimais R$ 65,55 (Antes R$ 159,90, −59%); Kaiak R$ 96,84 (Antes R$ 189,90, −49%); Gamesir R$ 256,73 no Pix (Antes R$ 509,90, −49%); Shorts Relaxado R$ 71,99 sem cupom (Antes R$ 129,90, −44% — outro anúncio, MLB-4166639491, diferente do MLB-5983716736 do bot); Robô B&B R$ 39,99 (de R$ 121,18 HP, −67% — outro anúncio Shopee, loja 998300965/item 22199220609, diferente do bot R$ 49,98); Graminha R$ 30,24 (De R$ 75,59, −60%, Shopee ao vivo); Watch Ultra 3 R$ 4.799,00 c/ CASANATAL40 (página R$ 7.999, De R$ 11.799, −59% c/ cupom — o cupom aparece NA PÁGINA do produto: "Insira o código CASANATAL40 na finalização da compra", 40% OFF Casa e Entretenimento no app; foto Amazon conferida). Links diretos ML + etiqueta do Jailson; Shopee product/ direto; Amazon dp/ limpo. Descartados: NB 480 e Fila Fastpace (Amazon com bot wall no navegador e sem preço no curl — sem verificação); INLAND 2TB R$ 1.441 (sem "De" confirmado, ~24% vs R$ 1.899); Mawwal Malek (sem "Antes" ao vivo); Lixeira Sensor (só −27% sem cupom; EXCLUSIVONOMELI não confirmado); Nutella 350g (só −28,5% sem cupom; CUPOMNUT10 não confirmado ao vivo — preço c/ cupom R$ 14/R$ 15,99 em conflito); Johnson's Baby 159133 (Amazon, sem verificação); Nerd 159131 = COLECIONAR20, já no bot.
    ("prancha-alisadora-mondial-p20", "🔥 Prancha Alisadora Mondial Golden Rose/Preto Bivolt P-20 - R$ 94,00\n\nhttps://www.mercadolivre.com.br/prancha-alisadora-mondial-golden-rosepreto-bivolt-p-20/p/MLB14180098?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796839799916-ryh2.webp"),
    ("kit-3-regata-oversized-machao", "🔥 Kit 3 Regata Oversized Machão Streetwear Lisa Casual Básicas - R$ 64,99\n\nhttps://produto.mercadolivre.com.br/MLB-4267315123-kit-3-regata-oversized-macho-streetwear-lisa-casual-basicas-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796839059203-jus2.webp"),
    ("chave-impacto-dewen-dw115", "🔥 Chave de Impacto DeWEN DW-115 1/2\" Brushless 450 Nm com 2 Baterias 88V e Acessórios - R$ 252,17\n\nhttps://www.mercadolivre.com.br/chave-de-impacto-dewen-dw-115-12-brushless-450-nm-com-2-baterias-88v-e-acessorios/p/MLB70650617?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796838892450-t8qt.webp"),
    ("secador-taiff-elegance-tourmaline-ion", "🔥 Secador de Cabelo Taiff Elegance Tourmaline Íon Preto - R$ 303,62\n\nhttps://www.mercadolivre.com.br/secador-de-cabelo-taiff-elegance-tourmaline-ion-preto/p/MLB6122464?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796838807623-8t3g.webp"),
    ("natura-homem-aromaticos-100ml", "🔥 Deo Parfum Natura Homem Aromáticos Deo Colônia 100ml - R$ 124,90\n\nhttps://www.mercadolivre.com.br/natura-homem-aromaticos-deo-colonia-100-ml/p/MLB45871745?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796838794427-0jik.webp"),
    ("racao-quatree-select-gatos-senior-101kg", "🔥 Ração Quatree Select Gatos Castrados Senior 10,1kg - R$ 166,00\n\nhttps://www.mercadolivre.com.br/racao-quatree-select-gatos-castrados-senior-101kg/p/MLB50575724?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796838161868-mh8o.webp"),
    ("suplemento-nutrimais-pele-derme-200g", "🔥 Suplemento Cachorro Cães Pele Sensível Queda de Pelos Pele e Derme Nutrimais Probióticos 200g - R$ 65,55\n\nhttps://www.mercadolivre.com.br/suplemento-cachorro-caes-pele-sensivel-queda-de-pelos-pele-e-derme-nutrimais-probioticos-200g/p/MLB80855449?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796838132361-rvgj.webp"),
    ("kaiak-sonar-natura-feminino-100ml", "🔥 Kaiak Sonar Deo Colônia Natura Feminino 100ml - R$ 96,84\n\nhttps://www.mercadolivre.com.br/kaiak-sonar-deo-colonia-natura-feminino-100-ml/p/MLB39016424?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796838120561-kt6w.webp"),
    ("gamesir-kaleid-k1-flux", "🔥 Gamesir Kaleid K1 Flux RGB Anti-drift Para PC Xbox e Steam - Preto - R$ 256,73\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/gamesir-kaleid-k1-flux-rgb-anti-drift-para-pc-xbox-e-steam-preto/p/MLB37800322?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796838020945-jpru.webp"),
    ("kit-4-short-tactel-relaxado", "🔥 Kit 4 Short Tactel Leve Moda Praia Liso Bermuda Masculina - R$ 71,99\n\nhttps://produto.mercadolivre.com.br/MLB-4166639491-kit-4-short-tactel-leve-moda-praia-liso-bermuda-masculina-_JM?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796839071130-w59r.webp"),
    ("robo-varredora-bb-shopee-lume", "🔥 Robô Varredora/Aspirador De Pó Automática 3 Em 1 Limpeza Doméstica Robótico Inteligente E Silencioso - R$ 39,99\n\nhttps://shopee.com.br/product/998300965/22199220609", "https://honestprice.com.br/img/ofertas/1796840536919-71h3.jpg"),
    ("graminha-mister-grama-kit3", "🔥 Graminha para Gatos Mister Grama Kit c/ 3 | Auxilia Digestão e Reduz Bolas de Pelo | 100% Natural - R$ 30,24\n\nhttps://shopee.com.br/product/1754996819/58256569016", "https://honestprice.com.br/img/ofertas/1796839233744-ionw.jpg"),
    ("apple-watch-ultra-3-titanio-preto", "🔥 Apple Watch Ultra 3 GPS + Cellular, Caixa em titânio preto de 49 mm com Loop milanesa em titânio preto - P - R$ 4.799,00\n-Cupom: `CASANATAL40` (40% OFF) — o valor de R$ 4.799,00 só aparece depois de aplicar o cupom no APP\n\nhttps://www.amazon.com.br/dp/B0FQHYCMSY", "https://m.media-amazon.com/images/I/61GKy1LLs9L._AC_SL1000_.jpg"),
    # Novos 09/12/2026 (busca rápida 16:04) — 40%+ OFF, preços conferidos AO VIVO: Philco PAS23 R$ 306,73 no Pix (De R$ 699,90, −56%) via curl na página Amazon (priceToPay R$ 306,73, basisPrice R$ 699,90, displayPrice R$ 339,00); Caixas Organizadoras R$ 19,99 (De R$ 49,98, −60%) e Whey X Complex R$ 114,00 no Pix (R$ 119,99 outros; cartão da busca −43%, De ~R$ 200,00) AO VIVO nas páginas Shopee; Kit 5 Tigelas R$ 27,90 (De R$ 89,90, −69% BUG, 11 em estoque) AO VIVO na página Shopee do link curto do HP (anúncio 1399985810/22294171220 — diferente do FANSDAILY R$ 35,69 achado na busca); Colar Elizabetano R$ 34,00 (faixa R$ 34,00–41,93, De R$ 59,90, −43%, 59 peças na variação Rosa-claro Ovelhas PP) AO VIVO na página Shopee. TODAS as fotos conferidas visualmente: Philco (robô preto Philco/MOP, imagem da própria página Amazon); Caixas (caixas cinza c/ tampa transparente, HP xz7w); Whey (pote XPRO ISO-X 2Kg, HP 8ghd); Tigelas (5 tigelas vidro c/ tampas pretas, imagem principal da própria página Shopee); Colar (cão e gato de colar rosa c/ ovelhas, imagem principal da própria página Shopee). Links diretos, sem tag de afiliado de terceiros. Descartados: Lavadora Panasonic F190WA (ao vivo R$ 2.647,88, sem desconto — HP R$ 1.205 não confere); Nutella 350g (sem cupom só −28,5%; CUPOMNUT10 não aparece na página Magalu e o R$ 14 não foi confirmado — fica p/ próxima); GELOU10 (vencido 08/12, Seletronic); 9 itens ML (Kit 6 Potes Seiri, Kit Body Splash Primacial, Camisa RL Preto, Colchão Umbrella, Kit Camisetas RL, Camiseta Tommy, Camiseta RL Verde, Basike, Shaker Tiffany) — ML com verificação de conta em busca e páginas de produto no navegador (login proibido), sem verificação ao vivo — ficam p/ próxima. Fotos do HP trocadas nesta rodada (não usadas): mnrt (Body Splash) = arranhador de gato; ww9g (Camiseta RL Verde) = perfume Egeo Blue. Nerd Ofertas sem post novo acima de 159133. Nenhum cupom novo nesta rodada.
    ("philco-aspirador-robo-pas23", "🔥 Philco Aspirador Robô 3 em 1 Com MOP PAS23 Preto Bivolt Anticolisão - R$ 306,73\n-à vista no Pix\n\nhttps://www.amazon.com.br/dp/B0DXFTDS8V", "https://m.media-amazon.com/images/I/510MInJ+DlL._AC_SL400_.jpg"),
    ("caixas-organizadoras-dobravel-oxford", "🔥 Caixas Organizadoras Dobrável com Tampa Transparente Multiuso Oxford Reforçado Resistente E Ecológico 47×28×20cm - R$ 19,99\n\nhttps://shopee.com.br/product/1439023419/58201851458", "https://honestprice.com.br/img/ofertas/1796842545645-xz7w.jpg"),
    ("whey-x-complex-2kg-xpro", "🔥 Whey Protein Isolado X Complex 2Kg - XPro Nutrition - R$ 114,00\n-à vista no Pix\n\nhttps://shopee.com.br/product/983753255/23691204900", "https://honestprice.com.br/img/ofertas/1796841646062-8ghd.jpg"),
    ("kit-5-tigelas-vidro-tampas-hermeticas", "🚨 BUG DE PREÇO 🔥 Kit 5 Tigelas de Vidro Redondas com Tampas Herméticas Potes Cozinha e Armazenamento - R$ 27,90\n\nhttps://shopee.com.br/product/1399985810/22294171220", "https://down-br.img.susercontent.com/file/sg-11134201-8259q-mvfb8t8qm2h0d2"),
    ("colar-elizabetano-ajustavel-macio", "🔥 Colar Elizabetano Ajustável Macio Gatos e Cães Pequenos - R$ 34,00\n\nhttps://shopee.com.br/product/1013357615/56600383127", "https://down-br.img.susercontent.com/file/br-11134207-820mb-mta7g9upyfi9b4"),
    # Novos 09/12/2026 (busca rápida 16:29) — 40%+ OFF, preços conferidos AO VIVO nos cartões da vitrine social do ML às 16:24–16:29 (página do produto pediu login — padrão aceito) + fotos conferidas visualmente: Teclado Machenike K500F-B81 branco R$ 121,41 no Pix (de R$ 379, −68%; foto do post do Nerd Ofertas 159134, conferida — teclado transparente c/ RGB e marca Machenike; a API pública do ML dá 403, sem og:image limpo); Kit 6 Potes Seiri R$ 39,90 no Pix (de R$ 74,67, −46%; foto HP conferida — 6 potes de vidro c/ tampa de bambu, "SEIRI KIT 6 POTES 200 ML"). Links diretos ML + etiqueta do Jailson. Descartados: VEMPROMELI (só 1 fonte — Nerd 159135; sem 2ª fonte confirmando o código exato); Body Splash Primacial (foto HP mnrt = arranhador de gato); Camisa RL Preto (foto HP 7ywv = colchão inflável); Kit Camisetas RL 2un (foto HP l9ye = calças pantalona femininas); Camiseta Tommy Branca (foto HP fv3a dá 404); Camiseta RL Verde (foto HP ww9g = perfume Egeo Blue); Colchão Umbrella (ao vivo R$ 119,90, 0% OFF); Shaker Tiffany 3vs (ao vivo R$ 20,99, só 25% OFF); Machenike preto (R$ 122,31 no Pix verificado, −68%, mas a foto do post é da variante branca — sem foto da preta). Nerd Ofertas sem post novo acima de 159135.
    ("teclado-machenike-k500f-b81-branco", "🔥 Teclado Gamer Mecânico Machenike Outemu White K500F-B81 Transparente RGB - R$ 121,41\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/machenike-outemu-white-k500f-b81-branco-transparente-brancotransparente-ingles-us/p/MLB62337700?matt_tool=62475151&matt_word=alvesjailson56", "https://cdn1.telesco.pe/file/EZHOVZSMC5GiZMiz-IARnDiGZiCdPNY24JObkEpCciqS-jnbK3g_HFLDXKMdcE219LBDzI9lDblCiOeHfdlRoMw8_H7Z0gca6tZ1nr4x9QYrBM0WijWWmcitS4RVN1GKbIGR_zCMlhV6RjTrWL-k36tMqzwZesORG2JCtcs9Yj1M7BuOPx4zK6R4jWOd29LqnLvij0l4a3CX7uQ_BSlNJGt_kBafbFrt1U8qhIJCwdbBAmDdLnU8Cem1LvmgdilxutjD_zK5Pf6mWdd3smXTAhR_79pueDiRSc8O_zybYWfdVrzXM4l7Az2OwlziyRMj7PpeF8uOWzKDnjBywJiulg.jpg"),
    ("kit-6-potes-seiri-vidro-bambu-200ml", "🔥 Kit 6 Potes Porta Temperos Vidro Borossilicato Hermético Tampa Bambu Organizador Cozinha 200ml Seiri - R$ 39,90\n-à vista no Pix\n\nhttps://www.mercadolivre.com.br/kit-6-potes-porta-temperos-vidro-borossilicato-hermetico-tampa-bambu-organizador-cozinha-200-ml-seiri/p/MLB47907104?matt_tool=62475151&matt_word=alvesjailson56", "https://honestprice.com.br/img/ofertas/1796842122479-zjvh.webp"),
]


# CUPONS: cada cupom é enviado UMA VEZ só. Depois que esgota, não repete.
# Só volta a mandar se o código for novo / reativado (código que ainda não foi enviado).
# Formato Wolf: 🔥 Cupom Loja + desconto OFF em R$ mínimo, Limite de R$ limite OFF: CÓDIGO + Resgate aqui link
CUPONS = [
    ("DEZESPORTE15OFF", "Cupom Shopee em Esportes e Lazer\n\n🏷️ R$ 15,00 OFF em R$ 89,00 em Vendedores nacionais\n🏷️ Cupom: `DEZESPORTE15OFF`\n\n🔗 Lista: https://s.shopee.com.br/8pnxyPmVKl\n\nResgate aqui:\nhttps://s.shopee.com.br/5q0DxVuTin\n\n🛒 Link do Carrinho:\nhttps://s.shopee.com.br/5fgnlCv73k"),
    ("DEZEMBROSH0AF", "🔥 Cupom Shopee\n\n🏷️ R$ 15 OFF em R$ 89\n\nCupom para copiar:\n`DEZEMBROSH0AF`\n\nResgate aqui\nhttps://s.shopee.com.br/8VB7MDkie5"),
    ("CASANATAL40", "🔥 Cupom Amazon\n\n🏷️ 40% OFF Casa/Natal\n\nCupom para copiar:\n`CASANATAL40`\n\nResgate aqui\nhttps://www.amazon.com.br/gp/goldbox"),
    ("ACELERA45", "🔥 Cupom Amazon\n\n🏷️ 45% OFF Presenteáveis de Natal\n\nCupom para copiar:\n`ACELERA45`\n\nResgate aqui\nhttps://www.amazon.com.br/gp/goldbox"),
    ("NATALFELIZ", "🔥 Cupom Amazon\n\n🏷️ 40% OFF em itens selecionados — somente no APP\n\nCupom para copiar:\n`NATALFELIZ`\n\nResgate aqui\nhttps://link.amazon/B0g038xl8"),
    ("SHOPEE30-299", "🔥 Cupom Shopee\n\n🏷️ R$ 30 OFF em R$ 299\n\nCupom para copiar:\n`SHOPEE30-299`\n\nResgate aqui\nhttps://shopee.com.br/"),
    ("TDP3", "🔥 Cupom AliExpress\n\n🏷️ R$ 45 OFF em R$ 350\n\nCupom para copiar:\n`TDP3`\n\nResgate aqui\nhttps://pt.aliexpress.com/"),
    ("TDP1", "🔥 Cupom AliExpress\n\n🏷️ R$ 12 OFF em R$ 95\n\nCupom para copiar:\n`TDP1`\n\nResgate aqui\nhttps://pt.aliexpress.com/"),
    # Novo 08/12/2026 (busca rápida 15:10) — confirmado hoje por 2 canais independentes, com link de resgate
    ("5YMELI", "🔥 Cupom Mercado Livre\n\n🏷️ R$ 100 OFF em R$ 999\n\nCupom para copiar:\n`5YMELI`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novos 08/12/2026 (busca rápida 15:14) — confirmados hoje por 2 fontes públicas cada, com link de resgate
    ("MELIIS", "🔥 Cupom Mercado Livre\n\n🏷️ 15% OFF acima de R$ 200 (limite R$ 60 OFF)\n\nCupom para copiar:\n`MELIIS`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("OFFPRATECHCASA", "🔥 Cupom Mercado Livre\n\n🏷️ 10% OFF acima de R$ 199 (limite R$ 150 OFF)\n\nCupom para copiar:\n`OFFPRATECHCASA`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("USMELI", "🔥 Cupom Mercado Livre\n\n🏷️ 10% OFF acima de R$ 119 (limite R$ 40 OFF)\n\nCupom para copiar:\n`USMELI`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("BUMELI", "🔥 Cupom Mercado Livre em Esportes\n\n🏷️ 10% OFF acima de R$ 999 (limite R$ 150 OFF)\n\nCupom para copiar:\n`BUMELI`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 08/12/2026 (busca rápida 15:18) — confirmado hoje por 3 fontes públicas, com link de resgate
    ("OFERTAS", "🔥 Cupom Mercado Livre\n\n🏷️ 8% OFF acima de R$ 199 (limite R$ 100 OFF)\n\nCupom para copiar:\n`OFERTAS`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("3U4M0MU1T0", "Cupom Shopee em Selecionados\n\n🏷️ R$ 20,00 OFF em R$ 60,00\n🏷️ Cupom: `3U4M0MU1T0`\n\nResgate aqui:\nhttps://s.shopee.com.br/70AlZWfj1A\n\n🛒 Link do Carrinho:\nhttps://s.shopee.com.br/7KnbyAmn8b"),
    ("GOOGLE10", "Cupom Shopee em Gift Card Google Play\n\n🏷️ 10% OFF em R$ 100,00\n🏷️ Cupom: `GOOGLE10`\n\nResgate aqui:\nhttps://s.shopee.com.br/70AlZWfj1A"),
    ("MELIUM", "Cupom Mercado Livre em Selecionados\n\n🏷️ 15% OFF em R$ 159,00, limite R$ 30,00 OFF\n🏷️ Cupom: `MELIUM`\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("ETMELI", "Cupom Mercado Livre em Selecionados\n\n🏷️ 15% OFF em R$ 299,00, limite R$ 80,00 OFF\n🏷️ Cupom: `ETMELI`\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    # Novos 08/12/2026 (busca rápida 15:22) — AliExpress Temporada de Presentes 07/12–13/12, confirmados hoje por chinacuponsbr (15:08) e Seletronic (TDP2/4/5)
    ("TDP2", "🔥 Cupom AliExpress\n\n🏷️ R$ 25 OFF em R$ 200\n\nCupom para copiar:\n`TDP2`\n\nResgate aqui\nhttps://pt.aliexpress.com/"),
    ("TDP4", "🔥 Cupom AliExpress\n\n🏷️ R$ 95 OFF em R$ 750\n\nCupom para copiar:\n`TDP4`\n\nResgate aqui\nhttps://pt.aliexpress.com/"),
    ("TDP5", "🔥 Cupom AliExpress\n\n🏷️ R$ 180 OFF em R$ 1420\n\nCupom para copiar:\n`TDP5`\n\nResgate aqui\nhttps://pt.aliexpress.com/"),
    ("TDP6", "🔥 Cupom AliExpress\n\n🏷️ R$ 260 OFF em R$ 2100\n\nCupom para copiar:\n`TDP6`\n\nResgate aqui\nhttps://pt.aliexpress.com/"),
    ("TDP7", "🔥 Cupom AliExpress\n\n🏷️ R$ 340 OFF em R$ 2780\n\nCupom para copiar:\n`TDP7`\n\nResgate aqui\nhttps://pt.aliexpress.com/"),
    # Novos 08/12/2026 (busca rápida 15:40) — confirmados hoje por 2 fontes públicas cada, com link de resgate
    ("PRECOESPECIAL", "🔥 Cupom Mercado Livre\n\n🏷️ 30% OFF em compras acima de R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`PRECOESPECIAL`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("OFERTAEXCLUSIVAML", "🔥 Cupom Mercado Livre\n\n🏷️ 25% OFF em compras (limite R$ 500 OFF)\n\nCupom para copiar:\n`OFERTAEXCLUSIVAML`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novos 08/12/2026 (busca rápida 15:40) — confirmados hoje pelo Tecnoblog (atualizado 08/12 às 13:04), resgate na página oficial de cupons do ML
    ("OFFPRAVC30", "🔥 Cupom Mercado Livre\n\n🏷️ 30% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`OFFPRAVC30`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("LEVEAGORA", "🔥 Cupom Mercado Livre\n\n🏷️ 25% OFF em R$ 29,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`LEVEAGORA`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 08/12/2026 (busca rápida 15:43) — confirmado hoje pelo Tecnoblog (atualizado 08/12) e Seletronic (válido até 28/12/2026)
    ("PEGAESSA30", "🔥 Cupom Mercado Livre\n\n🏷️ 30% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`PEGAESSA30`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novos 08/12/2026 (busca rápida 15:47) — confirmados hoje por 2 fontes públicas cada (Tecnoblog atualizado 08/12 às 13:04 + Seletronic), resgate na página oficial de cupons do ML
    ("DESCONTODOML22", "🔥 Cupom Mercado Livre\n\n🏷️ 22% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`DESCONTODOML22`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("SOECONOMIA25", "🔥 Cupom Mercado Livre\n\n🏷️ 25% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`SOECONOMIA25`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("APROVEITA22", "🔥 Cupom Mercado Livre\n\n🏷️ 22% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`APROVEITA22`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novos 08/12/2026 (busca rápida 15:53) — confirmados hoje por 2 fontes públicas cada (Tecnoblog atualizado 08/12 às 13:04 + Seletronic/YouTube), resgate na página oficial de cupons do ML
    ("ECONOMIZEI22", "🔥 Cupom Mercado Livre\n\n🏷️ 22% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`ECONOMIZEI22`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("MELIVIP18", "🔥 Cupom Mercado Livre\n\n🏷️ 18% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`MELIVIP18`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("CUPOMRELAMPAGO", "🔥 Cupom Mercado Livre\n\n🏷️ 30% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`CUPOMRELAMPAGO`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novos 08/12/2026 (busca rápida 16:04) — confirmados hoje por 2 fontes públicas cada (Tecnoblog atualizado 08/12 às 13:04 + TudoCelular/Bluesky), resgate na página oficial de cupons do ML
    ("SAMSUNG10OFF", "🔥 Cupom Mercado Livre\n\n🏷️ 10% OFF em R$ 900,00 (limite R$ 200 OFF)\n\nCupom para copiar:\n`SAMSUNG10OFF`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # REATIVADO 08/12/2026 20:55 — "voltou" (outro grupo + Bluesky hoje): cupom reativado pode mandar de novo (regra do dono). Mesma SAMSUNG10OFF, agora com limite R$ 533 OFF. Novo id p/ reenviar. Link do outro grupo NÃO postado (era de outro afiliado, matt atilahc) — usa a página de cupons limpa.
    ("samsung10off-copiavel", "🔁 Voltou! Cupom Mercado Livre em Selecionados\n\n🏷️ 10% OFF em R$ 900,00 (limite R$ 533,00 OFF)\n🏷️ Cupom: `SAMSUNG10OFF`\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("15OFFWATCH", "🔥 Cupom Mercado Livre\n\n🏷️ 15% OFF em R$ 1.000,00 (limite R$ 210 OFF)\n\nCupom para copiar:\n`15OFFWATCH`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 08/12/2026 (busca rápida 16:13) — cupom novo de hoje no Nerd Ofertas (16:06); 50% OFF confirmado por 5 pares de preço KaBuM (R$ 145,49→72 / R$ 204,50→102 / R$ 212,97→106 / R$ 190,20→95 / R$ 316,11→158), sem mínimo informado
    ("JOGONAMAO", "🔥 Cupom KaBuM!\n\n🏷️ 50% OFF em jogos selecionados\n\nCupom para copiar:\n`JOGONAMAO`\n\nResgate aqui\nhttps://www.kabum.com.br/"),
    # Novo 08/12/2026 (busca rápida 16:25) — cupom novo no bot, verificado ativo hoje na página oficial da Magalu (botão "R$ 200 OFF — LU200" na página da Lavadora Midea, lido no navegador às 16:25) e no post do Nerd Ofertas de hoje; a conta confere: R$ 1.799 − R$ 200 = R$ 1.599, o preço anunciado no post
    ("LU200", "🔥 Cupom Magalu\n\n🏷️ R$ 200 OFF em ofertas selecionadas\n\nCupom para copiar:\n`LU200`\n\nResgate aqui\nhttps://www.magazineluiza.com.br/"),
    # Novos 08/12/2026 (busca rápida 16:28) — INFLU trio: Tecnoblog atualizado hoje 12:52 + Nerd Ofertas 16:28 + Bluesky 07/12 (reativados p/ Natal); MELIIY: 2 fontes Bluesky de hoje
    ("INFLU100", "🔥 Cupom Magalu\n\n🏷️ R$ 100 OFF em R$ 1.000\n\nCupom para copiar:\n`INFLU100`\n\nResgate aqui\nhttps://www.magazineluiza.com.br/"),
    ("INFLU200", "🔥 Cupom Magalu\n\n🏷️ R$ 200 OFF em R$ 2.000\n\nCupom para copiar:\n`INFLU200`\n\nResgate aqui\nhttps://www.magazineluiza.com.br/"),
    ("INFLU300", "🔥 Cupom Magalu\n\n🏷️ R$ 300 OFF em R$ 3.000\n\nCupom para copiar:\n`INFLU300`\n\nResgate aqui\nhttps://www.magazineluiza.com.br/"),
    # Novos 08/12/2026 (busca rápida 18:09) — cupons novos no Nerd Ofertas (18:07) e confirmados hoje por 2ª fonte pública (ofertasclt no Bluesky, 21:07 UTC); válidos em vendedores terceiros no app Magalu
    ("PAYDAY100OFF", "🔥 Cupom Magalu\n\n🏷️ R$ 100 OFF em R$ 1.200 (vendedores terceiros)\n\nCupom para copiar:\n`PAYDAY100OFF`\n\nResgate aqui\nhttps://www.magazineluiza.com.br/"),
    ("PAYDAY200", "🔥 Cupom Magalu\n\n🏷️ R$ 200 OFF em R$ 2.200 (vendedores terceiros)\n\nCupom para copiar:\n`PAYDAY200`\n\nResgate aqui\nhttps://www.magazineluiza.com.br/"),
    ("300PAYDAY", "🔥 Cupom Magalu\n\n🏷️ R$ 300 OFF em R$ 3.200 (vendedores terceiros)\n\nCupom para copiar:\n`300PAYDAY`\n\nResgate aqui\nhttps://www.magazineluiza.com.br/"),
    ("MELIIY", "🔥 Cupom Mercado Livre\n\n🏷️ 15% OFF em R$ 200 (limite R$ 80 OFF)\n\nCupom para copiar:\n`MELIIY`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 08/12/2026 (busca rápida 16:41) — cupom novo no Nerd Ofertas (16:03); 20% OFF confirmado AO VIVO na página KaBuM do robô K800 às 16:35 (válido 08/12–11/12, 100 unidades); R$ 749,99 × 0,8 = R$ 599,99 confere com o anunciado
    ("LASTCHANCE", "🔥 Cupom KaBuM!\n\n🏷️ 20% OFF em selecionados\n\nCupom para copiar:\n`LASTCHANCE`\n\nResgate aqui\nhttps://www.kabum.com.br/"),
    # Novos 08/12/2026 (busca rápida 16:54) — confirmados hoje por 2 fontes públicas cada (Tecnoblog atualizado 08/12 às 13:04 + Bluesky iPhoneDicas hoje), resgate na página oficial de cupons do ML
    ("MAISOFERTAS20", "🔥 Cupom Mercado Livre\n\n🏷️ 20% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`MAISOFERTAS20`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("ECONOMIACOMMELI", "🔥 Cupom Mercado Livre\n\n🏷️ 25% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`ECONOMIACOMMELI`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("OFERTANACOMPRA", "🔥 Cupom Mercado Livre\n\n🏷️ 30% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`OFERTANACOMPRA`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 08/12/2026 (busca rápida 17:07) — cupom novo no Nerd Ofertas (19:49 UTC); confirmado hoje por 4 contas independentes no Bluesky (promosincriveis, ofertasclt, chinacuponsbr, tomniemand)
    ("CLASSICO50", "Cupom Shopee em Selecionados\n\n🏷️ R$ 50,00 OFF em R$ 249,00\n🏷️ Cupom: `CLASSICO50`\n\nResgate aqui:\nhttps://s.shopee.com.br/70AlZWfj1A\n\n🛒 Link do Carrinho:\nhttps://s.shopee.com.br/7KnbyAmn8b"),
    # Novos 08/12/2026 (busca rápida 18:20) — confirmados hoje por 2 fontes públicas cada: SUPER15NATAL (Tecnoblog atualizado 17:44 + Bluesky tonhaopromo); SEUNATAL (Nerd Ofertas 12:00 + Bluesky baixoupreco/promosnafaixa, 40% OFF só no APP); MEGADESCONTO (Nerd Ofertas 18:17 + Bluesky esquerdabrasileira, 18% OFF limite R$ 500)
    ("SUPER15NATAL", "🔥 Cupom Mercado Livre\n\n🏷️ 15% OFF em R$ 199,00 (limite R$ 40 OFF)\n\nCupom para copiar:\n`SUPER15NATAL`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("SEUNATAL", "🔥 Cupom Amazon\n\n🏷️ 40% OFF em itens selecionados — somente no APP\n\nCupom para copiar:\n`SEUNATAL`\n\nResgate aqui\nhttps://www.amazon.com.br/gp/goldbox"),
    ("MEGADESCONTO", "🔥 Cupom Mercado Livre\n\n🏷️ 18% OFF (limite R$ 500 OFF)\n\nCupom para copiar:\n`MEGADESCONTO`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Reativado 12.12 — 08/12/2026, pedido do dono: anunciado para usar às 00h, entra antes de sair. Código MELIXY já enviado antes; novo id para a reativação do 12.12. Sem link de terceiro: resgate é no app.
    ("melixy-1212", "Cupom Mercado Livre 12.12\n\n🏷️ R$ 40,00 OFF em compras acima de R$ 199,00\n🏷️ Cupom: `MELIXY`\n\nResgate agora para usar à meia-noite.\nDisponível no app, na seção \"Cupons do 12.12\".\n\nResgate no app:\n1️⃣ Abra o app do Mercado Livre\n2️⃣ Clique em \"Mais\" no rodapé\n3️⃣ Depois \"Cupons do 12.12\"\n4️⃣ Resgate o cupom"),
    # REATIVADO 08/12/2026 20:55 — dono ordenou mandar de novo: cupom reativado pode mandar de novo (regra dele). Mesmo MELIXY R$ 40 OFF, anunciado de novo como "Próximo Cupom" (Nerd post 159042), resgate até 23h59 p/ usar após a meia-noite. Novo id p/ reenviar sem repetir o id antigo.
    ("melixy-1212-copiavel", "Cupom Mercado Livre 12.12\n\n🏷️ R$ 40,00 OFF em compras acima de R$ 199,00\n🏷️ Cupom: `MELIXY`\n\nResgate agora para usar após a meia-noite. Resgate válido até 23h59 de hoje.\nDisponível no app, na seção \"Cupons do 12.12\".\n\nResgate no app:\n1️⃣ Abra o app do Mercado Livre\n2️⃣ Clique em \"Mais\" no rodapé\n3️⃣ Depois \"Cupons do 12.12\"\n4️⃣ Resgate o cupom"),
    # Novo 08/12/2026 (busca rápida 19:11) — confirmado hoje: Honest Price lista VIDASAUDAVEL (10% OFF acima de R$ 129) e a oferta do Whey Growth 750g com ele foi conferida hoje (R$ 152, de R$ 279); vários posts no Bluesky hoje/ontem usando o código
    ("VIDASAUDAVEL", "🔥 Cupom Mercado Livre\n\n🏷️ 10% OFF acima de R$ 129,00\n\nCupom para copiar:\n`VIDASAUDAVEL`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 08/12/2026 (busca rápida 19:29) — confirmado hoje por várias fontes públicas: promosincriveis 07/12 (8% OFF acima de R$ 129, limite R$ 30) + posts de hoje usando o código (farejanuno, technoprecinho, bigofertasdanet, nerdsmix, promosbysuh); usado na oferta Vitrex conferida hoje no Honest Price
    ("CANTONOVO", "🔥 Cupom Mercado Livre\n\n🏷️ 8% OFF acima de R$ 129,00 (limite R$ 30,00 OFF)\n\nCupom para copiar:\n`CANTONOVO`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 08/12/2026 (busca rápida 19:29) — cupom novo no Nerd Ofertas hoje às 19:18 (50% OFF em selecionados vendidos e entregues pela Amazon, lista link.amazon/B09tjLPaw); confirmado por posts de 07/12 (promosnafaixa, omelhornasuacasa) usando o mesmo código nos mesmos produtos (Vonder R$ 51,05, vonixx REVOX R$ 17,16) — hoje o Vonder aparece a R$ 47,44, preço atualizado com o cupom
    ("APROVEITA50", "🔥 Cupom Amazon\n\n🏷️ 50% OFF em itens selecionados vendidos e entregues pela Amazon\n\nCupom para copiar:\n`APROVEITA50`\n\nResgate aqui\nhttps://link.amazon/B09tjLPaw"),
    # Novo 08/12/2026 (busca rápida 20:47) — cupom novo, confirmado hoje por 3 fontes públicas (promosdopolvo 18:13, aplicativosandroid conferido 18:01, Pelando; TudoCelular 02/12 e 29/11); 15% OFF em eletrônicos, exclusivo Prime, resgate na página do produto. Tom Niemand hoje cita PRIMEELETRO para o mesmo desconto no P20i — só 1 fonte, não adicionado.
    ("15OFFELETRO", "🔥 Cupom Amazon\n\n🏷️ 15% OFF em eletrônicos — exclusivo Prime\n\nCupom para copiar:\n`15OFFELETRO`\n\nResgate na página do produto:\nhttps://www.amazon.com.br/dp/B0BTYCRJSS"),
    # Novos 08/12/2026 (busca rápida 21:24) — AliExpress Temporada de Presentes 07/12–13/12, confirmados hoje por chinacuponsbr (lista TDP1–TDP9 + uso do TDP9 hoje às 20:07) e Ignição Total (09:19); válidos até 13/12/2026 (Seletronic, mesma campanha)
    ("TDP8", "🔥 Cupom AliExpress\n\n🏷️ R$ 470 OFF em R$ 3800\n\nCupom para copiar:\n`TDP8`\n\nResgate aqui\nhttps://pt.aliexpress.com/"),
    ("TDP9", "🔥 Cupom AliExpress\n\n🏷️ R$ 560 OFF em R$ 4500\n\nCupom para copiar:\n`TDP9`\n\nResgate aqui\nhttps://pt.aliexpress.com/"),
    # Novo 08/12/2026 (busca rápida 21:28) — 30% OFF, min R$ 1, limite R$ 500; confirmado hoje por 2 fontes públicas (Tecnoblog atualizado 08/12 às 17:44 + iPhoneDicas Bluesky hoje, "CUPONS LIBERADOS"). ATENÇÃO: a página da Seletronic diz "Válido até 04/12/2026" — conflito com as 2 fontes de hoje; se o cupom não funcionar, remover na próxima rodada.
    ("PEGUEISEU30", "🔥 Cupom Mercado Livre\n\n🏷️ 30% OFF em R$ 1,00 (limite R$ 500 OFF)\n\nCupom para copiar:\n`PEGUEISEU30`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 08/12/2026 (busca rápida 21:41) — 18% OFF, limite R$ 500, válido até 12/12/2026 (Seletronic); usado hoje às 21:23 no Honest Price (Pote Porta Ração). Código novo no bot (não confundir com MELIVIP18, que já estava).
    ("MELIOFF18", "🔥 Cupom Mercado Livre\n\n🏷️ 18% OFF (limite R$ 500 OFF)\n\nCupom para copiar:\n`MELIOFF18`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 08/12/2026 (busca rápida 21:58) — 15% OFF confirmado hoje por 4 fontes públicas (Promotec Games 00:05 e 07/12, Jogo Barato 19:48, Caramelo, Big Ofertas); vale no jogo Marvel's Wolverine PS5 (R$ 267,90 → R$ 227,71) e no console PS5 Edição Digital Marvel's Wolverine (R$ 4.949,90). Sem mínimo informado.
    ("15MARVEL", "🔥 Cupom Amazon\n\n🏷️ 15% OFF em produtos Marvel's Wolverine selecionados\n\nCupom para copiar:\n`15MARVEL`\n\nResgate aqui\nhttps://link.amazon/B0a9EheSg"),
    # Novo 08/12/2026 (busca rápida 22:50) — 30% OFF em selecionados, mínimo R$ 29, limite R$ 500 OFF; confirmado hoje por 2 fontes públicas (Cuponomia, "verificado hoje" + Instagram @econocupom 06/12, "Cupom de desconto ativo"); o preço R$ 41,00 do Kit de Pesca com ele NÃO confere (66,90 × 0,7 = R$ 46,83), por isso o kit entra sem linha de cupom. Se não funcionar, remover na próxima rodada.
    ("TOPACHADO", "🔥 Cupom Mercado Livre\n\n🏷️ 30% OFF em produtos selecionados (mínimo R$ 29,00, limite R$ 500,00 OFF)\n\nCupom para copiar:\n`TOPACHADO`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 09/12/2026 (busca rápida 00:10) — código novo do 12.12, anunciado pelo Nerd Ofertas à 00:00 de hoje (post 159064): R$ 40 OFF em R$ 199, código MELI81. A promoção "R$ 40 OFF em R$ 199, resgate agora e use à meia-noite" para 09/12 é confirmada hoje por várias fontes públicas independentes (Baixou Preço: uso válido 09/12 00h; Suricate, omelhornasuacasa, fucandopromos). Resgate no app, seção "Cupons do 12.12" — mesmo padrão do MELIXY, pedido pelo dono. Link de terceiro (mercadolivre.com/sec/1gt4QNF) NÃO postado.
    ("MELI81", "🔥 Cupom Mercado Livre 12.12\n\n🏷️ R$ 40,00 OFF em compras acima de R$ 199,00\n🏷️ Cupom: `MELI81`\n\nVálido para uso a partir da meia-noite de hoje (09/12). Resgate no app, na seção \"Cupons do 12.12\".\n\nResgate no app:\n1️⃣ Abra o app do Mercado Livre\n2️⃣ Clique em \"Mais\" no rodapé\n3️⃣ Depois \"Cupons do 12.12\"\n4️⃣ Resgate o cupom"),
    # Novo 09/12/2026 (busca rápida 00:42) — cupom novo no bot; 20% OFF confirmado hoje por 2 fontes explícitas (Oficina da Net e LucianaViuIsso) + Tecnoblog lista o código (só no app) + a conta confere (Moto G86: base ~R$ 2.011,60 × 0,8 = R$ 1.609,28); promosincriveis dizia 10% (minoria, sem conta que confira). Usado hoje em posts do CahPromos (09/12 01:47/01:49 UTC). Código digitado na finalização da compra, somente no APP.
    ("ELETRONATAL", "🔥 Cupom Amazon\n\n🏷️ 20% OFF em Eletrônicos e Eletrodomésticos — somente no APP\n\nCupom para copiar:\n`ELETRONATAL`\n\nDigite o código na finalização da compra, somente no APP.\n\nResgate aqui\nhttps://www.amazon.com.br/gp/goldbox"),
    # Novo 09/12/2026 (busca rápida 01:44) — 10% OFF em livros da Editora Arqueiro; confirmado hoje por 3 fontes públicas (Oferta D'Livros 09/12 00:00 UTC, Lilianverso 07/12 e 08/12, Expedito Paz 08/12); por tempo limitado, sem mínimo informado. Link da seleção link.amazon/B07FZJe12.
    ("ARQ10OFF", "🔥 Cupom Amazon\n\n🏷️ 10% OFF em livros da Editora Arqueiro\n\nCupom para copiar:\n`ARQ10OFF`\n\nResgate aqui\nhttps://link.amazon/B07FZJe12"),
    # Novos 09/12/2026 (busca rápida manual, a pedido do dono) — cupons ML verificados hoje por 2+ fontes públicas (Nerd Ofertas posts 159083/159087/159104 + Bluesky/Threads/Instagram/Seletronic): MELI03 e M9MELI válidos até 09/12 (Seletronic); AQUITEMPROMO vence 09/12; MOMENTOPROMO válido até 31/12. Link de resgate = página limpa de cupons do ML (nunca link de outro afiliado).
    ("MELI03", "🔥 Cupom Mercado Livre\n\n🏷️ R$ 20,00 OFF em compras acima de R$ 119,00\n🏷️ Cupom: `MELI03`\n\nVálido só hoje (09/12). Resgate no app ou no site.\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("MELIVC", "🔥 Cupom Mercado Livre\n\n🏷️ R$ 50,00 OFF em compras acima de R$ 399,00\n🏷️ Cupom: `MELIVC`\n\nResgate no app ou no site.\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("M9MELI", "🔥 Cupom Mercado Livre\n\n🏷️ R$ 120,00 OFF em compras acima de R$ 999,00\n🏷️ Cupom: `M9MELI`\n\nVálido só hoje (09/12). Resgate no app ou no site.\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("DESCONTODEHOJE", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 25% OFF, limite R$ 500,00 OFF\n🏷️ Cupom: `DESCONTODEHOJE`\n\nVálido na lista de selecionados. Resgate no app.\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("MELIVALEMAIS", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 35% OFF acima de R$ 1,00, limite R$ 500,00 OFF\n🏷️ Cupom: `MELIVALEMAIS`\n\nSomente no APP. Resgate na lista de selecionados.\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("CUPOMCOMDESCONTO", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 30% OFF acima de R$ 1,00, limite R$ 500,00 OFF\n🏷️ Cupom: `CUPOMCOMDESCONTO`\n\nSomente no APP. Resgate na lista de selecionados.\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("ECONOMIANOML", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 30% OFF, limite R$ 500,00 OFF\n🏷️ Cupom: `ECONOMIANOML`\n\nResgate na lista de selecionados.\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("CUPOMDEOURO", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 30% OFF, limite R$ 500,00 OFF\n🏷️ Cupom: `CUPOMDEOURO`\n\nResgate na lista de selecionados.\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("AQUITEMPROMO", "🔥 Cupom Mercado Livre\n\n🏷️ 10% OFF acima de R$ 199,00, limite R$ 150,00 OFF\n🏷️ Cupom: `AQUITEMPROMO`\n\nSomente no APP. Válido só hoje (09/12).\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    ("MOMENTOPROMO", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 30% OFF sem compra mínima, limite R$ 500,00 OFF\n🏷️ Cupom: `MOMENTOPROMO`\n\nVálido até 31/12/2026.\n\nResgate aqui:\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 09/12/2026 (busca rápida 11:37) — COLECIONAR20: 20% OFF em colecionáveis selecionados (Pokémon TCG) na Amazon, válido até 25/12/2026; confirmado hoje por 2 fontes públicas independentes (Oferta D'Livros, 2 posts hoje + Project N, artigo de hoje). Sem mínimo informado. Seleção: link.amazon/B0bzj4dFY.
    ("COLECIONAR20", "🔥 Cupom Amazon em Colecionáveis\n\n🏷️ 20% OFF em colecionáveis selecionados (Pokémon TCG)\n\nCupom para copiar:\n`COLECIONAR20`\n\nVálido até 25/12/2026.\n\nResgate aqui\nhttps://link.amazon/B0bzj4dFY"),
    # REATIVADO 09/12/2026 — Nerd Ofertas "Voltando!" às 12:02 + promosincriveis Bluesky hoje (11:52 e 12:23 UTC) usando o cupom em posts de produtos: cupom reativado pode mandar de novo (regra do dono). Novo id p/ reenviar sem repetir o id antigo.
    ("3u4m0mu1t0-reativado", "🔁 Voltou! Cupom Shopee em Selecionados\n\n🏷️ R$ 20,00 OFF em R$ 60,00\n🏷️ Cupom: `3U4M0MU1T0`\n\nResgate aqui:\nhttps://s.shopee.com.br/70AlZWfj1A\n\n🛒 Link do Carrinho:\nhttps://s.shopee.com.br/7KnbyAmn8b"),
    # Novo 09/12/2026 (busca rápida 12:33) — MELIM1: Nerd Ofertas post 159116 hoje (12:00) + Honest Price hoje (item Roku, 12:11). 20% OFF acima de R$ 119, limite R$ 40 OFF. O link curto do Nerd (meli.la/1iG7jRY) resolve p/ vitrine social do Nerd (outro afiliado) — NÃO postado; resgate na página limpa de cupons do ML.
    ("MELIM1", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 20% OFF acima de R$ 119,00, limite R$ 40,00 OFF\n\nCupom para copiar:\n`MELIM1`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 09/12/2026 (busca rápida 12:56) — 15% OFF acima de R$ 89, limite R$ 40 OFF; confirmado hoje por 2 fontes públicas (Nerd Ofertas post 159121 às 13:00 + Baixou Preço Bluesky às 13:02, mesmos termos exatos). Link curto do Nerd (meli.la/2RvsK26, outro afiliado) NÃO postado — resgate na página limpa de cupons do ML.
    ("MELIFY", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 15% OFF acima de R$ 89,00 (limite R$ 40,00 OFF)\n\nCupom para copiar:\n`MELIFY`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 09/12/2026 (busca rápida 13:20) — R$ 10 OFF em R$ 40; confirmado hoje por 2 fontes públicas (Nerd Ofertas post 159117 às 12:00 + promosincriveis Bluesky 12:05 + chinacuponsbr). Resgate/carrinho = links genéricos Shopee já usados por outros cupons do bot (70AlZWfj1A / 7KnbyAmn8b).
    ("J4T3VI", "🔥 Cupom Shopee\n\n🏷️ R$ 10,00 OFF em R$ 40,00\n\nCupom para copiar:\n`J4T3VI`\n\nResgate aqui\nhttps://s.shopee.com.br/70AlZWfj1A\n\n🛒 Link do Carrinho:\nhttps://s.shopee.com.br/7KnbyAmn8b"),
    # Novo 09/12/2026 (busca rápida 13:34) — 8% OFF acima de R$ 199, limite R$ 100, válido somente hoje (09/12); confirmado hoje por 4 fontes públicas (promosincriveis Bluesky 13:08 UTC, YouTube "Cupons secretos liberados hoje no Mercado Livre", pegaessapromo Bluesky, ailalunna Bluesky 12:06 UTC). Resgate na página limpa de cupons do ML.
    ("AQUINOMELI", "🔥 Cupom Mercado Livre\n\n🏷️ 8% OFF acima de R$ 199,00 (limite R$ 100,00 OFF)\n\nCupom para copiar:\n`AQUINOMELI`\n\nVálido somente hoje (09/12).\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novo 09/12/2026 (busca rápida 14:08) — 15% OFF acima de R$ 19, limite R$ 15 OFF, ML em Selecionados; confirmado hoje por 3 fontes públicas (Nerd Ofertas post 159125 às 13:53 + promosincriveis Bluesky 17:00 UTC + lamorimpromos Bluesky, mesmos termos). Validade não informada em nenhuma fonte. Link curto do Nerd (meli.la/1R1JgdM, outro afiliado) NÃO postado — resgate na página limpa de cupons do ML.
    ("FAVORITO15", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 15% OFF acima de R$ 19,00 (limite R$ 15,00 OFF)\n\nCupom para copiar:\n`FAVORITO15`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("VESTIDOSMELI", "🔥 Cupom Mercado Livre em Vestidos\n\n🏷️ 15% OFF acima de R$ 59,00 (limite R$ 15,00 OFF)\n\nCupom para copiar:\n`VESTIDOSMELI`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    # Novos 09/12/2026 (busca rápida 15:33) — MELIYR: Nerd Ofertas post 159128 + Seletronic (válido até 09/12, Moda, limite R$ 20) + promosincriveis Bluesky 18:16 UTC (mesmos termos). MELI1P: Nerd 159128 + crowmantech Bluesky (15% OFF acima de R$ 129, limite R$ 80). TOYSPLUS10: Nerd post 159123 + omelhornasuacasa Bluesky (10% OFF acima de R$ 79, limite R$ 100). Resgate na página limpa de cupons do ML (links meli.la de outro afiliado NÃO postados).
    ("MELIYR", "🔥 Cupom Mercado Livre em Moda\n\n🏷️ 15% OFF acima de R$ 89,00 (limite R$ 20,00 OFF)\n\nCupom para copiar:\n`MELIYR`\n\nVálido só hoje (09/12).\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("MELI1P", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 15% OFF acima de R$ 129,00 (limite R$ 80,00 OFF)\n\nCupom para copiar:\n`MELI1P`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
    ("TOYSPLUS10", "🔥 Cupom Mercado Livre em Selecionados\n\n🏷️ 10% OFF acima de R$ 79,00 (limite R$ 100,00 OFF)\n\nCupom para copiar:\n`TOYSPLUS10`\n\nResgate aqui\nhttps://www.mercadolivre.com.br/cupons"),
]


# Compatibilidade: OFERTAS_MODELO agora é só produtos + cupons ainda não enviados
# (produto pode ter 3º elemento = foto; por isso o acesso é por índice, não por desempacotamento)
OFERTAS_MODELO = [item[1] for item in PRODUTOS] + [texto for _, texto in CUPONS]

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

# Foto da plataforma para cada cupom: logo da loja, via Clearbit
FOTOS_LOJA = {
    "Shopee": "https://commons.wikimedia.org/wiki/Special:FilePath/Shopee.svg?width=512",
    "Mercado Livre": "https://commons.wikimedia.org/wiki/Special:FilePath/MercadoLibre%20logo.PNG?width=512",
    "Amazon": "https://commons.wikimedia.org/wiki/Special:FilePath/Amazon_logo.svg?width=512",
    "AliExpress": "https://commons.wikimedia.org/wiki/Special:FilePath/Aliexpress_logo.svg?width=512",
    "Magalu": "https://commons.wikimedia.org/wiki/Special:FilePath/Magalu%20(2019).svg?width=512",
}

def loja_do_cupom(texto):
    for loja in FOTOS_LOJA:
        if loja in texto:
            return loja
    return None

def proximo_aviso(idx_produto):
    """Retorna (texto, novo_idx, codigo_cupom_ou_None, pid_produto_ou_None, foto_produto_ou_None) ou (None, idx, None, None, None) se tudo já foi enviado.
    NADA repete: produto e cupom, uma vez só.
    Ordem do MAIS NOVO para o mais antigo: o cupom/produto novo sai na velocidade da luz, sem esperar a fila. NÃO mudar esta ordem.
    FOTO DO PRODUTO: o produto pode ter um 3º elemento com a URL da foto (og:image da página, capturada quando o produto foi adicionado). O bot NÃO busca a foto na hora de enviar: a página do ML barra o servidor com captcha/login e a API pública dá 403 — por isso a foto tem que vir gravada no item."""
    for codigo, texto in reversed(CUPONS):
        if not cupom_ja_enviado(codigo):
            return texto, idx_produto, codigo, None, None
    for item in reversed(PRODUTOS):
        pid, texto = item[0], item[1]
        foto = item[2] if len(item) > 2 else None
        if not produto_ja_enviado(pid):
            return texto, idx_produto, None, pid, foto
    return None, idx_produto, None, None, None

def texto_aviso_automatico(idx):
    return PRODUTOS[idx % len(PRODUTOS)][1]

ML_TAG = "matt_tool=62475151&matt_word=alvesjailson56"

def corrigir_link_ml(texto):
    """AUTOCORREÇÃO na hora do envio: todo link do Mercado Livre num aviso de
    produto tem que sair com a etiqueta de afiliado do Jailson. Se o link não
    tem a etiqueta, ou tem a de outro afiliado, corrige sozinho — sem depender
    de quem cadastrou o produto. NÃO remover: o dono quer o app se corrigindo
    sozinho quando acontecer um erro."""
    def fix_url(m):
        url = m.group(0)
        if "mercadolivre.com.br" not in url:
            return url
        url = re.sub(r"([?&])matt_tool=[^&\s]*", r"\1", url)
        url = re.sub(r"([?&])matt_word=[^&\s]*", r"\1", url)
        url = re.sub(r"[?&]+$", "", url)
        if "?" not in url and "&" in url:
            url = url.replace("&", "?", 1)
        sep = "&" if "?" in url else "?"
        return url + sep + ML_TAG
    return re.sub(r"https?://\S+", fix_url, texto)

def auto_poster(tg):
    """Thread que manda avisos automáticos no formato Wolf Ofertas, 24h.
    Primeiro aviso 5 segundos depois de ligar, depois 1x a cada 10 segundos, em rodízio.
    NÃO mudar este intervalo: o dono pediu entrega rápida (outros grupos mandam vários cupons de uma vez)."""
    print("Avisos automáticos ligados: primeiro em 5s, depois a cada 10s", flush=True)
    time.sleep(5)
    idx = 0
    while True:
        try:
            inscritos = listar_inscritos()
            if inscritos:
                texto, idx, codigo_cupom, pid_produto, foto_produto = proximo_aviso(idx)
                if texto is None:
                    print("Tudo já enviado uma vez só: aguardando novos produtos/cupons, sem repetir", flush=True)
                    time.sleep(10)
                    continue
                if codigo_cupom:
                    marcar_cupom_enviado(codigo_cupom)
                    print(f"Cupom enviado uma vez só: {codigo_cupom} - não vai repetir", flush=True)
                if pid_produto:
                    # Autocorreção na hora do envio: garante a etiqueta de afiliado do Jailson no link ML.
                    texto = corrigir_link_ml(texto)
                    marcar_produto_enviado(pid_produto)
                    print(f"Produto enviado uma vez só: {pid_produto} - não vai repetir", flush=True)
                for user_id in inscritos:
                    try:
                        loja = loja_do_cupom(texto) if codigo_cupom else None
                        if loja:
                            try:
                                ok = tg.send_photo(user_id, FOTOS_LOJA[loja], texto)
                            except Exception:
                                ok = tg.send(user_id, texto)
                        elif foto_produto:
                            # Foto do produto junto com o aviso, como o Nerd Ofertas faz.
                            # Se a foto falhar, cai para o texto com a prévia do link.
                            try:
                                ok = tg.send_photo(user_id, foto_produto, texto)
                            except Exception:
                                ok = tg.send(user_id, texto)
                        else:
                            ok = tg.send(user_id, texto)
                        print(f"Aviso automático enviado para {user_id}: ok={ok}", flush=True)
                    except Exception as e:
                        print(f"Erro ao enviar aviso automático para {user_id}: {e}", flush=True)
            else:
                print("Avisos automáticos: ninguém inscrito ainda, aguardando /start", flush=True)
        except Exception as e:
            print(f"Erro no auto_poster: {e}", flush=True)
        time.sleep(10)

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

def md_para_html(text):
    """Converte o Markdown simples das mensagens para o HTML do Telegram.
    MOTIVO: com parse_mode Markdown, o Telegram comia os _ dos links de afiliado
    (matt_tool virava matttool, matt_word virava mattword) — o link quebrava, a
    comissão se perdia e a foto do produto (prévia do link) não aparecia.
    Escapa &, <, > e converte *negrito* em <b> e `código` em <code>. NÃO voltar
    para Markdown: qualquer _ em link seria comido de novo."""
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*([^*]+)\*", r"<b>\1</b>", text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return text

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
        result = self._post("sendMessage", {"chat_id": chat_id, "text": md_para_html(text), "parse_mode": "HTML"})
        print(f"Resposta enviada para {chat_id}: ok={result.get('ok')}", flush=True)
        return result

    def send_photo(self, chat_id, photo_url, caption):
        result = self._post("sendPhoto", {"chat_id": chat_id, "photo": photo_url, "caption": md_para_html(caption), "parse_mode": "HTML"})
        print(f"Foto enviada para {chat_id}: ok={result.get('ok')}", flush=True)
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
        "e cupons sozinho, a cada 10 segundos, sem você precisar mandar comando.\n\n"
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
