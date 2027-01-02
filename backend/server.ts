import dotenv from 'dotenv';
import { createApp } from './src/app';
import { loadKnowledge } from './src/knowledge';
import { createRetriever } from './src/retriever';

dotenv.config();

const PORT = Number(process.env.PORT) || 5001;
const HOST = process.env.HOST || '0.0.0.0';

createRetriever(loadKnowledge()).then(retriever => {
  createApp(retriever).listen(PORT, HOST, () => {
    console.log(`Server running on http://localhost:${PORT} with ${retriever.knowledge.size} passages`);
  });
}).catch(error => {
  console.error('Could not start:', error);
  process.exit(1);
});
