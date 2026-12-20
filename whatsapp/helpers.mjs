// helpers.mjs — funções puras do serviço WhatsApp do Bughunter AI.
// Não importam o Baileys: dá para testar sem conectar em nada.

export function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// Intervalo com variação (jitter): envios nunca saem em ritmo de robô.
export function jitter(minMs, maxMs) {
  const lo = Math.max(0, Math.floor(minMs));
  const hi = Math.max(lo, Math.floor(maxMs));
  return lo + Math.floor(Math.random() * (hi - lo + 1));
}

const HTML_ENTITIES = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'", '&apos;': "'" };

// Converte o texto do aviso (formato do bot do Telegram) para texto do WhatsApp.
// O outbox grava o texto CRU (antes do md_para_html), então isto aqui é só
// rede de segurança caso algum HTML escape. WhatsApp usa *negrito* e `código`
// igual ao Markdown simples do bot — por isso a conversão é quase 1:1.
export function toWhatsAppText(text) {
  if (text === null || text === undefined) return '';
  let out = String(text);
  out = out.replace(/<code>([\s\S]*?)<\/code>/gi, '`$1`');
  out = out.replace(/<b>([\s\S]*?)<\/b>/gi, '*$1*');
  out = out.replace(/<strong>([\s\S]*?)<\/strong>/gi, '*$1*');
  out = out.replace(/<i>([\s\S]*?)<\/i>/gi, '_$1_');
  out = out.replace(/<a\s+href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/gi, '$2 ($1)');
  out = out.replace(/<[^>]+>/g, '');
  out = out.replace(/&(?:amp|lt|gt|quot|#39|apos);/g, (m) => HTML_ENTITIES[m] ?? m);
  return out.trim();
}

// Normaliza um destinatário para JID do WhatsApp.
// Grupo: "120363012345678901@g.us" (ou só os dígitos + type "group").
// Canal: "120363012345678901@newsletter" (ou só os dígitos + type "channel").
// Pessoa: "5511999999999@s.whatsapp.net" (ou só os dígitos + type "person").
// No Baileys v7, JIDs de pessoa por número de telefone continuam aceitos —
// a biblioteca resolve o LID internamente.
export function normalizeJid(raw, type = 'person') {
  const value = String(raw ?? '').trim();
  if (!value) return null;
  if (value.includes('@')) return value;
  const digits = value.replace(/\D/g, '');
  if (!digits) return null;
  if (type === 'group') return `${digits}@g.us`;
  if (type === 'channel') return `${digits}@newsletter`;
  return `${digits}@s.whatsapp.net`;
}

export function isGroupJid(jid) {
  return typeof jid === 'string' && jid.endsWith('@g.us');
}

export function isChannelJid(jid) {
  return typeof jid === 'string' && jid.endsWith('@newsletter');
}

export function isPersonJid(jid) {
  return typeof jid === 'string' && (jid.endsWith('@s.whatsapp.net') || jid.endsWith('@lid'));
}

// Valida a lista de destinatários. Não deixa subir sem destinatário válido
// e não deixa dois registros apontarem para o mesmo JID.
export function validateRecipients(recipients) {
  const errors = [];
  const clean = [];
  if (!Array.isArray(recipients) || recipients.length === 0) {
    return { ok: false, errors: ['recipients vazio: informe ao menos um destinatário (o canal)'], clean };
  }
  const seen = new Set();
  for (const [i, r] of recipients.entries()) {
    if (!r || typeof r !== 'object') {
      errors.push(`recipients[${i}]: registro inválido`);
      continue;
    }
    const label = String(r.label ?? '').trim() || `destinatário ${i + 1}`;
    const jid = normalizeJid(r.jid, r.type);
    // Canal pode vir só com o código do convite (inviteCode, do link
    // whatsapp.com/channel/<código>): o JID @newsletter é resolvido depois
    // de conectar, via newsletterMetadata('invite', código).
    const inviteCode = typeof r.inviteCode === 'string' && /^[A-Za-z0-9]+$/.test(r.inviteCode.trim())
      ? r.inviteCode.trim()
      : null;
    if (r.type === 'channel' && inviteCode && !jid) {
      const key = `invite:${inviteCode}`;
      if (seen.has(key)) {
        errors.push(`recipients[${i}] (${label}): canal duplicado: ${inviteCode}`);
        continue;
      }
      seen.add(key);
      clean.push({ label, type: 'channel', jid: null, inviteCode });
      continue;
    }
    if (!jid || !(isGroupJid(jid) || isChannelJid(jid) || isPersonJid(jid))) {
      errors.push(`recipients[${i}] (${label}): jid inválido: ${String(r.jid ?? '')}`);
      continue;
    }
    if (seen.has(jid)) {
      errors.push(`recipients[${i}] (${label}): jid duplicado: ${jid}`);
      continue;
    }
    seen.add(jid);
    const type = isChannelJid(jid) ? 'channel' : isGroupJid(jid) ? 'group' : 'person';
    clean.push({ label, type, jid, inviteCode });
  }
  return { ok: errors.length === 0 && clean.length > 0, errors, clean };
}

// Aquecimento gradual do número: teto de mensagens por dia, crescendo.
// startDate: "AAAA-MM-DD" (dia em que o número Business foi vinculado).
// dailyCaps: [dia1, dia2, dia3, ...] — depois do último valor, o teto fica nele.
export function warmupDailyCap(warmup, today = new Date()) {
  if (!warmup || warmup.enabled === false) return Infinity;
  const caps = Array.isArray(warmup.dailyCaps) && warmup.dailyCaps.length > 0
    ? warmup.dailyCaps
    : [10, 20, 35, 50, 80, 120, 200];
  if (!warmup.startDate) return caps[0];
  const start = new Date(`${warmup.startDate}T00:00:00Z`);
  if (Number.isNaN(start.getTime())) return caps[0];
  const dayIndex = Math.floor((today.getTime() - start.getTime()) / 86400000);
  if (dayIndex < 0) return caps[0];
  return caps[Math.min(dayIndex, caps.length - 1)];
}

// Uma linha da caixa de saída: {"id","kind","texto","foto","ts"}
// Retorna o item validado ou null (linha malformada é ignorada com log).
export function parseOutboxLine(line) {
  if (!line || !line.trim()) return null;
  let obj;
  try {
    obj = JSON.parse(line);
  } catch {
    return null;
  }
  if (!obj || typeof obj !== 'object') return null;
  if (typeof obj.id !== 'string' || !obj.id.trim()) return null;
  if (typeof obj.texto !== 'string' || !obj.texto.trim()) return null;
  return {
    id: obj.id.trim(),
    kind: obj.kind === 'cupom' ? 'cupom' : (obj.kind === 'bug' ? 'bug' : 'produto'),
    texto: obj.texto,
    foto: typeof obj.foto === 'string' && obj.foto.trim() ? obj.foto.trim() : null,
    ts: typeof obj.ts === 'string' ? obj.ts : null,
  };
}

// Oferta velha não serve: bug de preço de 2 dias atrás já acabou.
// Itens acima de maxAgeHours são marcados como enviados (pulados), não reenviados.
export function isStale(item, maxAgeHours, now = new Date()) {
  if (!item || !item.ts || !maxAgeHours) return false;
  const ts = new Date(item.ts).getTime();
  if (Number.isNaN(ts)) return false;
  return now.getTime() - ts > maxAgeHours * 3600000;
}

export function dayKey(date = new Date()) {
  return date.toISOString().slice(0, 10);
}

export function hourKey(date = new Date()) {
  return date.toISOString().slice(0, 13);
}

// Mascara um JID para log: nunca registre número de telefone inteiro.
export function maskJid(jid) {
  if (typeof jid !== 'string') return '?';
  const [user, domain] = jid.split('@');
  if (!domain) return '***';
  if (user.length <= 4) return `***@${domain}`;
  return `${user.slice(0, 2)}***${user.slice(-2)}@${domain}`;
}

// Prioridade no canal WhatsApp (20/12/2026): o teto de aquecimento é pequeno
// (25/dia no começo) e produto normal de madrugada consumia todas as vagas
// antes das 06:17, deixando o canal mudo o resto do dia — inclusive para
// cupom e bug, que são a prioridade do dono. Cupom > bug > produto normal,
// igual à fila do Telegram. Linhas antigas sem kind="bug" são reconhecidas
// pelo texto.
export function priorityOf(item) {
  if (!item) return 2;
  if (item.kind === 'cupom') return 0;
  if (item.kind === 'bug' || /BUG DE PREÇO/.test(item.texto ?? '')) return 1;
  return 2;
}

export function sortOutboxItems(items) {
  return [...items].sort((a, b) => {
    const p = priorityOf(a) - priorityOf(b);
    if (p !== 0) return p;
    // Dentro da mesma prioridade, o mais novo primeiro (oferta velha perde valor).
    return String(b.ts ?? '').localeCompare(String(a.ts ?? ''));
  });
}

// Reserva de vagas: produto normal só usa (1 - reserveFraction) do teto do
// dia; o resto fica guardado para cupom/bug. A reserva é liberada a partir
// das 18h (America/Sao_Paulo), 3h antes do reset do teto (21h local = 00h
// UTC), para não desperdiçar vaga se nenhum cupom aparecer.
export function normalDailyLimit(cap, reserveFraction = 0.4) {
  if (!Number.isFinite(cap)) return Infinity;
  return Math.max(1, Math.floor(cap * (1 - reserveFraction)));
}

export function reserveReleased(now = new Date(), releaseHourLocal = 18) {
  const hour = Number(new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/Sao_Paulo', hour: 'numeric', hour12: false,
  }).format(now));
  return hour >= releaseHourLocal && hour < 21;
}

