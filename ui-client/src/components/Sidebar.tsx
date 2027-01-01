import { useState } from 'react';
import { Theme } from '../lib/store';
import { Chat } from '../lib/types';
import Icon, { Mark } from './Icon';

interface Props {
  chats: Chat[];
  currentId: string | null;
  open: boolean;
  theme: Theme;
  onClose: () => void;
  onNew: () => void;
  onPick: (id: string) => void;
  onRename: (id: string, title: string) => void;
  onDelete: (id: string) => void;
  onTheme: () => void;
}

function groupName(time: number) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const start = today.getTime();
  const day = 86_400_000;
  if (time >= start) return 'আজ';
  if (time >= start - day) return 'গতকাল';
  if (time >= start - 7 * day) return 'গত ৭ দিন';
  return 'আরও আগে';
}

const Sidebar = (props: Props) => {
  const { chats, currentId, open, theme, onClose, onNew, onPick, onRename, onDelete, onTheme } = props;
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<{ id: string; title: string } | null>(null);

  const needle = query.trim().toLowerCase();
  const found = [...chats]
    .sort((a, b) => b.updatedAt - a.updatedAt)
    .filter(chat => !needle
      || chat.title.toLowerCase().includes(needle)
      || chat.messages.some(message => message.content.toLowerCase().includes(needle)));
  const groups: { name: string; chats: Chat[] }[] = [];
  for (const chat of found) {
    const name = groupName(chat.updatedAt);
    const last = groups[groups.length - 1];
    if (last?.name === name) last.chats.push(chat);
    else groups.push({ name, chats: [chat] });
  }

  const saveTitle = () => {
    if (editing?.title.trim()) onRename(editing.id, editing.title.trim());
    setEditing(null);
  };

  return (
    <aside className="sidebar" aria-label="চ্যাটের তালিকা" {...(open ? {} : { inert: '' })}>
      <div className="sidebar-inner">
        <div className="sidebar-top">
          <Mark /><strong>বাংলাবট</strong>
          <button type="button" className="icon-button" onClick={onClose} aria-label="তালিকা লুকান"><Icon name="sidebar" /></button>
        </div>
        <button type="button" className="new-chat" onClick={onNew}><Icon name="compose" />নতুন চ্যাট</button>
        <label className="search">
          <Icon name="search" />
          <input id="search" type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="চ্যাট খুঁজুন" aria-label="চ্যাট খুঁজুন" />
        </label>
        <nav>
          {groups.map(group => (
            <section key={group.name}>
              <h2>{group.name}</h2>
              {group.chats.map(chat => (
                <div key={chat.id} className={`chat-row ${chat.id === currentId ? 'is-current' : ''}`}>
                  {editing?.id === chat.id ? (
                    <input
                      autoFocus
                      value={editing.title}
                      aria-label="চ্যাটের নাম"
                      onChange={event => setEditing({ id: chat.id, title: event.target.value })}
                      onBlur={saveTitle}
                      onKeyDown={event => {
                        if (event.nativeEvent.isComposing) return;
                        if (event.key === 'Enter') saveTitle();
                        if (event.key === 'Escape') { event.stopPropagation(); setEditing(null); }
                      }}
                    />
                  ) : (
                    <>
                      <button type="button" className="chat-link" aria-current={chat.id === currentId ? 'page' : undefined} onClick={() => onPick(chat.id)}>{chat.title}</button>
                      <span className="row-actions">
                        <button type="button" onClick={() => setEditing({ id: chat.id, title: chat.title })} aria-label={`নাম বদলান: ${chat.title}`}><Icon name="edit" /></button>
                        <button type="button" onClick={() => onDelete(chat.id)} aria-label={`মুছুন: ${chat.title}`}><Icon name="trash" /></button>
                      </span>
                    </>
                  )}
                </div>
              ))}
            </section>
          ))}
          {found.length === 0 && (
            <p className="nothing">{needle ? 'এই নামে কোনো চ্যাট নেই।' : 'আপনার চ্যাটগুলো এখানে জমা থাকবে।'}</p>
          )}
        </nav>
        <button type="button" className="theme" onClick={onTheme}>
          <Icon name={theme === 'dark' ? 'sun' : 'moon'} />{theme === 'dark' ? 'আলো জ্বালান' : 'আলো নেভান'}
        </button>
      </div>
    </aside>
  );
};

export default Sidebar;
