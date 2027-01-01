import { ReactNode, useState } from 'react';

function greeting(hour: number) {
  if (hour >= 5 && hour < 11) return 'শুভ সকাল';
  if (hour >= 11 && hour < 16) return 'শুভ দুপুর';
  if (hour >= 16 && hour < 18) return 'শুভ বিকেল';
  if (hour >= 18 && hour < 21) return 'শুভ সন্ধ্যা';
  return 'শুভ রাত্রি';
}

const TOPICS = [
  { name: 'ইতিহাস', ask: ['ভাষা আন্দোলন কেন হয়েছিল?', 'মুক্তিযুদ্ধের ১১টি সেক্টর কী ছিল?', 'প্রাচীন বাংলার জনপদগুলো কী কী?'] },
  { name: 'লেখালেখি', ask: ['স্কুলে ছুটির জন্য একটি আবেদনপত্র লিখে দিন', 'চাকরির জন্য একটি ইমেইল লিখে দিন', 'বন্ধুর জন্মদিনের শুভেচ্ছা লিখে দিন'] },
  { name: 'ভ্রমণ', ask: ['তিন দিনের কক্সবাজার ভ্রমণের পরিকল্পনা করে দিন', 'সুন্দরবন ঘোরার ভালো সময় কখন?', 'সিলেটে কী কী দেখার আছে?'] },
  { name: 'আইন ও সেবা', ask: ['বাংলাদেশের সংবিধান কী?', 'জাতীয় পরিচয়পত্র হারালে কী করব?', 'শ্রমিকের মূল অধিকারগুলো কী?'] },
  { name: 'কৃষি', ask: ['আমন ধান কখন রোপণ করতে হয়?', 'ছাদে টমেটো চাষ করব কীভাবে?', 'জৈব সার বানানোর নিয়ম কী?'] },
];

interface Props {
  hour: number;
  onAsk: (question: string) => void;
  children: ReactNode;
}

const Home = ({ hour, onAsk, children }: Props) => {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <div className="home">
      <div className="greeting">
        <h1>{greeting(hour)}</h1>
        <p>আজ কী জানতে চান?</p>
      </div>
      <div className="home-dock">
        {children}
        <div className="topics">
          {TOPICS.map((topic, i) => (
            <button key={topic.name} type="button" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}>
              {topic.name}
            </button>
          ))}
        </div>
        {open !== null && (
          <div className="asks" key={open}>
            {TOPICS[open].ask.map(question => (
              <button key={question} type="button" onClick={() => onAsk(question)}>{question}</button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default Home;
