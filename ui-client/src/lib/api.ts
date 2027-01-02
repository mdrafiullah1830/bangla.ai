import { demoReply } from './demo';
import { Message, Source } from './types';

export const IS_DEMO = import.meta.env.MODE === 'demo';

// Kept under the backend limits: 50 messages, 50,000 characters each, 100,000 in total.
const MAX_MESSAGES = 40;
const MAX_MESSAGE_CHARS = 50_000;
const MAX_TOTAL_CHARS = 95_000;

export function buildRequest(messages: Message[]) {
  const last = messages[messages.length - 1];
  const file = last.file;
  let total = last.content.length + (file?.content.length ?? 0);
  const history: { role: Message['role']; content: string }[] = [
    { role: last.role, content: last.content },
  ];

  for (let i = messages.length - 2; i >= 0 && history.length < MAX_MESSAGES; i -= 1) {
    const { role, content, file: earlier } = messages[i];
    // The API only takes a file with the newest message, so earlier ones travel as text.
    const full = (earlier
      ? `${content}\n\nসংযুক্ত টেক্সট ফাইল (${earlier.name}):\n${earlier.content}`
      : content).slice(0, MAX_MESSAGE_CHARS);
    total += full.length;
    if (total > MAX_TOTAL_CHARS) break;
    history.unshift({ role, content: full });
  }

  return { messages: history, ...(file ? { file } : {}) };
}

export async function askBot(messages: Message[], signal: AbortSignal): Promise<{ text: string; sources: Source[] }> {
  if (IS_DEMO) return { text: await demoReply(messages[messages.length - 1].content, signal), sources: [] };

  let response: Response;
  try {
    response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(buildRequest(messages)),
      signal,
    });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new Error('সার্ভারে পৌঁছানো যাচ্ছে না। ইন্টারনেট সংযোগ দেখে আবার চেষ্টা করুন।');
  }

  const data = await response.json().catch(() => null) as { text?: string; error?: string; sources?: Source[] } | null;
  if (!response.ok) {
    throw new Error(data?.error || 'সার্ভার সাড়া দিচ্ছে না। ব্যাকএন্ড চালু আছে কি না দেখুন।');
  }
  const text = data?.text?.trim();
  if (!text) throw new Error('সার্ভার থেকে উত্তর পাওয়া যায়নি। আবার চেষ্টা করুন।');
  return { text, sources: (data?.sources ?? []).filter(({ url }) => /^https?:\/\//.test(url)) };
}
