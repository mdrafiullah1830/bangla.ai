import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Message } from '../lib/types';
import Icon, { Mark } from './Icon';
import Markdown, { CopyButton } from './Markdown';

interface Props {
  messages: Message[];
  pending: boolean;
  error?: string;
  freshId?: string;
  onRevealed: () => void;
  onRetry: () => void;
  onEdit: (message: Message, text: string) => void;
}

/** Writes a new answer out a few words at a time. */
const Reveal = ({ text, onStep, onDone }: { text: string; onStep: () => void; onDone: () => void }) => {
  const words = useRef(text.split(/(?<=\s)/)).current;
  const [count, setCount] = useState(() =>
    window.matchMedia('(prefers-reduced-motion: reduce)').matches ? words.length : 1);
  const done = count >= words.length;

  useEffect(() => {
    if (done) {
      onDone();
      return;
    }
    const timer = setTimeout(() => setCount(n => n + Math.max(1, Math.round(words.length / 90))), 28);
    return () => clearTimeout(timer);
  }, [count, done, onDone, words.length]);

  useLayoutEffect(onStep, [count, onStep]);
  return <Markdown text={words.slice(0, count).join('')} />;
};

const UserMessage = ({ message, locked, onEdit }: { message: Message; locked: boolean; onEdit: Props['onEdit'] }) => {
  const [text, setText] = useState<string | null>(null);
  if (text !== null) {
    return (
      <form
        className="edit-box"
        onSubmit={event => {
          event.preventDefault();
          if (!text.trim() || locked) return;
          onEdit(message, text.trim());
          setText(null);
        }}
      >
        <textarea autoFocus rows={3} value={text} onChange={event => setText(event.target.value)} aria-label="বার্তা বদলান" />
        <div>
          <button type="button" className="text-button" onClick={() => setText(null)}>বাতিল</button>
          <button type="submit" className="text-button primary" disabled={!text.trim() || locked}>আবার পাঠান</button>
        </div>
      </form>
    );
  }
  return (
    <>
      <div className="bubble">
        {message.file && <div className="file-chip"><Icon name="file" /><span>{message.file.name}</span></div>}
        <p>{message.content}</p>
      </div>
      <div className="actions">
        <CopyButton text={message.content} />
        <button type="button" className="icon-button small" disabled={locked} onClick={() => setText(message.content)} aria-label="বার্তা বদলান" title="বার্তা বদলান">
          <Icon name="edit" />
        </button>
      </div>
    </>
  );
};

const Thread = ({ messages, pending, error, freshId, onRevealed, onRetry, onEdit }: Props) => {
  const scroller = useRef<HTMLDivElement>(null);
  const pinned = useRef(true);
  const [away, setAway] = useState(false);

  const follow = useCallback(() => {
    const box = scroller.current;
    if (box && pinned.current) box.scrollTop = box.scrollHeight;
  }, []);

  const lastRole = messages[messages.length - 1]?.role;
  useLayoutEffect(() => {
    if (lastRole === 'user') pinned.current = true;
    follow();
  }, [messages.length, lastRole, pending, error, follow]);

  const onScroll = () => {
    const box = scroller.current;
    if (!box) return;
    const near = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
    pinned.current = near;
    setAway(!near);
  };

  return (
    <div className="thread-wrap">
      <div className="thread" ref={scroller} onScroll={onScroll} tabIndex={0} role="region" aria-label="কথোপকথন">
        <div className="thread-inner">
          {messages.map((message, i) => message.role === 'user' ? (
            <article className="message user" key={message.id}>
              <UserMessage message={message} locked={pending} onEdit={onEdit} />
            </article>
          ) : (
            <article className="message bot" key={message.id}>
              <Mark />
              <div className="answer">
                {message.id === freshId
                  ? <Reveal text={message.content} onStep={follow} onDone={onRevealed} />
                  : <Markdown text={message.content} />}
                {message.id !== freshId && message.sources && (
                  <p className="sources">
                    <span>সূত্র:</span>
                    {message.sources.map(({ title, url }) => (
                      <a key={url} href={url} target="_blank" rel="noreferrer">
                        {title}{url.includes('wikipedia.org') && ' (উইকিপিডিয়া)'}
                      </a>
                    ))}
                  </p>
                )}
                {message.id !== freshId && (
                  <div className="actions">
                    <CopyButton text={message.content} />
                    {i === messages.length - 1 && (
                      <button type="button" className="icon-button small" onClick={onRetry} aria-label="আবার উত্তর দিন" title="আবার উত্তর দিন">
                        <Icon name="retry" />
                      </button>
                    )}
                  </div>
                )}
              </div>
            </article>
          ))}
          {pending && (
            <div className="message bot" role="status"><Mark thinking /><span className="thinking">ভাবছি</span></div>
          )}
          {error && !pending && (
            <div className="failure" role="alert">
              <p>{error}</p>
              <button type="button" className="text-button" onClick={onRetry}>আবার চেষ্টা করুন</button>
            </div>
          )}
        </div>
      </div>
      {away && (
        <button
          type="button"
          className="jump"
          aria-label="শেষ বার্তায় যান"
          onClick={() => scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' })}
        >
          <Icon name="down" />
        </button>
      )}
    </div>
  );
};

export default Thread;
