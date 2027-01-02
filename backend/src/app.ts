import fs from 'fs';
import path from 'path';
import express from 'express';
import { createChatHandler } from './chatController';
import { findRoot } from './knowledge';
import { modelConfig } from './modelService';
import { rateLimit } from './rateLimit';
import { Retriever } from './retriever';

export function createApp(retriever: Retriever) {
  const app = express();
  app.disable('x-powered-by');
  // Behind a host's proxy, set TRUST_PROXY=1 so that visitors are told apart by their own address.
  app.set('trust proxy', Number(process.env.TRUST_PROXY) || 0);

  app.get('/api/health', (_req, res) => {
    res.json({ ok: true, passages: retriever.knowledge.size, model: modelConfig()?.model ?? null });
  });
  app.post(
    '/api/chat',
    rateLimit(Number(process.env.REQUESTS_PER_MINUTE) || 15, Number(process.env.REQUESTS_PER_DAY) || 1000),
    express.json({ limit: '1mb' }),
    createChatHandler(retriever),
  );

  // In production the same server also serves the built chat page.
  const page = process.env.UI_DIR || path.join(findRoot(), 'ui-client', 'dist');
  if (fs.existsSync(path.join(page, 'index.html'))) app.use(express.static(page));
  else app.get('/', (_req, res) => { res.send('BanglaBot Backend is running'); });
  return app;
}
