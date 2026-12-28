// index.js — Bughunter AI no WhatsApp (CANAL), via Baileys (protocolo WhatsApp Web).
//
// Conta de ENVIO: número WhatsApp Business com chip separado (o do Jailson).
// NUNCA o número pessoal dele. O pareamento é feito no app WhatsApp Business
// → Aparelhos conectados (QR ou código de pareamento de 8 dígitos).
//
// NÃO é a API oficial (que cobra R$ 0,32 por mensagem de marketing): é
// automação não oficial, GRÁTIS, com risco de bloqueio do número. Por isso:
// aquecimento gradual, intervalo com jitter entre envios, volume baixo,
// só canal com entrada voluntária, e monitoramento de bloqueio.
// NÃO EXISTE GARANTIA contra banimento — o risco é reduzido, nunca zerado.
//
// NÃO responde mensagens recebidas: só lê a caixa de saída
// (/data/whatsapp_outbox.jsonl) e repassa cada aviso UMA VEZ para o canal
// configurado em recipients.json (JID @newsletter resolvido pelo inviteCode).
//
// Uso: node index.js
// Variáveis de ambiente (ver README.md):
//   WHATSAPP_DATA_DIR, WHATSAPP_PAIRING_NUMBER, WHATSAPP_EXPECTED_BUSINESS_JID,
//   WHATSAPP_FORBIDDEN_JID, WHATSAPP_LIST_GROUPS,
//   TELEGRAM_BOT_TOKEN, WHATSAPP_QR_TELEGRAM_CHAT_ID

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import makeWASocket, {
  useMultiFileAuthState,
  DisconnectReason,
  fetchLatestBaileysVersion,
} from '@whiskeysockets/baileys';
import QRCode from 'qrcode';
import {
  sleep,
  jitter,
  toWhatsAppText,
  normalizeJid,
  validateRecipients,
  warmupDailyCap,
  parseOutboxLine,
  isStale,
  dayKey,
  hourKey,
  maskJid,
  priorityOf,
  sortOutboxItems,
  canSendNormal,
  isGameItem,
  isBookItem,
  sendNoticeWithImageFallback,
} from './helpers.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const log = (...args) => console.log(new Date().toISOString(), '[wa]', ...args);

// ---------------------------------------------------------------------------
// Configuração
// ---------------------------------------------------------------------------
const DATA_DIR = process.env.WHATSAPP_DATA_DIR
  || (fs.existsSync('/data') ? '/data' : path.join(__dirname, 'data'));
const AUTH_DIR = path.join(DATA_DIR, 'whatsapp_auth');
const OUTBOX_PATH = path.join(DATA_DIR, 'whatsapp_outbox.jsonl');
const STATE_PATH = path.join(DATA_DIR, 'whatsapp_state.json');
const QR_PATH = path.join(DATA_DIR, 'whatsapp_qr.png');

const DEFAULT_CONFIG = {
  pollMs: 5000,
  sendDelayMinMs: 60000, // 1 min entre envios (mínimo)
  sendDelayMaxMs: 150000, // 2,5 min entre envios (máximo, com jitter)
  maxPerHour: 15,
  maxNormalPerHour: 4, // produto normal espalhado pelo dia; cupom/bug furam
  priorityReserveFraction: 0.4, // fração do teto diário guardada p/ cupom/bug
  maxAgeHours: 48, // oferta mais velha que isso não vai (já acabou)
  maxSentMemory: 5000,
  warmup: {
    enabled: true,
    startDate: null, // "AAAA-MM-DD": dia em que o número Business foi vinculado
    dailyCaps: [10, 20, 35, 50, 80, 120, 200],
  },
};

function loadJson(file, fallback) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf-8'));
  } catch {
    return fallback;
  }
}

const config = { ...DEFAULT_CONFIG, ...loadJson(path.join(__dirname, 'config.json'), {}) };
config.warmup = { ...DEFAULT_CONFIG.warmup, ...(config.warmup ?? {}) };

const recipientsRaw = loadJson(path.join(__dirname, 'recipients.json'), { recipients: [] });
const { ok: recipientsOk, errors: recipientsErrors, clean: RECIPIENTS } =
  validateRecipients(recipientsRaw.recipients);