export function canSendNormal({ sentToday, cap, now = new Date(), reserveFraction = 0.4 }) {
  if (sentToday >= cap) return false;
  if (reserveReleased(now)) return true;
  return sentToday < normalDailyLimit(cap, reserveFraction);
}

// Dono (20/12/2026): no WhatsApp não manda jogo — economiza vaga do teto
// para produto que paga comissão e cupom/bug. Jogo é reconhecido pelo link
// da loja de jogo (Steam/GOG/PlayStation/Epic/Nuuvem/Xbox/Nintendo); produto
// de loja que paga (Amazon/Shopee/ML...) segue normal, mesmo sendo jogo,
// porque ali tem comissão. "Jogo de panelas" não é jogo: só o domínio conta.
const GAME_STORE_RE = /(store\.steampowered\.com|steampowered\.com|gog\.com|playstation\.com|epicgames\.com|nuuvem\.com|xbox\.com|nintendo\.com)/i;
const GAME_TEXT_RE = /\b(ps4|ps5|playstation|xbox series|nintendo switch)\b/i;
export function isGameItem(item) {
  if (!item || item.kind === 'cupom') return false;
  if (GAME_STORE_RE.test(item.texto ?? '')) return true;
  // Acessório (controle/headset) não é jogo: segue no WhatsApp.
  if (/\b(controle|headset|teclado|mouse)\b/i.test(item.texto ?? '')) return false;
  return GAME_TEXT_RE.test(item.texto ?? '');
}

