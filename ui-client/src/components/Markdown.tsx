import { Fragment, ReactNode, useState } from 'react';
import Icon from './Icon';

/** Renders the Markdown that chat models commonly write. Text only ever becomes React text nodes. */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^\s)]+\))/g).map((part, i) => {
    if (part.length > 4 && part.startsWith('**') && part.endsWith('**')) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (part.length > 2 && part.startsWith('`') && part.endsWith('`')) {
      return <code key={i}>{part.slice(1, -1)}</code>;
    }
    const link = /^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/.exec(part);
    if (link) return <a key={i} href={link[2]} target="_blank" rel="noreferrer">{link[1]}</a>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}

export const CopyButton = ({ text, label = 'কপি করুন' }: { text: string; label?: string }) => {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      setTimeout(() => setDone(false), 1600);
    } catch { /* clipboard blocked by the browser */ }
  };
  return (
    <button type="button" className="icon-button small" onClick={copy} aria-label={done ? 'কপি হয়েছে' : label} title={label}>
      <Icon name={done ? 'check' : 'copy'} />
    </button>
  );
};

const cells = (line: string) => line.trim().replace(/^\||\|$/g, '').split('|').map(cell => cell.trim());
const BULLET = /^\s*[-*•]\s+/;
const NUMBER = /^\s*([0-9০-৯]+)[.)।]\s+/;
const HEADING = /^#{1,6}\s+/;
const DIVIDER = /^\s*\|?\s*:?-{2,}[-|:\s]*$/;

const Markdown = ({ text }: { text: string }) => {
  const lines = text.split('\n');
  const blocks: ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const key = i;
    if (!line.trim()) {
      i += 1;
    } else if (line.trim().startsWith('```')) {
      const code: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith('```')) code.push(lines[i++]);
      i += 1;
      blocks.push(
        <div className="code-block" key={key}>
          <CopyButton text={code.join('\n')} label="লেখাটি কপি করুন" />
          <pre><code>{code.join('\n')}</code></pre>
        </div>
      );
    } else if (HEADING.test(line)) {
      blocks.push(<h3 key={key}>{inline(line.replace(HEADING, ''))}</h3>);
      i += 1;
    } else if (line.includes('|') && DIVIDER.test(lines[i + 1] ?? '')) {
      const head = cells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].includes('|')) rows.push(cells(lines[i++]));
      blocks.push(
        <div className="table-wrap" key={key}>
          <table>
            <thead><tr>{head.map((cell, n) => <th key={n}>{inline(cell)}</th>)}</tr></thead>
            <tbody>{rows.map((row, r) => <tr key={r}>{row.map((cell, n) => <td key={n}>{inline(cell)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      );
    } else if (BULLET.test(line)) {
      const items: string[] = [];
      while (i < lines.length && BULLET.test(lines[i])) items.push(lines[i++].replace(BULLET, ''));
      blocks.push(<ul key={key}>{items.map((item, n) => <li key={n}>{inline(item)}</li>)}</ul>);
    } else if (NUMBER.test(line)) {
      const items: { n: string; text: string }[] = [];
      while (i < lines.length && NUMBER.test(lines[i])) {
        items.push({ n: NUMBER.exec(lines[i])![1], text: lines[i].replace(NUMBER, '') });
        i += 1;
      }
      blocks.push(
        <ol key={key}>
          {items.map((item, n) => (
            <li key={n}>
              <span className="num">{item.n.replace(/[0-9]/g, d => '০১২৩৪৫৬৭৮৯'[Number(d)])}.</span>
              <span>{inline(item.text)}</span>
            </li>
          ))}
        </ol>
      );
    } else {
      const paragraph = [line];
      i += 1;
      while (i < lines.length && lines[i].trim() && !lines[i].trim().startsWith('```')
        && !HEADING.test(lines[i]) && !BULLET.test(lines[i]) && !NUMBER.test(lines[i])
        && !(lines[i].includes('|') && DIVIDER.test(lines[i + 1] ?? ''))) {
        paragraph.push(lines[i++]);
      }
      blocks.push(<p key={key}>{inline(paragraph.join('\n'))}</p>);
    }
  }
  return <div className="markdown">{blocks}</div>;
};

export default Markdown;
