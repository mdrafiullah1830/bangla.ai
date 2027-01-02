import axios from 'axios';
import { ChatMessage } from './types';

interface ModelConfig {
  url: string;
  model: string;
  key?: string;
  /** Extra request fields that only the own model's server understands. */
  extra?: object;
}

/** BanglaBot's own model when its address is set, otherwise GPT. Null when neither is set up. */
export function modelConfig(): ModelConfig | null {
  const own = process.env.BANGLABOT_ENDPOINT;
  if (own) {
    return {
      url: own,
      model: process.env.BANGLABOT_MODEL || 'banglabot',
      key: process.env.BANGLABOT_API_KEY || undefined,
      // The model is tested without a thinking step. vLLM and llama.cpp read this field.
      extra: { chat_template_kwargs: { enable_thinking: false } },
    };
  }
  if (!process.env.GPT_API_KEY) return null;
  return {
    url: process.env.GPT_ENDPOINT || 'https://api.openai.com/v1/chat/completions',
    model: process.env.GPT_MODEL || 'gpt-4o-mini',
    key: process.env.GPT_API_KEY,
  };
}

/** Calls any server with an OpenAI-style chat API (OpenAI, vLLM, llama.cpp, Ollama). */
export async function callModel(config: ModelConfig, system: string, messages: ChatMessage[]): Promise<string> {
  const response = await axios.post<{ choices?: { message?: { content?: string | null } }[] }>(
    config.url,
    {
      model: config.model,
      messages: [{ role: 'system', content: system }, ...messages],
      temperature: 0.3,
      max_tokens: Number(process.env.MAX_ANSWER_TOKENS) || 1000,
      ...config.extra,
    },
    {
      headers: config.key ? { Authorization: `Bearer ${config.key}` } : {},
      timeout: Number(process.env.MODEL_TIMEOUT_MS) || 120_000,
    },
  );
  const text = response.data.choices?.[0]?.message?.content?.trim();
  if (!text) throw new Error('The model returned an empty answer');
  return text;
}
