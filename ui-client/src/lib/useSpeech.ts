import { useEffect, useRef, useState } from 'react';

interface RecognitionEvent {
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
}

interface Recognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  abort: () => void;
  stop: () => void;
}

const getConstructor = () => {
  const speechWindow = window as Window & {
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
  };
  return speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition;
};

/** Bengali dictation. `onText` receives everything heard so far in this take. */
export function useSpeech(onText: (text: string) => void, onError: (message: string) => void) {
  const [listening, setListening] = useState(false);
  const active = useRef<Recognition | null>(null);
  const supported = Boolean(getConstructor());

  const cancel = () => {
    const recognition = active.current;
    active.current = null;
    if (recognition) {
      recognition.onresult = null;
      recognition.onerror = null;
      recognition.onend = null;
      recognition.abort();
    }
    setListening(false);
  };

  useEffect(() => cancel, []);

  const toggle = () => {
    if (active.current) {
      active.current.stop();
      return;
    }
    const Constructor = getConstructor();
    if (!Constructor) return;
    const recognition = new Constructor();
    recognition.lang = 'bn-BD';
    recognition.interimResults = true;
    recognition.continuous = true;
    recognition.onresult = event => {
      onText(Array.from(event.results).map(result => result[0].transcript.trim()).join(' '));
    };
    recognition.onerror = event => {
      if (event.error === 'aborted') return;
      onError(event.error === 'not-allowed'
        ? 'ব্রাউজারে মাইক্রোফোনের অনুমতি দিন।'
        : 'কথা বোঝা যায়নি। আবার বলুন।');
    };
    recognition.onend = () => {
      active.current = null;
      setListening(false);
    };
    try {
      recognition.start();
      active.current = recognition;
      setListening(true);
    } catch {
      onError('মাইক্রোফোন চালু করা যায়নি।');
    }
  };

  return { supported, listening, toggle, cancel };
}
