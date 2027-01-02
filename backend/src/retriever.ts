import path from 'path';
import { findRoot, Knowledge, Passage, tokenize } from './knowledge';
import { SemanticIndex } from './semantic';

const CANDIDATES = 50;
const PASSAGES = 3;
// Measured on test questions: unrelated questions mostly stay below this.
const MIN_SIMILARITY = 0.85;
const MEANING_WEIGHT = 20;

/** Finds the passages for a question by shared words and, when an index is given, also by meaning. */
export class Retriever {
  constructor(readonly knowledge: Knowledge, private semantic?: SemanticIndex) {}

  async search(question: string): Promise<Passage[]> {
    if (!this.semantic) return this.knowledge.search(question);
    const text = this.knowledge.inBangla(question);
    if (this.knowledge.isTask(question) || !tokenize(text).length) return [];

    const similarity = await this.semantic.similarities(text);
    const close = [...similarity.keys()].sort((a, b) => similarity[b] - similarity[a]).slice(0, CANDIDATES);
    const floor = similarity[close[close.length - 1]];
    const scores = new Map(close.map(index => [index, { score: (similarity[index] - floor) * MEANING_WEIGHT, coverage: 0 }]));
    const byWords = this.knowledge.rank(question, CANDIDATES);
    for (const { index, coverage, score } of byWords) {
      const entry = scores.get(index) ?? { score: 0, coverage: 0 };
      scores.set(index, { score: entry.score + coverage * score / byWords[0].score, coverage });
    }
    return [...scores]
      .sort((a, b) => b[1].score - a[1].score)
      .slice(0, PASSAGES)
      .filter(([index]) => similarity[index] >= MIN_SIMILARITY)
      .map(([index, { coverage }]) => ({ ...this.knowledge.passage(index), coverage }));
  }
}

/** Search by meaning is on when SEMANTIC_DIR names the folder for its index. */
export async function createRetriever(knowledge: Knowledge): Promise<Retriever> {
  const folder = process.env.SEMANTIC_DIR;
  if (!folder) return new Retriever(knowledge);
  return new Retriever(knowledge, await SemanticIndex.create(knowledge.texts(), path.resolve(findRoot(), folder)));
}
