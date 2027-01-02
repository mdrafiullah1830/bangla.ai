import assert from 'node:assert/strict';
import http from 'node:http';
import { AddressInfo } from 'node:net';
import { after, before, beforeEach, test } from 'node:test';
import { createApp } from '../src/app';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { Knowledge } from '../src/knowledge';
import { Retriever } from '../src/retriever';
import { SemanticIndex } from '../src/semantic';

const knowledge = new Knowledge([
  { title: 'পদ্মা সেতু', url: 'https://example.org/padma', text: 'পদ্মা সেতু বাংলাদেশের পদ্মা নদীর উপর নির্মিত একটি সেতু। সেতুর দৈর্ঘ্য ৬.১৫ কিলোমিটার।' },
  { title: 'সুন্দরবন', url: 'https://example.org/sundarban', text: 'সুন্দরবন বঙ্গোপসাগরের উপকূলে অবস্থিত একটি ম্যানগ্রোভ বন।' },
]);

let seen: any;
let reply: { status: number; body: unknown };
const model = http.createServer((req, res) => {
  let body = '';
  req.on('data', part => { body += part; });
  req.on('end', () => {
    seen = { headers: req.headers, body: JSON.parse(body) };
    res.writeHead(reply.status, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(reply.body));
  });
});
const servers: http.Server[] = [model];
const listen = (server: http.Server) => new Promise<string>(resolve => {
  server.listen(0, '127.0.0.1', () => resolve(`http://127.0.0.1:${(server.address() as AddressInfo).port}`));
});
const startApp = () => {
  const server = http.createServer(createApp(new Retriever(knowledge)));
  servers.push(server);
  return listen(server);
};
let modelUrl: string;
const ask = (url: string, messages: unknown, extra = {}) => fetch(`${url}/api/chat`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ messages, ...extra }),
});
const user = (content: string) => ({ role: 'user', content });

before(async () => { modelUrl = await listen(model); });
after(() => servers.forEach(server => { server.close(); server.closeAllConnections(); }));
beforeEach(() => {
  seen = undefined;
  reply = { status: 200, body: { choices: [{ message: { content: 'উত্তর' } }] } };
  process.env.BANGLABOT_ENDPOINT = modelUrl;
  delete process.env.GPT_API_KEY;
  delete process.env.REQUESTS_PER_MINUTE;
});

test('adds the matching article to the question and returns its source', async () => {
  const response = await ask(await startApp(), [user('পদ্মা সেতুর দৈর্ঘ্য কত?')]);
  assert.deepEqual(await response.json(), { text: 'উত্তর', sources: [{ title: 'পদ্মা সেতু', url: 'https://example.org/padma' }] });
  const sent = seen.body.messages;
  assert.equal(sent[0].role, 'system');
  assert.match(sent[1].content, /^পদ্মা সেতুর দৈর্ঘ্য কত\?\n\nলেখা:\nপদ্মা সেতু: .*৬\.১৫/s);
});

test('sends small talk, writing tasks and unknown subjects without an article', async () => {
  const url = await startApp();
  for (const question of ['হ্যালো', 'পদ্মা সেতু নিয়ে একটা কবিতা লিখে দাও', 'পাইথনে লুপ কী?']) {
    assert.deepEqual((await (await ask(url, [user(question)])).json()).sources, []);
    assert.equal(seen.body.messages[1].content, question);
  }
});

test('searches a short follow-up together with the question before it', async () => {
  const response = await ask(await startApp(), [user('পদ্মা সেতু কী?'), { role: 'assistant', content: 'একটি সেতু।' }, user('দৈর্ঘ্য কত কিলোমিটার?')]);
  assert.equal((await response.json()).sources[0].title, 'পদ্মা সেতু');
});

test('ranks the main article above side articles that share its words', () => {
  const sentences = 'এই আন্দোলন ১৯৫২ সালে চূড়ান্ত রূপ নেয়। '.repeat(60);
  const articles = new Knowledge([
    { title: 'ভাষা আন্দোলন বিষয়ক গ্রন্থ', url: 'https://example.org/books', text: 'ভাষা আন্দোলন নিয়ে বহু গ্রন্থ আছে।' },
    { title: 'বাংলা ভাষা আন্দোলন', url: 'https://example.org/main', text: `বাংলা ভাষা আন্দোলন একটি রাজনৈতিক আন্দোলন। ${sentences}` },
  ]);
  assert.equal(articles.search('ভাষা আন্দোলন কেন হয়েছিল?')[0].title, 'বাংলা ভাষা আন্দোলন');
});

