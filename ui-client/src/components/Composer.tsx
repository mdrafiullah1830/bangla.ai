import { ChangeEvent, FormEvent, KeyboardEvent, useLayoutEffect, useRef, useState } from 'react';
import { Attachment } from '../lib/types';
import { useSpeech } from '../lib/useSpeech';
import Icon from './Icon';

interface Props {
  draft: string;
  onDraft: (text: string) => void;
  onSend: (text: string, file?: Attachment) => void;
  onStop: () => void;
  onError: (message: string) => void;
  pending: boolean;
}

const MAX_FILE_BYTES = 50_000;

const Composer = ({ draft, onDraft, onSend, onStop, onError, pending }: Props) => {
  const [file, setFile] = useState<Attachment>();
  const textRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const beforeSpeech = useRef('');
  const speech = useSpeech(
    heard => onDraft([beforeSpeech.current, heard].filter(Boolean).join(' ')),
    onError,
  );
  const canSend = Boolean(draft.trim() || file) && !pending;

  useLayoutEffect(() => {
    const area = textRef.current;
    if (!area) return;
    area.style.height = 'auto';
    area.style.height = `${area.scrollHeight}px`;
  }, [draft]);

  const submit = () => {
    if (!canSend) return;
    speech.cancel();
    onSend(draft.trim() || 'এই ফাইলটি সংক্ষেপে বুঝিয়ে দিন', file);
    setFile(undefined);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Bengali keyboards confirm a word with Enter, and on touch keyboards Enter means a new line.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return;
    if (window.matchMedia('(pointer: coarse)').matches) return;
    event.preventDefault();
    submit();
  };

  const onFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const chosen = event.target.files?.[0];
    event.target.value = '';
    if (!chosen) return;
    if (chosen.size > MAX_FILE_BYTES) {
      onError('ফাইলটি ৫০ KB-এর বেশি। ছোট টেক্সট ফাইল দিন।');
      return;
    }
    try {
      setFile({ name: chosen.name, content: await chosen.text() });
      textRef.current?.focus();
    } catch {
      onError('ফাইলটি পড়া যায়নি। আবার চেষ্টা করুন।');
    }
  };

  const toggleMic = () => {
    beforeSpeech.current = draft.trim();
    speech.toggle();
  };

  return (
    <form
      className={`composer ${speech.listening ? 'is-listening' : ''}`}
      onSubmit={(event: FormEvent) => { event.preventDefault(); submit(); }}
    >
      {file && (
        <div className="file-chip">
          <Icon name="file" />
          <span>{file.name}</span>
          <button type="button" onClick={() => setFile(undefined)} aria-label="ফাইল সরান"><Icon name="close" /></button>
        </div>
      )}
      <textarea
        ref={textRef}
        id="message"
        rows={1}
        value={draft}
        onChange={event => onDraft(event.target.value)}
        onKeyDown={onKeyDown}
        placeholder={speech.listening ? 'শুনছি, বলুন…' : 'যা খুশি জিজ্ঞেস করুন'}
        aria-label="আপনার বার্তা"
      />
      <div className="composer-row">
        <input
          ref={fileRef}
          id="file"
          type="file"
          hidden
          accept=".txt,.md,.csv,.json,text/plain,text/markdown,text/csv,application/json"
          onChange={onFile}
        />
        <button type="button" className="icon-button" onClick={() => fileRef.current?.click()} aria-label="টেক্সট ফাইল যোগ করুন" title="টেক্সট ফাইল যোগ করুন">
          <Icon name="plus" />
        </button>
        <span className="spacer" />
        {speech.supported && (
          <button type="button" className="icon-button mic" onClick={toggleMic} aria-pressed={speech.listening} aria-label={speech.listening ? 'শোনা থামান' : 'বলে লিখুন'} title="বলে লিখুন">
            {speech.listening ? <span className="wave"><i /><i /><i /><i /></span> : <Icon name="mic" />}
          </button>
        )}
        {pending ? (
          <button type="button" className="send" onClick={onStop} aria-label="উত্তর থামান"><span className="stop" /></button>
        ) : (
          <button type="submit" className="send" disabled={!canSend} aria-label="পাঠান"><Icon name="send" /></button>
        )}
      </div>
    </form>
  );
};

export default Composer;
