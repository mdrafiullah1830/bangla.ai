/** Lets a question typed in English letters ("sundorbon kothay?") find Bangla articles. */

const LETTERS: Record<string, string> = {
  অ: 'o', আ: 'a', ই: 'i', ঈ: 'i', উ: 'u', ঊ: 'u', ঋ: 'ri', এ: 'e', ঐ: 'oi', ও: 'o', ঔ: 'ou',
  'া': 'a', 'ি': 'i', 'ী': 'i', 'ু': 'u', 'ূ': 'u', 'ৃ': 'ri', 'ে': 'e', 'ৈ': 'oi', 'ো': 'o', 'ৌ': 'ou',
  ক: 'k', খ: 'kh', গ: 'g', ঘ: 'gh', ঙ: 'ng', চ: 'ch', ছ: 'ch', জ: 'j', ঝ: 'jh', ঞ: 'n',
  ট: 't', ঠ: 'th', ড: 'd', ঢ: 'dh', ণ: 'n', ত: 't', থ: 'th', দ: 'd', ধ: 'dh', ন: 'n',
  প: 'p', ফ: 'f', ব: 'b', ভ: 'bh', ম: 'm', য: 'j', র: 'r', ল: 'l', শ: 's', ষ: 's', স: 's', হ: 'h',
  'ৎ': 't', 'ং': 'ng', 'ঃ': '', 'ঁ': '',
};
const NUKTA: Record<string, string> = { ড: 'r', ঢ: 'r', য: 'y' };
const CONSONANT = /[ক-হ]/;
const VOWEL_SIGN = /[া-ৌ]/;

/** Spells a Bangla word in English letters, with the unwritten vowel as "o". */
export function romanize(word: string): string {
  const letters = [...word.normalize('NFC').replace(/ক্ষ/g, 'খ').normalize('NFD').replace(/\u09c7\u09be/g, '\u09cb').replace(/\u09c7\u09d7/g, '\u09cc')];
  let out = '';
  for (let i = 0; i < letters.length; i += 1) {
    const letter = letters[i];
    if (letter === '্' || letter === '়') continue;
    if (!CONSONANT.test(letter)) {
      out += LETTERS[letter] ?? letter;
      continue;
    }
    let next = i + 1;
    const nukta = letters[next] === '়';
    if (nukta) next += 1;
    // After another consonant, ব and য are silent or soft: বিশ্ব, বিদ্যালয়.
    const joined = letters[i - 1] === '্';
    if (joined && letter === 'য' && !nukta) out += '';
    else if (joined && letter === 'ব' && letters[i - 2] !== 'ম') out += '';
    else out += (nukta && NUKTA[letter]) || LETTERS[letter];
    if (letters[next] !== '্' && !(letters[next] && VOWEL_SIGN.test(letters[next])) && next < letters.length) out += 'o';
  }
  return out;
}

/** Folds the many ways people spell one sound: sh/s, v/bh, z/j, ph/f, double letters, and so on. */
export function fold(word: string): string {
  return word.toLowerCase()
    .replace(/[^a-z0-9]/g, '')
    .replace(/chh|ch/g, 'C').replace(/c(?=[eiy])/g, 's').replace(/c/g, 'k').replace(/C/g, 'c')
    .replace(/ksh|kkh/g, 'k').replace(/x/g, 'ks')
    .replace(/sh/g, 's').replace(/ph/g, 'f').replace(/bh|v|w/g, 'b').replace(/z|jh/g, 'j')
    .replace(/([kgtdcp])h/g, '$1').replace(/q/g, 'k').replace(/ng/g, 'n')
    .replace(/ee|ii|y/g, 'i').replace(/oo|uu/g, 'u').replace(/aa/g, 'a')
    .replace(/(.)\1+/g, '$1');
}

const skeleton = (folded: string) => folded.replace(/(?!^)[aeiou]/g, '').replace(/^[aeiou]/, 'a').replace(/(.)\1+/g, '$1');

/** Edit distance where swapping one vowel for another costs half. */
function distance(a: string, b: string): number {
  const vowel = (letter: string) => 'aeiou'.includes(letter);
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i += 1) {
    const next = [i];
    for (let j = 1; j <= b.length; j += 1) {
      const swap = a[i - 1] === b[j - 1] ? 0 : vowel(a[i - 1]) && vowel(b[j - 1]) ? 0.5 : 1;
      const drop = vowel(a[i - 1]) ? 0.6 : 1;
      const add = vowel(b[j - 1]) ? 0.6 : 1;
      next.push(Math.min(row[j - 1] + swap, row[j] + drop, next[j - 1] + add));
    }
    row = next;
  }
  return row[b.length];
}