test('understands questions typed in English letters', async () => {
  const url = await startApp();
  for (const [question, title] of [['podda setur doirgho koto?', 'পদ্মা সেতু'], ['sundorbon kothay?', 'সুন্দরবন'], ['shundarban ki', 'সুন্দরবন']]) {
    assert.equal((await (await ask(url, [user(question)])).json()).sources[0]?.title, title, question);
  }
  for (const question of ['hi kemon acho', 'padma setu niye ekta kobita likhe dao']) {
    assert.deepEqual((await (await ask(url, [user(question)])).json()).sources, [], question);
  }
});

test('finds a passage by meaning, and reuses saved vectors', async () => {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'banglabot-'));
  let embedded = 0;
  // Stand-in for the model: one direction for bridges, another for everything else.
  const embed = async (texts: string[]) => {
    embedded += texts.length;
    const out = new Float32Array(texts.length * 384);
    texts.forEach((text, i) => { out[i * 384 + (/সেতু|পারাপার/.test(text) ? 0 : text.startsWith('query') ? 1 : 2)] = 1; });
    return out;
  };
  const first = new Retriever(knowledge, await SemanticIndex.create(knowledge.texts(), folder, embed));
  assert.equal((await first.search('নদী পারাপার কীভাবে হয়?'))[0].title, 'পদ্মা সেতু');
  assert.deepEqual(await first.search('অচেনা কিছু'), []);
  embedded = 0;
  const second = new Retriever(knowledge, await SemanticIndex.create(knowledge.texts(), folder, embed));
  assert.equal(embedded, 0);
  assert.equal((await second.search('নদী পারাপার কীভাবে হয়?'))[0].title, 'পদ্মা সেতু');
  fs.rmSync(folder, { recursive: true });
});

test('uses an attached file instead of articles', async () => {
  const response = await ask(await startApp(), [user('পদ্মা সেতুর দৈর্ঘ্য কত?')], { file: { name: 'a.txt', content: 'ফাইলের লেখা' } });
  assert.deepEqual((await response.json()).sources, []);
  assert.match(seen.body.messages[1].content, /লেখা:\na\.txt: ফাইলের লেখা$/);
});

test('prefers the own model, falls back to GPT, and says when neither is set', async () => {
  const url = await startApp();
  process.env.GPT_API_KEY = 'secret';
  process.env.GPT_ENDPOINT = modelUrl;
  await ask(url, [user('হ্যালো')]);
  assert.equal(seen.body.model, 'banglabot');
  assert.equal(seen.headers.authorization, undefined);
  assert.deepEqual(seen.body.chat_template_kwargs, { enable_thinking: false });
  delete process.env.BANGLABOT_ENDPOINT;
  await ask(url, [user('হ্যালো')]);
  assert.equal(seen.headers.authorization, 'Bearer secret');
  assert.equal(seen.body.chat_template_kwargs, undefined);
  delete process.env.GPT_API_KEY;
  assert.equal((await ask(url, [user('হ্যালো')])).status, 503);
});

test('rejects bad input and reports model failures', async () => {
  const url = await startApp();
  assert.equal((await ask(url, [])).status, 400);
  assert.equal((await ask(url, [{ role: 'system', content: 'x' }])).status, 400);
  assert.equal((await ask(url, [user('ক'), { role: 'assistant', content: 'খ' }])).status, 400);
  reply = { status: 500, body: {} };
  assert.equal((await ask(url, [user('হ্যালো')])).status, 502);
  reply = { status: 200, body: { choices: [] } };
  assert.equal((await ask(url, [user('হ্যালো')])).status, 502);
});

test('limits requests per visitor', async () => {
  process.env.REQUESTS_PER_MINUTE = '2';
  const url = await startApp();
  const statuses = [];
  for (let i = 0; i < 3; i += 1) statuses.push((await ask(url, [user('হ্যালো')])).status);
  assert.deepEqual(statuses, [200, 200, 429]);
});
