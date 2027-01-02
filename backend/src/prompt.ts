import { Passage } from './knowledge';

// The fine-tuned model is trained and tested with exactly this text and this way of
// attaching a passage (training/answer.py). Change both together.
export const SYSTEM_PROMPT = 'তুমি বাংলাবট, বাংলাদেশের মানুষের জন্য একটি বাংলা সহায়ক। সহজ বাংলায় সংক্ষেপে উত্তর দাও। '
  + 'লেখা দেওয়া থাকলে শুধু সেই লেখা থেকে উত্তর দাও, শর্ত ও ব্যতিক্রম বাদ দিও না, '
  + 'আর উত্তর লেখায় না থাকলে সেটা বলো।';

export const withPassages = (question: string, passages: Passage[]) =>
  passages.length
    ? `${question}\n\nলেখা:\n${passages.map(passage => `${passage.title}: ${passage.text}`).join('\n\n')}`
    : question;