if (!recipientsOk) {
  log('ERRO em recipients.json — o serviço não vai enviar até corrigir:');
  for (const e of recipientsErrors) log('  -', e);
}

// Logos das plataformas (mesmas do bot do Telegram): o cupom vai com a logo,
// igual ao formato atual. Só usado quando o aviso não tem foto do produto.
const LOGOS_LOJA = {
  Shopee: 'https://commons.wikimedia.org/wiki/Special:FilePath/Shopee.svg?width=512',
  'Mercado Livre': 'https://commons.wikimedia.org/wiki/Special:FilePath/MercadoLibre%20logo.PNG?width=512',
  Amazon: 'https://commons.wikimedia.org/wiki/Special:FilePath/Amazon_logo.svg?width=512',
  AliExpress: 'https://commons.wikimedia.org/wiki/Special:FilePath/Aliexpress_logo.svg?width=512',
  Magalu: 'https://commons.wikimedia.org/wiki/Special:FilePath/Magalu%20(2019).svg?width=512',
};

function logoFor(texto) {
  for (const [loja, url] of Object.entries(LOGOS_LOJA)) {
    if (texto.includes(loja)) return url;
  }
  return null;
}

// ---------------------------------------------------------------------------
// Estado persistido em /data (sobrevive a redeploys)
// ---------------------------------------------------------------------------
function defaultState() {
  return {
    sent: [],
    skipped: [], // ids velhos/jogo/livro já pulados: nunca reexaminar nem relogar // ["<itemId>::<jid>", ...] — cada aviso, uma vez por destinatário
    sentToday: { date: dayKey(), count: 0 },
    sentThisHour: { hour: hourKey(), count: 0 },
    sentNormalThisHour: { hour: hourKey(), count: 0 },
    consecutiveFailures: 0,
    pausedUntil: null, // ISO: disjuntor aberto após falhas seguidas
    bannedSuspected: false, // true = conta deslogada/bloqueada: NÃO reconecta sozinho
    warmupStart: config.warmup.startDate || null,
    resolvedChannels: {}, // inviteCode -> JID @newsletter (resolvido ao conectar)
  };
}

let state = { ...defaultState(), ...loadJson(STATE_PATH, {}) };
if (!Array.isArray(state.sent)) state.sent = [];
if (!Array.isArray(state.skipped)) state.skipped = [];
if (!state.resolvedChannels || typeof state.resolvedChannels !== 'object') state.resolvedChannels = {};
// Canal já resolvido num boot anterior: reaproveita o JID sem nova consulta.
for (const r of RECIPIENTS) {
  if (r.type === 'channel' && !r.jid && r.inviteCode && state.resolvedChannels[r.inviteCode]) {
    r.jid = state.resolvedChannels[r.inviteCode];
  }
}

