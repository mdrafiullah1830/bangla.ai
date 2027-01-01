import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import Composer from './components/Composer';
import Home from './components/Home';
import Icon from './components/Icon';
import Scene, { timeOfDay } from './components/Scene';
import Sidebar from './components/Sidebar';
import Thread from './components/Thread';
import { askBot, IS_DEMO } from './lib/api';
import { loadChats, loadTheme, saveChats, saveTheme, Theme } from './lib/store';
import { Attachment, Chat, Message, newId } from './lib/types';

const isNarrow = () => window.matchMedia('(max-width: 860px)').matches;
const systemTheme = (): Theme =>
  window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
const shortTitle = (text: string) => {
  const line = text.replace(/\s+/g, ' ').trim();
  return line.length > 42 ? `${line.slice(0, 40).trim()}…` : line;
};

const App = () => {
  const [chats, setChats] = useState(loadChats);
  const [currentId, setCurrentId] = useState<string | null>(null);
  const [draft, setDraft] = useState('');
  const [pendingIds, setPendingIds] = useState<string[]>([]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [freshId, setFreshId] = useState<string>();
  const [sidebarOpen, setSidebarOpen] = useState(() => !isNarrow());
  const [theme, setTheme] = useState<Theme>(() => loadTheme() ?? systemTheme());
  const [toast, setToast] = useState<{ text: string; undo?: () => void } | null>(null);
  const [hour, setHour] = useState(() => new Date().getHours());
  const requests = useRef(new Map<string, AbortController>());

  const current = chats.find(chat => chat.id === currentId);
  const pending = currentId !== null && pendingIds.includes(currentId);
  const time = theme === 'dark' ? 'night' : timeOfDay(hour);

  useEffect(() => saveChats(chats), [chats]);

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', theme === 'dark' ? '#121314' : '#ffffff');
  }, [theme]);

  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = () => { if (!loadTheme()) setTheme(systemTheme()); };
    media.addEventListener('change', onChange);
    const clock = setInterval(() => setHour(new Date().getHours()), 60_000);
    return () => {
      media.removeEventListener('change', onChange);
      clearInterval(clock);
    };
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 6000);
    return () => clearTimeout(timer);
  }, [toast]);

  const closeOnNarrow = () => { if (isNarrow()) setSidebarOpen(false); };

  const openChat = (id: string | null) => {
    setCurrentId(id);
    setFreshId(undefined);
    setDraft('');
    closeOnNarrow();
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') closeOnNarrow();
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setSidebarOpen(true);
        requestAnimationFrame(() => document.getElementById('search')?.focus());
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const ask = async (chatId: string, messages: Message[]) => {
    const controller = new AbortController();
    requests.current.set(chatId, controller);
    setPendingIds(ids => [...ids, chatId]);
    setErrors(({ [chatId]: _old, ...rest }) => rest);
    try {
      const text = await askBot(messages, controller.signal);
      const answer: Message = { id: newId(), role: 'assistant', content: text };
      setChats(all => all.map(chat => chat.id === chatId
        ? { ...chat, updatedAt: Date.now(), messages: [...messages, answer] }
        : chat));
      setFreshId(answer.id);
    } catch (error) {
      const message = controller.signal.aborted
        ? 'উত্তর থামানো হয়েছে।'
        : error instanceof Error ? error.message : 'বার্তা পাঠানো যায়নি। আবার চেষ্টা করুন।';
      setErrors(all => ({ ...all, [chatId]: message }));
    } finally {
      requests.current.delete(chatId);
      setPendingIds(ids => ids.filter(id => id !== chatId));
    }
  };

  const send = (text: string, file?: Attachment) => {
    if (pending) return;
    const message: Message = { id: newId(), role: 'user', content: text, ...(file ? { file } : {}) };
    const messages = [...(current?.messages ?? []), message];
    const id = current?.id ?? newId();
    const updatedAt = Date.now();
    setChats(all => current
      ? all.map(chat => chat.id === id ? { ...chat, updatedAt, messages } : chat)
      : [...all, { id, title: shortTitle(text), updatedAt, messages }]);
    setCurrentId(id);
    setDraft('');
    setFreshId(undefined);
    void ask(id, messages);
  };

  /** Keeps the chat up to its last question, optionally reworded, and asks again. */
  const resend = (messages: Message[]) => {
    if (!current || pending) return;
    setChats(all => all.map(chat => chat.id === current.id ? { ...chat, messages } : chat));
    setFreshId(undefined);
    void ask(current.id, messages);
  };

  const retry = () => {
    if (!current) return;
    const last = current.messages.map(message => message.role).lastIndexOf('user');
    if (last >= 0) resend(current.messages.slice(0, last + 1));
  };

  const edit = (message: Message, content: string) => {
    if (!current) return;
    const index = current.messages.findIndex(({ id }) => id === message.id);
    resend([...current.messages.slice(0, index), { ...message, content }]);
  };

  const remove = (id: string) => {
    const chat = chats.find(item => item.id === id);
    if (!chat) return;
    requests.current.get(id)?.abort();
    setChats(all => all.filter(item => item.id !== id));
    if (currentId === id) setCurrentId(null);
    setToast({ text: 'চ্যাটটি মোছা হয়েছে', undo: () => setChats(all => [...all, chat]) });
  };

  const onRevealed = useCallback(() => setFreshId(undefined), []);

  const composer = (
    <Composer
      key={currentId ?? 'home'}
      draft={draft}
      onDraft={setDraft}
      onSend={send}
      onStop={() => currentId && requests.current.get(currentId)?.abort()}
      onError={text => setToast({ text })}
      pending={pending}
    />
  );

  return (
    <div className={`app ${sidebarOpen ? 'sidebar-open' : ''}`}>
      <Sidebar
        chats={chats}
        currentId={currentId}
        open={sidebarOpen}
        theme={theme}
        onClose={() => setSidebarOpen(false)}
        onNew={() => openChat(null)}
        onPick={openChat}
        onRename={(id, title) => setChats(all => all.map(chat => chat.id === id ? { ...chat, title } : chat))}
        onDelete={remove}
        onTheme={() => {
          const next = theme === 'dark' ? 'light' : 'dark';
          saveTheme(next);
          setTheme(next);
        }}
      />
      <div className="scrim" onClick={() => setSidebarOpen(false)} />

      <main className={current ? 'in-chat' : 'at-home'} data-time={time}>
        {!current && <Scene />}
        <header>
          {!sidebarOpen && (
            <button type="button" className="icon-button" onClick={() => setSidebarOpen(true)} aria-label="তালিকা দেখান"><Icon name="sidebar" /></button>
          )}
          <span className="chat-title">{current?.title}</span>
          {IS_DEMO && <span className="demo-tag">ডেমো</span>}
          {current && (
            <button type="button" className="icon-button" onClick={() => openChat(null)} aria-label="নতুন চ্যাট" title="নতুন চ্যাট"><Icon name="compose" /></button>
          )}
        </header>

        {current ? (
          <>
            <Thread
              key={current.id}
              messages={current.messages}
              pending={pending}
              error={errors[current.id]}
              freshId={freshId}
              onRevealed={onRevealed}
              onRetry={retry}
              onEdit={edit}
            />
            <div className="dock">
              {composer}
              <p>বাংলাবট ভুল করতে পারে। জরুরি তথ্য যাচাই করে নিন।</p>
            </div>
          </>
        ) : (
          <Home hour={hour} onAsk={send}>{composer}</Home>
        )}
      </main>

      {toast && (
        <div className="toast" role="status">
          {toast.text}
          {toast.undo && <button type="button" onClick={() => { toast.undo?.(); setToast(null); }}>ফিরিয়ে আনুন</button>}
        </div>
      )}
    </div>
  );
};

export default App;
