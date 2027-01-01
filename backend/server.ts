import dotenv from 'dotenv';
import { createApp } from './src/app';
import { loadKnowledge } from './src/knowledge';

dotenv.config();

const PORT = process.env.PORT || 5001;
const knowledge = loadKnowledge();

createApp(knowledge).listen(PORT, () => {
  console.log(`Server running on http://localhost:${PORT} with ${knowledge.size} passages`);
});