function saveState() {
  try {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    const tmp = `${STATE_PATH}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(state, null, 2));
    fs.renameSync(tmp, STATE_PATH); // escrita atômica: nunca corrompe o estado
  } catch (e) {
    log('ERRO ao salvar estado:', e.message);
  }
}

const sentKey = (itemId, jid) => `${itemId}::${jid}`;
function alreadySent(itemId, jid) {
  return state.sent.includes(sentKey(itemId, jid));
}
function markSent(itemId, jid) {
  state.sent.push(sentKey(itemId, jid));
  if (state.sent.length > config.maxSentMemory) {
    state.sent = state.sent.slice(-config.maxSentMemory);
  }
  saveState();
}

function countToday(now = new Date()) {
  if (state.sentToday.date !== dayKey(now)) state.sentToday = { date: dayKey(now), count: 0 };
  return state.sentToday.count;
}
function countThisHour(now = new Date()) {
  if (state.sentThisHour.hour !== hourKey(now)) state.sentThisHour = { hour: hourKey(now), count: 0 };
  return state.sentThisHour.count;
}
function countNormalThisHour(now = new Date()) {
  if (!state.sentNormalThisHour || state.sentNormalThisHour.hour !== hourKey(now)) {
    state.sentNormalThisHour = { hour: hourKey(now), count: 0 };
  }
  return state.sentNormalThisHour.count;
}
function bumpCounters(now = new Date(), item = null) {
  countToday(now);
  countThisHour(now);
  countNormalThisHour(now);
  state.sentToday.count += 1;
  state.sentThisHour.count += 1;
  if (item && priorityOf(item) === 2) state.sentNormalThisHour.count += 1;
  state.consecutiveFailures = 0;
  saveState();
}

// Teto do dia (aquecimento): o número novo começa com poucas mensagens
// e o teto sobe devagar. Sem startDate, vale o menor teto — seguro por padrão.
function dailyCap(now = new Date()) {
  const warmup = { ...config.warmup };
  if (!warmup.startDate && state.warmupStart) warmup.startDate = state.warmupStart;
  return warmupDailyCap(warmup, now);
}

// ---------------------------------------------------------------------------
// Envio
// ---------------------------------------------------------------------------
let sock = null;
let connected = false;
let shuttingDown = false;

function canSend() {
  if (!connected || !sock) return false;
  if (state.bannedSuspected) return false;
  if (state.pausedUntil && new Date(state.pausedUntil).getTime() > Date.now()) return false;
  if (!recipientsOk) return false;
  if (!RECIPIENTS.some((r) => r.jid)) return false; // canal ainda não resolvido
  return true;
}

async function sendToRecipient(recipient, item) {
  const text = toWhatsAppText(item.texto);
  // Foto do produto, ou logo da loja quando é cupom sem foto. Os dois passam
  // pelo mesmo fallback: imagem que não baixa (CDN anti-hotlink da Magalu,
  // Wikimedia fora do ar — pausas de 20/12/2026) vira texto e NÃO conta
  // para o disjuntor; só falha real de envio no WhatsApp propaga daqui.
  const logo = !item.foto && item.kind === 'cupom' ? logoFor(item.texto) : null;
  const imageUrl = item.foto || (logo && text.length <= 1024 ? logo : null);
  await sendNoticeWithImageFallback({
    sendMessage: (jid, conteudo) => sock.sendMessage(jid, conteudo),
    jid: recipient.jid,
    text,
    imageUrl,
    onImageError: (e) => log(`imagem não carregou (${item.id}: ${e.message}) — enviando em texto`),
  });
}

async function processOutbox() {
  if (!canSend()) return;
  let raw;
  try {
    raw = fs.readFileSync(OUTBOX_PATH, 'utf-8');
  } catch {
    return; // caixa de saída ainda não existe: o bot do Telegram ainda não escreveu
  }
  const now = new Date();
  const items = [];
  for (const line of raw.split('\n')) {
    const item = parseOutboxLine(line);
    if (!item) {
      if (line.trim()) log('linha malformada ignorada na caixa de saída:', line.slice(0, 80));
      continue;
    }
    items.push(item);
  }
  // Cupom > bug > produto normal (mesma prioridade do Telegram): com teto
  // de aquecimento pequeno, produto normal não pode consumir a vaga do cupom.
  // Filtro ANTES do loop de envio (28/12/2026): velho (>48h), jogo ou livro
  // é marcado UMA vez em state.skipped (persistido em /data e fora do corte
  // de maxSentMemory de state.sent) e sai da fila. Antes o teste de velho
  // vinha antes do já-processado e o log era incondicional: os mesmos itens
  // velhos eram reexaminados e relogados a cada poll, enterrando os novos.
  const skippedSet = new Set(state.skipped);
  const sendable = [];
  let skippedChanged = false;
  for (const item of items) {
    if (skippedSet.has(item.id)) continue;
    const stale = isStale(item, config.maxAgeHours, now);
    if (stale || isGameItem(item) || isBookItem(item)) {
      skippedSet.add(item.id);
      skippedChanged = true;
      for (const r of RECIPIENTS) if (r.jid && !alreadySent(item.id, r.jid)) markSent(item.id, r.jid);
      if (stale) log(`pulado (velho, >${config.maxAgeHours}h): ${item.id}`);
      continue;
    }
    sendable.push(item);
  }
  const currentIds = new Set(items.map((i) => i.id));
  const prunedSkipped = [...skippedSet].filter((id) => currentIds.has(id));
  if (skippedChanged || prunedSkipped.length !== state.skipped.length) {
    state.skipped = prunedSkipped;
    saveState();
  }
  for (const item of sortOutboxItems(sendable)) {
    if (shuttingDown) return;
    for (const recipient of RECIPIENTS) {
      if (shuttingDown) return;
      if (!recipient.jid) continue; // canal ainda não resolvido
      if (alreadySent(item.id, recipient.jid)) continue;
      // Tetos: aquecimento do dia + teto por hora. Se bater, espera a próxima rodada.
      if (countToday(now) >= dailyCap(now)) {
        log(`teto do dia atingido (${dailyCap(now)}/dia, aquecimento) — aguardando amanhã`);
        return;
      }
      if (countThisHour(now) >= config.maxPerHour) {
        log(`teto da hora atingido (${config.maxPerHour}/h) — aguardando próxima hora`);
        return;
      }
      if (priorityOf(item) === 2) {
        // Produto normal: respeita a reserva de cupom/bug e o ritmo por hora.
        // Não retorna: segue procurando cupom/bug pendente na caixa.
        if (!canSendNormal({
          sentToday: countToday(now), cap: dailyCap(now), now: new Date(),
          reserveFraction: config.priorityReserveFraction ?? 0.4,
        })) continue;
        if (countNormalThisHour(now) >= (config.maxNormalPerHour ?? 4)) continue;
      }
      try {
        await sendToRecipient(recipient, item);
        markSent(item.id, recipient.jid);
        bumpCounters(now, item);
        log(`enviado: ${item.id} → ${recipient.label} (${maskJid(recipient.jid)})`);
      } catch (e) {
        state.consecutiveFailures += 1;
        saveState();
        log(`FALHA ao enviar ${item.id} → ${recipient.label}: ${e.message}`);
        // Disjuntor: 5 falhas seguidas = algo errado (rede, bloqueio, sessão).
        // Para por 60 min em vez de insistir — insistir é o que derruba número.
        if (state.consecutiveFailures >= 5) {
          state.pausedUntil = new Date(Date.now() + 60 * 60 * 1000).toISOString();
          saveState();
          log('DISJUNTOR: 5 falhas seguidas — envio pausado por 60 min');
        }
        return;
      }
      // Intervalo com jitter ENTRE envios: nunca em rajada, nunca em ritmo fixo.
      await sleep(jitter(config.sendDelayMinMs, config.sendDelayMaxMs));
    }
  }
}

// ---------------------------------------------------------------------------
// QR e pareamento (app WhatsApp Business → Aparelhos conectados)
// ---------------------------------------------------------------------------
async function sendQrViaTelegram() {
  const token = process.env.TELEGRAM_BOT_TOKEN;
  const chatId = process.env.WHATSAPP_QR_TELEGRAM_CHAT_ID;
  if (!token || !chatId) return false;
  try {
    const png = fs.readFileSync(QR_PATH);
    const form = new FormData();
    form.append('chat_id', chatId);
    form.append('photo', new Blob([png], { type: 'image/png' }), 'whatsapp_qr.png');
    form.append('caption', 'Escaneie no app WhatsApp Business → Aparelhos conectados → Vincular um aparelho. O QR expira em poucos minutos.');
    const resp = await fetch(`https://api.telegram.org/bot${token}/sendPhoto`, { method: 'POST', body: form });
    const data = await resp.json();
    if (!data.ok) log('aviso: não consegui mandar o QR no Telegram:', data.description);
    return !!data.ok;
  } catch (e) {
    log('aviso: não consegui mandar o QR no Telegram:', e.message);
    return false;
  }
}

