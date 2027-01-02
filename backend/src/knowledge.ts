import fs from 'fs';
import path from 'path';
import { BANGLISH_TASK, BanglishIndex, isBanglish } from './banglish';

export interface Source {
  title: string;
  url: string;
}

export interface Passage extends Source {
  text: string;
  /** Share of the question's meaning-bearing words found in the passage, 0 to 1. */
  coverage: number;
}

interface Article extends Source {
  text: string;
}

const CHUNK_CHARS = 700;
const K1 = 1.2;
const B = 0.6;
const TITLE_WEIGHT = 3;
const TITLE_BONUS = 0.5;
const LEAD_BONUS = 1.2;
export const MIN_COVERAGE = 0.75;

const STOPWORDS = new Set((
  'কি কী কে কার কারা কোন কোনো কোনটি কোথায় কখন কবে কেন কেমন কত কতটি কীভাবে কিভাবে কাকে বলে বলা হয় হয়ে হয়েছে হয়েছিল হলো হল হচ্ছে হবে হতে '
  + 'ছিল ছিলেন আছে আছেন করা করে করেন করতে করো কর করুন করেছে করেছিল করার দাও দিন দেন দেয় দিয়ে বলো বলুন বল বলতে বোঝায় জানাও জানান জানতে চাই '
  + 'এবং ও আর বা অথবা কিন্তু তবে যে যা যার যদি তা তার তারা এই এটা এটি সেই সেটা ঐ ওই একটি একটা এক এর থেকে জন্য সম্পর্কে নিয়ে মধ্যে সঙ্গে সাথে '
  + 'আমি আমার আমাকে আমরা আমাদের তুমি তোমার আপনি আপনার কিছু সব খুব নাম না নেই নয় মানে বিষয়ে '
  + 'হ্যালো হাই সালাম আসসালামু আলাইকুম নমস্কার ধন্যবাদ আছো শুভ সকাল সংক্ষেপে প্রসঙ্গে জানা যায় '
  + 'the a an of in is are was were what who when where how why and or to for'
).normalize('NFC').split(' '));

// Longest first, so that only the whole ending is removed.
const SUFFIXES = ['গুলোতে', 'গুলোকে', 'গুলির', 'গুলোর', 'সমূহের', 'গুলো', 'গুলি', 'সমূহ', 'দেরকে', 'য়ের', 'টিকে', 'টির', 'টার',
  'দের', 'েরা', 'ের', 'টি', 'টা', 'কে', 'তে', 'রা', 'য়', 'র', 'ে'].map(s => s.normalize('NFC'));

function stem(word: string) {
  for (const suffix of SUFFIXES) {
    if (word.length - suffix.length >= 3 && word.endsWith(suffix)) return word.slice(0, -suffix.length);
  }
  return word;
}

export function tokenize(text: string): string[] {
  const words = text.normalize('NFC').toLowerCase()
    .replace(/[\u200c\u200d]/g, '')
    .replace(/[০-৯]/g, digit => String(digit.charCodeAt(0) - 0x09e6))
    .match(/[\p{L}\p{M}\p{N}]+/gu) ?? [];
  return words.filter(word => !STOPWORDS.has(word)).map(stem);
}

// Requests to write, translate or calculate something need no article.
const TASK = new RegExp('(লিখে|লেখে|বানিয়ে|সাজিয়ে|তৈরি করে|করে)\\s*(দাও|দিন|দেন)|কবিতা লেখ|অনুবাদ কর|translate|write'.normalize('NFC'), 'iu');

const HOME_TERMS = new Set(tokenize('বাংলা বাংলাদেশ বাংলাদেশের বাংলার'));

/** Everyday names of articles that have a formal title. */
const ALIASES: Record<string, string> = { 'বাংলাদেশের স্বাধীনতা যুদ্ধ': 'মুক্তিযুদ্ধ' };

