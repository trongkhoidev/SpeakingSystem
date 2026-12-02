// ARPAbet (CMUdict) -> IPA, Cambridge US style so learners recognise it from dictionaries.
const IPA: Record<string, string> = {
  AA: 'ɑː', AE: 'æ', AH: 'ʌ', AO: 'ɔː', AW: 'aʊ', AY: 'aɪ', B: 'b', CH: 'tʃ', D: 'd', DH: 'ð',
  EH: 'e', ER: 'ɝː', EY: 'eɪ', F: 'f', G: 'ɡ', HH: 'h', IH: 'ɪ', IY: 'iː', JH: 'dʒ', K: 'k',
  L: 'l', M: 'm', N: 'n', NG: 'ŋ', OW: 'oʊ', OY: 'ɔɪ', P: 'p', R: 'r', S: 's', SH: 'ʃ',
  T: 't', TH: 'θ', UH: 'ʊ', UW: 'uː', V: 'v', W: 'w', Y: 'j', Z: 'z', ZH: 'ʒ',
};
const UNSTRESSED: Record<string, string> = { AH: 'ə', ER: 'ɚ' };
const isVowel = (p: string) => /^(A|E|I|O|U)/.test(p);
// shortcut: covers common English onsets only (spr/str get one consonant less); fine for a stress hint.
const twoConsonantOnset = (a: string, b: string) =>
  (a === 'S' && ['P', 'T', 'K', 'L', 'M', 'N', 'W'].includes(b)) ||
  (['P', 'B', 'T', 'D', 'K', 'G', 'F'].includes(a) && ['L', 'R', 'W'].includes(b));

/** One IPA string per phoneme; stress marks (ˈ ˌ) are prefixed to the syllable onset. */
export function toIpa(phonemes: string[]): string[] {
  const base = phonemes.map(p => p.replace(/[012]$/, ''));
  const out = phonemes.map((p, i) => (p.endsWith('0') && UNSTRESSED[base[i]]) || IPA[base[i]] || p.toLowerCase());
  if (base.filter(isVowel).length < 2) return out; // dictionaries skip stress on one-syllable words
  phonemes.forEach((p, i) => {
    const mark = p.endsWith('1') ? 'ˈ' : p.endsWith('2') ? 'ˌ' : '';
    if (!mark) return;
    let onset = i;
    if (onset > 0 && !isVowel(base[onset - 1])) onset--;
    if (onset > 0 && onset < i && !isVowel(base[onset - 1]) && twoConsonantOnset(base[onset - 1], base[onset])) onset--;
    out[onset] = mark + out[onset];
  });
  return out;
}