let lastQrTelegramAt = 0;
async function handleQr(qr) {
  try {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    await QRCode.toFile(QR_PATH, qr, { width: 512 });
    log(`QR salvo em ${QR_PATH}`);
    log('VINCULAR: no app WhatsApp Business → Aparelhos conectados → Vincular um aparelho → escaneie o QR.');
    // O QR gira a cada poucos segundos: manda no Telegram no máximo a cada
    // 90s para não inundar o privado do Jailson. O arquivo fica sempre atual.
    if (Date.now() - lastQrTelegramAt < 90000) {
      log('QR atualizado (Telegram: aguardando 90s desde o último envio).');
      return;
    }
    const sent = await sendQrViaTelegram();
    if (sent) {
      lastQrTelegramAt = Date.now();
      log('QR enviado no Telegram para o Jailson.');
    } else log('QR NÃO enviado no Telegram (sem TELEGRAM_BOT_TOKEN/WHATSAPP_QR_TELEGRAM_CHAT_ID) — pegue o arquivo ou use o código de pareamento.');
  } catch (e) {
    log('ERRO ao gerar o QR:', e.message);
  }
}

// ---------------------------------------------------------------------------
// Conexão Baileys
// ---------------------------------------------------------------------------
const EXPECTED_JID = (process.env.WHATSAPP_EXPECTED_BUSINESS_JID || '').trim();
const FORBIDDEN_JID = (process.env.WHATSAPP_FORBIDDEN_JID || '').trim();
const PAIRING_NUMBER = (process.env.WHATSAPP_PAIRING_NUMBER || '').replace(/\D/g, '');