/** Groups whole sentences into passages of about CHUNK_CHARS. */
export function chunk(text: string): string[] {
  const chunks: string[] = [];
  let current = '';
  for (const sentence of text.split(/(?<=[।॥?!])\s+|\n+/)) {
    const part = sentence.trim();
    if (!part) continue;
    if (current && current.length + part.length > CHUNK_CHARS) {
      chunks.push(current);
      current = '';
    }
    current = current ? `${current} ${part}` : part;
    while (current.length > 2 * CHUNK_CHARS) {
      chunks.push(current.slice(0, CHUNK_CHARS));
      current = current.slice(CHUNK_CHARS);
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

export class Knowledge {
  private passages: (Source & { text: string })[] = [];
  /** The names of each passage's article, as words. */
  private titles: string[][][] = [];
  /** Number of passages in the article, and whether this is its first one. */
  private places: { lead: boolean; parts: number }[] = [];
  private lengths: number[] = [];
  /** term -> [passage, count, passage, count, ...] */
  private postings = new Map<string, number[]>();
  private averageLength = 1;
  private banglish: BanglishIndex;

  constructor(articles: Article[]) {
    for (const { title, url, text } of articles) {
      const names = [title, ALIASES[title]].filter(Boolean).map(name => tokenize(name).filter(term => !HOME_TERMS.has(term)));
      const titleTokens = new Set([...tokenize(title), ...names.flat()]);
      const parts = chunk(text);
      for (const [position, part] of parts.entries()) {
        const index = this.passages.push({ title, url, text: part }) - 1;
        this.titles.push(names);
        this.places.push({ lead: position === 0, parts: parts.length });
        const counts = new Map<string, number>();
        const tokens = tokenize(part);
        for (const token of tokens) counts.set(token, (counts.get(token) ?? 0) + 1);
        for (const token of titleTokens) counts.set(token, (counts.get(token) ?? 0) + TITLE_WEIGHT);
        for (const [token, count] of counts) {
          const list = this.postings.get(token);
          if (list) list.push(index, count);
          else this.postings.set(token, [index, count]);
        }
        this.lengths.push(tokens.length);
      }
    }
    if (this.lengths.length) {
      this.averageLength = this.lengths.reduce((a, b) => a + b, 0) / this.lengths.length || 1;
    }
    this.banglish = new BanglishIndex([...this.postings].map(([term, list]) => [term, list.length / 2]), stem);
  }

  get size() {
    return this.passages.length;
  }

  private idf(documents: number) {
    return Math.log(1 + (this.size - documents + 0.5) / (documents + 0.5));
  }

  /** True for a request to write, translate or calculate, which needs no article. */
  isTask(question: string) {
    return TASK.test(question.normalize('NFC')) || (isBanglish(question) && BANGLISH_TASK.test(question));
  }

  passage(index: number) {
    return this.passages[index];
  }

  /** The title and text of every passage, in index order. */
  texts() {
    return this.passages.map(({ title, text }) => `${title}: ${text}`);
  }

  /** The question's words in Bangla when it is typed in English letters, otherwise the question itself. */
  inBangla(question: string) {
    return isBanglish(question) ? this.banglish.translate(question).map(words => words[0] ?? '').join(' ').trim() : question;
  }

  /** BM25 search. Returns nothing when the best match covers too little of the question. */
  search(question: string, limit = 2, minCoverage = MIN_COVERAGE): Passage[] {
    const ranked = this.rank(question, limit);
    return ranked
      .filter(({ coverage, score }) => coverage >= minCoverage && score >= ranked[0].score * 0.6)
      .map(({ index, coverage }) => ({ ...this.passages[index], coverage }));
  }

  /** The best passages by shared words, without judging whether they are good enough. */
  rank(question: string, limit: number): { index: number; coverage: number; score: number }[] {
    if (this.isTask(question)) return [];
    // Each slot is one word of the question, with the Bangla words it may stand for.
    const slots = isBanglish(question)
      ? this.banglish.translate(question)
      : [...new Set(tokenize(question))].map(term => [term]);
    if (!slots.length || !this.size) return [];
    const scores = new Map<number, { score: number; matched: number }>();
    const weights = new Map<string, number>();
    let total = 0;
    for (const slot of slots) {
      const counts = new Map<number, number>();
      for (const term of slot) {
        const list = this.postings.get(term) ?? [];
        for (let i = 0; i < list.length; i += 2) counts.set(list[i], Math.max(counts.get(list[i]) ?? 0, list[i + 1]));
      }
      const idf = this.idf(counts.size);
      for (const term of slot) weights.set(term, idf);
      total += idf;
      for (const [index, count] of counts) {
        const norm = K1 * (1 - B + B * this.lengths[index] / this.averageLength);
        const entry = scores.get(index) ?? { score: 0, matched: 0 };
        entry.score += idf * (count * (K1 + 1)) / (count + norm);
        entry.matched += idf;
        scores.set(index, entry);
      }
    }
    // An article whose whole title is in the question is usually the one asked about. People leave
    // out "Bangla" and "Bangladesh". Among such articles, the longer one is usually the main one.
    for (const [index, entry] of scores) {
      const name = this.titles[index].find(words => words.length && words.every(term => weights.has(term)));
      if (!name) continue;
      const share = name.reduce((sum, term) => sum + weights.get(term)!, 0) / total;
      const { lead, parts } = this.places[index];
      entry.score *= (1 + share * (TITLE_BONUS + 0.1 * Math.log2(parts))) * (lead ? LEAD_BONUS : 1);
    }
    return [...scores].sort((a, b) => b[1].score - a[1].score).slice(0, limit)
      .map(([index, { score, matched }]) => ({ index, score, coverage: matched / total }));
  }
}

/** Reads articles, and law sections (which have an act title and a section or article number). */
function readArticles(file: string): Article[] {
  return fs.readFileSync(file, 'utf8').split('\n').filter(Boolean).flatMap(line => {
    const row = JSON.parse(line);
    const url = row.source_url;
    if (!url || !row.text) return [];
    if (row.act_title_bn) {
      const section = row.section_number_bn ? `, ধারা ${row.section_number_bn}` : '';
      return [{ title: `${row.act_title_bn}${section}${row.heading_bn ? ` (${row.heading_bn})` : ''}`, url, text: row.text }];
    }
    if (row.article_number) {
      return [{ title: `বাংলাদেশের সংবিধান, অনুচ্ছেদ ${row.article_number}${row.title ? ` (${row.title})` : ''}`, url, text: row.text }];
    }
    return row.split_group ? [{ title: row.split_group, url, text: row.text }] : [];
  });
}

/** Loads the collected articles. KNOWLEDGE_FILES (comma separated) replaces the default files,
 * and EXTRA_KNOWLEDGE_FILES adds to them (law text that stays out of this public repository). */
export function loadKnowledge(root = process.env.PROJECT_ROOT || findRoot()): Knowledge {
  const additions = path.join(root, 'corpus', 'additions');
  const files = process.env.KNOWLEDGE_FILES?.split(',').map(file => file.trim()).filter(Boolean) ?? [
    path.join(root, 'corpus', 'validated.jsonl'),
    ...(fs.existsSync(additions)
      ? fs.readdirSync(additions).filter(name => name.endsWith('.jsonl')).map(name => path.join(additions, name))
      : []),
  ];
  files.push(...(process.env.EXTRA_KNOWLEDGE_FILES?.split(',').map(file => file.trim()).filter(Boolean) ?? []));
  // An article in an earlier file wins over one with the same title in a later file.
  const seen = new Set<string>();
  const articles: Article[] = [];
  for (const file of files) {
    if (!fs.existsSync(file)) {
      console.warn(`Knowledge file not found: ${file}`);
      continue;
    }
    const fresh = readArticles(file).filter(({ title }) => !title.includes('দ্ব্যর্থতা নিরসন') && !seen.has(title));
    fresh.forEach(({ title }) => seen.add(title));
    articles.push(...fresh);
  }
  return new Knowledge(articles);
}

/** The repository root, both from backend/src (ts-node) and backend/dist/src (compiled). */
export function findRoot() {
  let folder = __dirname;
  while (path.basename(folder) !== 'backend' && path.dirname(folder) !== folder) folder = path.dirname(folder);
  return path.dirname(folder);
}
