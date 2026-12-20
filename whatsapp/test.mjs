// test.mjs — testes das funções puras (não conectam em nada).
// Rodar: npm test   (ou: node --test test.mjs)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  toWhatsAppText,
  normalizeJid,
  validateRecipients,
  warmupDailyCap,
  parseOutboxLine,
  isStale,
  maskJid,
  priorityOf,
  sortOutboxItems,
  normalDailyLimit,
  canSendNormal,
} from './helpers.mjs';

test('toWhatsAppText converte o HTML do Telegram para o formato do WhatsApp', () => {
  assert.equal(toWhatsAppText('🔥 Fone - R$ 99'), '🔥 Fone - R$ 99');
  assert.equal(toWhatsAppText('🏷️ Cupom: <code>MELIXY</code>'), '🏷️ Cupom: `MELIXY`');
  assert.equal(toWhatsAppText('*Oferta* e <b>preço</b>'), '*Oferta* e *preço*');
  assert.equal(toWhatsAppText('veja <a href="https://x.com">aqui</a>'), 'veja aqui (https://x.com)');
  assert.equal(toWhatsAppText('R$ 10 &amp; frete'), 'R$ 10 & frete');
  assert.equal(toWhatsAppText(''), '');
});

test('normalizeJid monta o JID certo para grupo, canal e pessoa', () => {
  assert.equal(normalizeJid('120363012345678901', 'group'), '120363012345678901@g.us');
  assert.equal(normalizeJid('120363012345678901', 'channel'), '120363012345678901@newsletter');
  assert.equal(normalizeJid('120363012345678901@newsletter', 'channel'), '120363012345678901@newsletter');
  assert.equal(normalizeJid('5511999999999', 'person'), '5511999999999@s.whatsapp.net');
  assert.equal(normalizeJid('5511999999999@s.whatsapp.net', 'person'), '5511999999999@s.whatsapp.net');
  assert.equal(normalizeJid('(11) 99999-9999', 'person'), '11999999999@s.whatsapp.net'); // dígitos crus, sem DDI: o número tem que vir completo com DDI (55...) no config
  assert.equal(normalizeJid('', 'person'), null);
  assert.equal(normalizeJid('abc', 'group'), null);
});

test('validateRecipients exige ao menos um destinatário válido e sem duplicata', () => {
  assert.equal(validateRecipients([]).ok, false);
  assert.equal(validateRecipients([{ label: 'G', type: 'group', jid: '120363012345678901@g.us' }]).ok, true);
  // Canal só com código do convite: JID resolvido depois de conectar.
  const canal = validateRecipients([{ label: 'Canal Bughunter AI', type: 'channel', inviteCode: '0029VbEu0G4DOQIbYllGOr1P' }]);
  assert.equal(canal.ok, true);
  assert.equal(canal.clean[0].type, 'channel');
  assert.equal(canal.clean[0].jid, null);
  assert.equal(canal.clean[0].inviteCode, '0029VbEu0G4DOQIbYllGOr1P');
  const canalJid = validateRecipients([{ label: 'C', type: 'channel', jid: '120363012345678901@newsletter' }]);
  assert.equal(canalJid.ok, true);
  assert.equal(canalJid.clean[0].type, 'channel');
  assert.equal(validateRecipients([{ label: 'C', type: 'channel', inviteCode: 'código inválido!' }]).ok, false);
  const dup = validateRecipients([
    { label: 'G', type: 'group', jid: '120363012345678901@g.us' },
    { label: 'G2', type: 'group', jid: '120363012345678901@g.us' },
  ]);
  assert.equal(dup.ok, false);
  assert.match(dup.errors.join(' '), /duplicado/);
  const bad = validateRecipients([{ label: 'X', type: 'person', jid: 'nao-e-jid' }]);
  assert.equal(bad.ok, false);
});