function guardContaConectada() {
  const me = sock?.user?.id;
  if (!me) return true;
  // Trava 1: se esperamos um número Business específico e conectou outro, NÃO envia.
  if (EXPECTED_JID && me !== EXPECTED_JID && !me.startsWith(EXPECTED_JID.split('@')[0])) {
    log(`TRAVA: conectado como ${maskJid(me)}, mas o esperado é ${maskJid(EXPECTED_JID)} — envio BLOQUEADO. Verifique qual conta foi vinculada.`);
    return false;
  }
  // Trava 2: número pessoal (se informado) nunca pode ser a conta de envio.
  if (FORBIDDEN_JID && (me === FORBIDDEN_JID || me.startsWith(FORBIDDEN_JID.split('@')[0]))) {
    log('TRAVA: a conta conectada é o número PESSOAL — envio BLOQUEADO. Desvincule e vincule o número Business.');
    return false;
  }
  return true;
}

// Resolve o JID @newsletter do canal a partir do código do convite
// (link whatsapp.com/channel/<código>) e persiste em /data.
let lastResolveTryAt = 0;
async function resolveChannels() {
  if (!connected || !sock) return;
  const pendentes = RECIPIENTS.filter((r) => r.type === 'channel' && !r.jid && r.inviteCode);
  if (pendentes.length === 0) return;
  if (Date.now() - lastResolveTryAt < 60000) return; // no máximo 1x/min
  lastResolveTryAt = Date.now();
  for (const r of pendentes) {
    try {
      const meta = await sock.newsletterMetadata('invite', r.inviteCode);
      const jid = meta?.id
        ? (String(meta.id).endsWith('@newsletter') ? String(meta.id) : `${meta.id}@newsletter`)
        : null;
      if (jid) {
        r.jid = jid;
        state.resolvedChannels[r.inviteCode] = jid;
        saveState();
        log(`canal resolvido: ${meta.name ?? r.label} → ${maskJid(jid)}`);
      } else {
        log(`aviso: newsletterMetadata não retornou o JID do canal ${r.label}; tentando de novo em 1 min.`);
      }
    } catch (e) {
      log(`aviso: não consegui resolver o canal ${r.label}: ${e.message}; tentando de novo em 1 min.`);
    }
  }
}

