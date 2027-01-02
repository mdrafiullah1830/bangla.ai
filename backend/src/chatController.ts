import { Request, Response } from 'express';
import { Passage, tokenize } from './knowledge';
import { callModel, modelConfig } from './modelService';
import { SYSTEM_PROMPT, withPassages } from './prompt';
import { Retriever } from './retriever';
import { ChatMessage } from './types';

const MAX_MESSAGES = 50;
const MAX_MESSAGE_LENGTH = 50_000;
const MAX_CONVERSATION_LENGTH = 100_000;
const MAX_FILE_LENGTH = 50_000;

interface ChatRequestBody {
  messages?: unknown;
  file?: unknown;
}

interface UploadedTextFile {
  name: string;
  content: string;
}

function isChatMessage(value: unknown): value is ChatMessage {
  if (!value || typeof value !== 'object') return false;
  const message = value as Record<string, unknown>;
  return (message.role === 'user' || message.role === 'assistant')
    && typeof message.content === 'string'
    && message.content.length > 0
    && message.content.length <= MAX_MESSAGE_LENGTH;
}

function isUploadedTextFile(value: unknown): value is UploadedTextFile {
  if (!value || typeof value !== 'object') return false;
  const file = value as Record<string, unknown>;
  return typeof file.name === 'string'
    && file.name.length > 0
    && file.name.length <= 255
    && typeof file.content === 'string'
    && file.content.length <= MAX_FILE_LENGTH;
}

/** Finds passages for the last question. A short follow-up is searched with the question before it. */
export async function findPassages(retriever: Retriever, questions: string[]): Promise<Passage[]> {
  const last = questions[questions.length - 1];
  const words = tokenize(retriever.knowledge.inBangla(last)).length;
  const found = await retriever.search(last);
  if (found.length || questions.length < 2 || words === 0 || words > 3) return found;
  return retriever.search(`${questions[questions.length - 2]} ${last}`);
}

export const createChatHandler = (retriever: Retriever) => async (req: Request, res: Response) => {
  const body = req.body as ChatRequestBody;
  if (!Array.isArray(body?.messages)
    || body.messages.length === 0
    || body.messages.length > MAX_MESSAGES
    || !body.messages.every(isChatMessage)) {
    return res.status(400).json({ error: 'বার্তার তথ্য সঠিক নয়।' });
  }

  const messages = body.messages as ChatMessage[];
  const totalLength = messages.reduce((total, message) => total + message.content.length, 0);
  if (totalLength > MAX_CONVERSATION_LENGTH) {
    return res.status(413).json({ error: 'কথোপকথনটি অনেক বড়। নতুন চ্যাট শুরু করুন।' });
  }
  const last = messages[messages.length - 1];
  if (last.role !== 'user') {
    return res.status(400).json({ error: 'শেষ বার্তাটি ব্যবহারকারীর হতে হবে।' });
  }

  const config = modelConfig();
  if (!config) {
    return res.status(503).json({ error: 'সার্ভারে কোনো মডেল যুক্ত করা নেই। BANGLABOT_ENDPOINT অথবা GPT_API_KEY দিন।' });
  }

  let passages: Passage[] = [];
  let content = last.content;
  if (body.file !== undefined) {
    if (!isUploadedTextFile(body.file)) {
      return res.status(400).json({ error: 'শুধু ৫০,০০০ অক্ষরের মধ্যে টেক্সট ফাইল দেওয়া যাবে।' });
    }

    content += `\n\nলেখা:\n${body.file.name}: ${body.file.content}`;
  } else {
    const questions = messages.filter(({ role }) => role === 'user').map(message => message.content);
    passages = await findPassages(retriever, questions).catch(error => {
      console.error('Search error:', error instanceof Error ? error.message : 'unknown');
      return [];
    });
    content = withPassages(content, passages);
  }

  try {
    const text = await callModel(config, SYSTEM_PROMPT, [...messages.slice(0, -1), { role: 'user', content }]);
    const sources = [...new Map(passages.map(({ title, url }) => [url, { title, url }])).values()];
    return res.json({ text, sources });
  } catch (error) {
    // The full error object holds the API key, so only its message is logged.
    console.error('Chat service error:', error instanceof Error ? error.message : 'unknown');
    return res.status(502).json({ error: 'মডেল থেকে উত্তর পাওয়া যায়নি। পরে আবার চেষ্টা করুন।' });
  }
};