test('warmupDailyCap sobe o teto dia a dia e trava no último valor', () => {
  const w = { enabled: true, startDate: '2026-12-09', dailyCaps: [10, 20, 35] };
  assert.equal(warmupDailyCap(w, new Date('2026-12-09T12:00:00Z')), 10);
  assert.equal(warmupDailyCap(w, new Date('2026-12-10T12:00:00Z')), 20);
  assert.equal(warmupDailyCap(w, new Date('2026-12-11T12:00:00Z')), 35);
  assert.equal(warmupDailyCap(w, new Date('2026-12-20T12:00:00Z')), 35);
  assert.equal(warmupDailyCap({ enabled: true, startDate: null, dailyCaps: [10, 20] }), 10);
  assert.equal(warmupDailyCap({ enabled: false, dailyCaps: [10] }), Infinity);
});

test('parseOutboxLine aceita linha válida e rejeita malformada', () => {
  const item = parseOutboxLine(JSON.stringify({
    id: 'tinta-suvinil', kind: 'produto',
    texto: '🔥 Tinta - R$ 6,10', foto: 'https://x/y.jpg', ts: '2026-12-08T22:13:00-03:00',
  }));
  assert.equal(item.id, 'tinta-suvinil');
  assert.equal(item.foto, 'https://x/y.jpg');
  assert.equal(parseOutboxLine('não é json'), null);
  assert.equal(parseOutboxLine(JSON.stringify({ texto: 'sem id' })), null);
  assert.equal(parseOutboxLine(JSON.stringify({ id: 'a', texto: '  ' })), null);
  assert.equal(parseOutboxLine(''), null);
});

test('isStale pula oferta mais velha que o limite', () => {
  const now = new Date('2026-12-10T12:00:00Z');
  assert.equal(isStale({ ts: '2026-12-10T10:00:00Z' }, 48, now), false);
  assert.equal(isStale({ ts: '2026-12-08T10:00:00Z' }, 48, now), true);
  assert.equal(isStale({ ts: null }, 48, now), false);
});

test('maskJid nunca mostra o número inteiro no log', () => {
  assert.equal(maskJid('5511999999999@s.whatsapp.net'), '55***99@s.whatsapp.net');
  assert.equal(maskJid('120363012345678901@g.us'), '12***01@g.us');
});


test('prioridade WhatsApp: cupom > bug > produto, mais novo primeiro', () => {
  const items = [
    { id: 'normal-novo', kind: 'produto', texto: '🔥 Fone', ts: '2026-12-20T09:00:00Z' },
    { id: 'bug-antigo', kind: 'produto', texto: '🚨 BUG DE PREÇO TV', ts: '2026-12-20T08:00:00Z' },
    { id: 'cupom', kind: 'cupom', texto: 'Cupom ML', ts: '2026-12-20T07:00:00Z' },
    { id: 'normal-velho', kind: 'produto', texto: '🔥 Livro', ts: '2026-12-20T06:00:00Z' },
  ];
  assert.deepEqual(sortOutboxItems(items).map((i) => i.id),
    ['cupom', 'bug-antigo', 'normal-novo', 'normal-velho']);
  assert.equal(priorityOf({ kind: 'bug', texto: 'x' }), 1);
  assert.equal(parseOutboxLine(JSON.stringify({ id: 'b', kind: 'bug', texto: 'x' })).kind, 'bug');
});

test('reserva: produto normal não consome o teto todo de manhã', () => {
  assert.equal(normalDailyLimit(25), 15); // guarda 10 vagas p/ cupom/bug
  const manha = new Date('2026-12-20T12:00:00Z'); // 09h em São Paulo
  assert.equal(canSendNormal({ sentToday: 14, cap: 25, now: manha }), true);
  assert.equal(canSendNormal({ sentToday: 15, cap: 25, now: manha }), false);
  const noite = new Date('2026-12-20T22:00:00Z'); // 19h em São Paulo: libera
  assert.equal(canSendNormal({ sentToday: 20, cap: 25, now: noite }), true);
  assert.equal(canSendNormal({ sentToday: 25, cap: 25, now: noite }), false);
});