async function connect() {
  const { state: authState, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
  let version = undefined;
  try {
    const v = await fetchLatestBaileysVersion();
    version = v.version;
  } catch {
    // Sem a versão mais recente, o Baileys usa a versão padrão dele.
  }
  sock = makeWASocket({
    version,
    auth: authState,
    browser: ['Bughunter AI', 'Chrome', '1.0'],
    markOnlineOnConnect: false, // não aparece "online": menos exposição
    syncFullHistory: false, // não baixa histórico: menos tráfego, menos risco
    // printQRInTerminal está obsoleto no Baileys v7: o QR vem pelo evento abaixo.
  });
  sock.ev.on('creds.update', saveCreds);

  sock.ev.on('connection.update', async (update) => {
    const { connection, lastDisconnect, qr } = update;
    if (qr) await handleQr(qr);

    if (connection === 'open') {
      connected = true;
      log(`conectado ao WhatsApp como ${maskJid(sock.user?.id ?? '?')} (conta Business vinculada)`);
      if (!guardContaConectada()) {
        connected = false;
        return;
      }
      await resolveChannels();
      if (process.env.WHATSAPP_LIST_GROUPS === '1') {
        try {
          const groups = await sock.groupFetchAllParticipating();
          log('grupos em que o número Business participa:');
          for (const [jid, g] of Object.entries(groups)) {
            log(`  - ${g.subject ?? '(sem nome)'} → ${maskJid(jid)}`);
          }
        } catch (e) {
          log('não consegui listar os grupos:', e.message);
        }
      }
    }

    if (connection === 'close') {
      connected = false;
      const statusCode = lastDisconnect?.error?.output?.statusCode;
      const reason = lastDisconnect?.error?.message ?? 'sem motivo';
      log(`conexão fechada (código ${statusCode ?? '?'}): ${reason}`);
      if (shuttingDown) return;
      // 401 = deslogado: sessão encerrada ou número banido/restrito.
      // NÃO reconecta em loop e NÃO apaga a sessão: precisa de ação humana.
      if (statusCode === DisconnectReason.loggedOut) {
        state.bannedSuspected = true;
        saveState();
        log('ALERTA: conta deslogada (401). Pode ser banimento/restrição do número Business.');
        log('AÇÃO: NÃO tente revincular em loop. Verifique o número no app WhatsApp Business e fale com o suporte se houver aviso de banimento.');
        return; // fica parado, só logando — sem reconectar
      }
      // 515 = reinício necessário; demais = queda de rede: reconecta com espera.
      const waitMs = statusCode === 515 ? 5000 : 30000;
      log(`reconectando em ${waitMs / 1000}s...`);
      await sleep(waitMs);
      if (!shuttingDown && !state.bannedSuspected) await connectLoop();
    }
  });

  // Código de pareamento (8 dígitos): alternativa ao QR, melhor para quem só
  // tem celular — basta digitar no app, sem escanear nada.
  // Só pede quando a conta ainda não está registrada.
  if (PAIRING_NUMBER && !authState.creds.registered) {
    try {
      const code = await sock.requestPairingCode(PAIRING_NUMBER);
      log('==============================================================');
      log(`CÓDIGO DE PAREAMENTO (número Business): ${code}`);
      log('No app WhatsApp Business → Aparelhos conectados → Vincular um');
      log('aparelho → "Vincular com número de telefone" → digite o código.');
      log('O código expira em poucos minutos; um novo é gerado ao reconectar.');
      log('==============================================================');
    } catch (e) {
      log('não consegui pedir o código de pareamento:', e.message);
    }
  }
}

async function connectLoop() {
  if (shuttingDown || state.bannedSuspected) return;
  try {
    await connect();
  } catch (e) {
    log('falha ao conectar:', e.message);
    await sleep(60000);
    if (!shuttingDown && !state.bannedSuspected) await connectLoop();
  }
}

// ---------------------------------------------------------------------------
// Principal
// ---------------------------------------------------------------------------
async function main() {
  fs.mkdirSync(DATA_DIR, { recursive: true });
  log('Bughunter AI → WhatsApp (canal) iniciando.');
  log(`dados em ${DATA_DIR}; caixa de saída: ${OUTBOX_PATH}`);
  if (!recipientsOk) {
    log('SEM destinatários válidos: o serviço vai conectar, mas NÃO enviar nada até recipients.json ser preenchido com o canal (inviteCode ou JID @newsletter).');
  } else {
    log(`destinatários: ${RECIPIENTS.map((r) => `${r.label} (${r.type})`).join(', ')}`);
  }
  log(`aquecimento: teto de hoje = ${dailyCap()} msgs/dia; intervalo ${config.sendDelayMinMs / 1000}–${config.sendDelayMaxMs / 1000}s entre envios; teto ${config.maxPerHour}/h.`);
  if (state.bannedSuspected) {
    log('ALERTA: estado marca conta deslogada/bloqueada. O serviço NÃO vai enviar. Resolva no app WhatsApp Business e limpe bannedSuspected no estado se for o caso.');
  }

  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);
  async function shutdown() {
    shuttingDown = true;
    log('encerrando...');
    try {
      saveState();
      // NUNCA sock.logout() aqui: desvincularia o número Business a cada
      // redeploy. Só fecha o WebSocket; a sessão em /data continua válida.
      try { sock?.end?.(undefined); } catch { /* ignora */ }
    } catch { /* ignora */ }
    process.exit(0);
  }

  await connectLoop();
  while (!shuttingDown) {
    try {
      await resolveChannels();
      await processOutbox();
    } catch (e) {
      log('erro no loop da caixa de saída:', e.message);
    }
    await sleep(config.pollMs);
  }
}

main().catch((e) => {
  console.error('[wa] erro fatal:', e);
  process.exit(1);
});
