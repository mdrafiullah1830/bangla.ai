import { demoChats } from './demo';
import { IS_DEMO } from './api';
import { Chat } from './types';

const CHATS_KEY = IS_DEMO ? 'banglabot.demo.v1' : 'banglabot.chats.v1';
const THEME_KEY = 'banglabot.theme';

export type Theme = 'light' | 'dark';

export function loadChats(): Chat[] {
  try {
    const saved = localStorage.getItem(CHATS_KEY);
    if (saved) {
      const parsed = JSON.parse(saved);
      if (Array.isArray(parsed)) return parsed;
    }
  } catch { /* storage blocked or damaged: start fresh */ }
  return IS_DEMO ? demoChats() : [];
}

export function saveChats(chats: Chat[]) {
  try {
    localStorage.setItem(CHATS_KEY, JSON.stringify(chats));
  } catch { /* storage full or blocked: chats stay in memory */ }
}

export function loadTheme(): Theme | null {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    return saved === 'light' || saved === 'dark' ? saved : null;
  } catch {
    return null;
  }
}

export function saveTheme(theme: Theme) {
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch { /* not critical */ }
}
