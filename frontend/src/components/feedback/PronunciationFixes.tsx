import type { LegacyTranscriptWord, TranscriptWord } from '@/lib/assessment';
import { toIpa } from '@/lib/ipa';
import { Volume2 } from 'lucide-react';

type Token = TranscriptWord | LegacyTranscriptWord;

const speak = (word: string) => {
  window.speechSynthesis?.cancel();
  const utterance = new SpeechSynthesisUtterance(word);
  utterance.lang = 'en-US';
  utterance.rate = 0.8;
  window.speechSynthesis?.speak(utterance);
};

const bare = (ipa: string) => ipa.replace(/^[ˈˌ]/, '');

/** Side list of mispronounced words: correct IPA vs what the model heard. */
export function PronunciationFixes({ tokens }: { tokens: Token[] }) {
  const seen = new Set<string>();
  const words = tokens.filter(t => {
    const key = t.word.toLowerCase().replace(/[^a-z']/g, '');
    if (t.color !== 'red' || !t.phonemes?.length || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  if (!words.length) return null;

  return (
    <div className="w-full shrink-0 rounded-2xl border border-rose-100 bg-rose-50/40 p-4 lg:w-[340px]">
      <h4 className="mb-3 text-[10px] font-black uppercase tracking-[0.2em] text-rose-900">
        Từ cần sửa ({words.length})
      </h4>
      <ul className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
        {words.map((token, i) => {
          const phones = token.phonemes!;
          const correct = toIpa(phones.map(p => p.phoneme));
          const errors = phones.map(p => p.error_type);
          return (
            <li key={i} className="rounded-xl bg-white px-3 py-2.5 shadow-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-slate-900">{token.word.replace(/[.,?!;:"]/g, '')}</span>
                <button
                  type="button"
                  onClick={() => speak(token.word.replace(/[.,?!;:"]/g, ''))}
                  aria-label={`Nghe cách đọc đúng của ${token.word}`}
                  className="flex h-7 w-7 items-center justify-center rounded-full text-blue-600 hover:bg-blue-50"
                >
                  <Volume2 className="h-4 w-4" />
                </button>
              </div>
              <div className="mt-1 grid grid-cols-[64px_1fr] gap-y-0.5 text-[13px]">
                <span className="text-slate-400">Đúng</span>
                <span className="text-slate-700">
                  /{correct.map((ipa, pi) => (
                    <span key={pi} className={errors[pi] ? 'font-bold text-emerald-600' : undefined}>{ipa}</span>
                  ))}/
                </span>
                {errors.some(Boolean) && (
                  <>
                    <span className="text-slate-400">Bạn đọc</span>
                    <span className="text-slate-700">
                      /{correct.map((ipa, pi) => {
                        const ph = phones[pi];
                        if (ph.error_type === 'Omission') {
                          return <span key={pi} className="text-rose-400 line-through">{bare(ipa)}</span>;
                        }
                        if (ph.heard) {
                          const mark = ipa.match(/^[ˈˌ]/)?.[0] ?? '';
                          return <span key={pi} className="font-bold text-rose-600">{mark + toIpa([ph.heard])[0]}</span>;
                        }
                        return <span key={pi} className={ph.error_type ? 'font-bold text-rose-600 underline decoration-dotted' : undefined}>{ipa}</span>;
                      })}/
                    </span>
                  </>
                )}
              </div>
              <p className="mt-1.5 text-[12px] leading-snug text-slate-500">
                {errors.some(Boolean)
                  ? phones.map((ph, pi) => ph.error_type === 'Omission'
                      ? `thiếu âm /${bare(correct[pi])}/`
                      : ph.heard
                        ? `/${bare(correct[pi])}/ bị đọc thành /${toIpa([ph.heard])[0]}/`
                        : ph.error_type ? `âm /${bare(correct[pi])}/ chưa chuẩn` : null,
                    ).filter(Boolean).join(' · ')
                  : 'Cả từ đọc chưa rõ, nghe mẫu rồi đọc lại.'}
              </p>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
