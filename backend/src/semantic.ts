import { createHash } from 'crypto';
import fs from 'fs';
import path from 'path';

// multilingual-e5-small (MIT), 118 MB: finds a passage by meaning, also when it uses other words.
const MODEL = 'Xenova/multilingual-e5-small';
const SIZE = 384;
const MAX_CHARS = 900;
const KEY_BYTES = 12;
const BATCH = 8;

type Embed = (texts: string[]) => Promise<Float32Array>;

async function loadModel(folder: string): Promise<Embed> {
  // Loaded only when used: the package is optional and large.
  const { pipeline, env } = await import('@huggingface/transformers');
  env.cacheDir = folder;
  const extract = await pipeline('feature-extraction', MODEL, { dtype: 'q8' });
  return async texts => (await extract(texts, { pooling: 'mean', normalize: true })).data as Float32Array;
}

const keyOf = (text: string) => createHash('sha256').update(text).digest().subarray(0, KEY_BYTES);

export class SemanticIndex {
  private constructor(private vectors: Int8Array, private embed: Embed) {}

  /** Reads saved vectors from `folder` and works out only the missing ones. The first run takes minutes. */
  static async create(texts: string[], folder: string, embed?: Embed): Promise<SemanticIndex> {
    fs.mkdirSync(folder, { recursive: true });
    const model = embed ?? await loadModel(path.join(folder, 'model'));
    const file = path.join(folder, 'vectors.bin');
    const record = KEY_BYTES + SIZE;
    const saved = new Map<string, Buffer>();
    if (fs.existsSync(file)) {
      const data = fs.readFileSync(file);
      for (let at = 0; at + record <= data.length; at += record) {
        saved.set(data.toString('hex', at, at + KEY_BYTES), data.subarray(at + KEY_BYTES, at + record));
      }
      // A stopped run can leave half a record at the end.
      if (data.length % record) fs.truncateSync(file, data.length - (data.length % record));
    }

    const vectors = new Int8Array(texts.length * SIZE);
    const inputs = texts.map(text => `passage: ${text.slice(0, MAX_CHARS)}`);
    const missing: number[] = [];
    inputs.forEach((input, index) => {
      const found = saved.get(keyOf(input).toString('hex'));
      if (found) vectors.set(new Int8Array(found.buffer, found.byteOffset, SIZE), index * SIZE);
      else missing.push(index);
    });
    // Texts of similar length together, so that little work goes into padding.
    missing.sort((a, b) => inputs[a].length - inputs[b].length);
    for (let start = 0; start < missing.length; start += BATCH) {
      const batch = missing.slice(start, start + BATCH);
      const output = await model(batch.map(index => inputs[index]));
      const records = batch.map((index, n) => {
        const vector = Int8Array.from(output.subarray(n * SIZE, (n + 1) * SIZE), value => Math.round(value * 127));
        vectors.set(vector, index * SIZE);
        return Buffer.concat([keyOf(inputs[index]), Buffer.from(vector.buffer)]);
      });
      fs.appendFileSync(file, Buffer.concat(records));
      if (start % 2000 < BATCH) console.log(`Reading articles for search by meaning: ${start} of ${missing.length}`);
    }
    return new SemanticIndex(vectors, model);
  }

  /** How close each passage is to the question, in index order. */
  async similarities(question: string): Promise<Float32Array> {
    const query = await this.embed([`query: ${question}`]);
    const result = new Float32Array(this.vectors.length / SIZE);
    for (let index = 0; index < result.length; index += 1) {
      const offset = index * SIZE;
      let sum = 0;
      for (let i = 0; i < SIZE; i += 1) sum += this.vectors[offset + i] * query[i];
      result[index] = sum / 127;
    }
    return result;
  }
}
