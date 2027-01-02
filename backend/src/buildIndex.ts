import dotenv from 'dotenv';
import { loadKnowledge } from './knowledge';
import { createRetriever } from './retriever';

dotenv.config();

// Prepares the search index ahead of time, so that the server starts at once.
const knowledge = loadKnowledge();
createRetriever(knowledge).then(
  () => console.log(`Search is ready with ${knowledge.size} passages`),
  error => {
    console.error(error);
    process.exit(1);
  },
);