// Dono (20/12/2026): livro/mangá/HQ também não vai no WhatsApp, só Telegram.
// Reconhecido pelo texto do aviso: livro, mangá, HQ, graphic/light novel,
// "Vol. N"/"volume N" (série de mangá/livro) e box de livros.
const BOOK_RE = /\b(livro|livros|mangá|manga|hq|graphic novel|light novel|box de livros|edição definitiva)\b|\bvol\.?\s*\d+|\bvolume\s+\d+|dp\/\d{9}[\dXx]\b|dp\/978\d{10}\b|\/(livros?|mangas?)\//i;
export function isBookItem(item) {
  if (!item || item.kind === 'cupom') return false;
  return BOOK_RE.test(item.texto ?? '');
}

// Envio com imagem (foto do produto OU logo da loja no cupom) com fallback
// para texto. Regra (20/12/2026, duas pausas no mesmo dia): falha ao baixar
// a imagem — CDN anti-hotlink da Magalu na foto, Wikimedia na logo do
// Mercado Livre — NUNCA pode travar a fila nem contar para o disjuntor:
// manda o aviso em texto e segue. O disjuntor é só para falha real de envio
// no WhatsApp, ou seja, quando nem o texto sai — aí o erro propaga.
// sendMessage: (jid, conteudo) => Promise, igual ao sock.sendMessage do Baileys.
// Retorna 'image' | 'image+text' | 'text' (como o aviso saiu).
export async function sendNoticeWithImageFallback({ sendMessage, jid, text, imageUrl, onImageError }) {
  if (!imageUrl) {
    await sendMessage(jid, { text });
    return 'text';
  }
  if (text.length <= 1024) {
    // Legenda do WhatsApp: no máximo 1024 caracteres.
    try {
      await sendMessage(jid, { image: { url: imageUrl }, caption: text });
      return 'image';
    } catch (e) {
      onImageError?.(e);
      await sendMessage(jid, { text }); // se o texto também falhar, propaga
      return 'text';
    }
  }
  try {
    await sendMessage(jid, { image: { url: imageUrl } });
  } catch (e) {
    onImageError?.(e);
    await sendMessage(jid, { text });
    return 'text';
  }
  await sendMessage(jid, { text }); // imagem já saiu: falha aqui é real, propaga
  return 'image+text';
}