export const isBanglish = (text: string) => {
  const bangla = text.match(/[\u0980-\u09ff]/g)?.length ?? 0;
  const latin = text.match(/[a-z]/gi)?.length ?? 0;
  return latin > 3 && latin > bangla * 2;
};

const SKIP = new Set((
  'ki kii ke kar kara kon kono konta konti kothay kothai kothae kobe kokhon keno kno kemon koto kotogula koyta koto kivabe kibhabe kemne kake '
  + 'bole bola hoy hoi hoye hoyeche hoise hoyechilo hoisilo holo hole hocche hobe hote chilo chilen silo ache asen achen ase acche '
  + 'kora kore koren korte koro kor korun koreche korbo korar korte hoy dao den din dey diye daw bolo bolen bolun bol bolte janao janan jante chai cai '
  + 'ebong o ar ba othoba kintu tobe je ja jar jodi ta tar tara ei eta eita eti sei oi oita ota ekti ekta ek er r theke jonno jonne somporke shomporke niye moddhe songe sathe shathe '
  + 'ami amar amake amra amader tumi tomar tmi apni apnar kichu shob sob khub nam na nei nai noy mane bishoye '
  + 'acho achen achis valo bhalo hi hello hey salam thanks thank you dhonnobad bhai vai please plz '
  + 'the a an of in is are was were what who when where how why and or to for does do did can i my me about tell'
).split(' '));

/** Requests to write, translate or calculate something need no article. */
export const BANGLISH_TASK = /\b(likhe?|lekhe?|baniye|sajiye|kore)\s*(dao|daw|den|din)\b|kobita lekh|onubad|translate|write/i;

/** Names whose usual English spelling is far from the Bangla sound. */
const NAMES: Record<string, string> = {
  podda: 'পদ্মা', dengue: 'ডেঙ্গু', cox: 'কক্সবাজার', coxs: 'কক্সবাজার', nid: 'পরিচয়পত্র', bkash: 'বিকাশ', mukti: 'মুক্তি',
  dhaka: 'ঢাকা', dacca: 'ঢাকা', chittagong: 'চট্টগ্রাম', comilla: 'কুমিল্লা', jessore: 'যশোর', bogra: 'বগুড়া', barisal: 'বরিশাল',
  tagore: 'রবীন্দ্রনাথ', tax: 'কর', land: 'জমি', police: 'পুলিশ', gono: 'গণ', taka: 'টাকা', dhan: 'ধান',
};

const ENDINGS = ['gulor', 'guli', 'gulo', 'der', 'ter', 'tar', 'tir', 'er', 'ta', 'ti', 'ke', 'te', 'e', 'r'];

export class BanglishIndex {
  private bySkeleton = new Map<string, { term: string; folded: string; count: number }[]>();

  /** `terms` holds every indexed Bangla word with the number of passages it is in. */
  constructor(terms: Iterable<[string, number]>, private stem: (word: string) => string) {
    for (const [term, count] of terms) {
      if (!/[\u0980-\u09ff]/.test(term)) continue;
      const folded = fold(romanize(term));
      const key = skeleton(folded);
      const list = this.bySkeleton.get(key);
      if (list) list.push({ term, folded, count });
      else this.bySkeleton.set(key, [{ term, folded, count }]);
    }
  }

  /** The Bangla words that one Banglish word most likely stands for. */
  private match(word: string): string[] {
    const name = NAMES[word] ?? NAMES[word.replace(/(er|r|e|te)$/, '')];
    if (name) return [this.stem(name.normalize('NFC'))];
    const forms = [word, ...ENDINGS.filter(end => word.length - end.length >= 3 && word.endsWith(end)).map(end => word.slice(0, -end.length))];
    const found = new Map<string, number>();
    forms.forEach((form, position) => {
      const folded = fold(form);
      for (const { term, folded: other, count } of this.bySkeleton.get(skeleton(folded)) ?? []) {
        const gap = distance(folded, other);
        if (gap > 0.34 * Math.max(3, folded.length)) continue;
        // Common words win over rare ones that sound the same.
        const cost = gap + (position ? 0.3 : 0) - 0.25 * Math.log10(count);
        found.set(term, Math.min(found.get(term) ?? Infinity, cost));
      }
    });
    const ranked = [...found].sort((a, b) => a[1] - b[1]);
    return ranked.filter(([, cost]) => cost <= ranked[0][1] + 0.3).slice(0, 3).map(([term]) => term);
  }

  /** One list of possible Bangla words for each meaningful word of the question. Empty list: unknown word. */
  translate(question: string): string[][] {
    return (question.toLowerCase().replace(/['’]s?\b/g, '').match(/[a-z]+|[0-9]+/g) ?? [])
      .filter(word => !SKIP.has(word))
      .map(word => (/^[0-9]+$/.test(word) ? [word] : this.match(word)));
  }
}
