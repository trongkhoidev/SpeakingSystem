import { useEffect, useState } from 'react';
import type { RecordingFailure } from '@/lib/assessment';

export function AssessmentRetry({ failure, onRetry }: { failure: RecordingFailure; onRetry: () => void }) {
  const [now, setNow] = useState(Date.now);
  const remaining = Math.max(0, Math.ceil((failure.retryAt - now) / 1000));

  useEffect(() => {
    if (remaining === 0) return;
    const timer = window.setTimeout(() => setNow(Date.now()), Math.min(1000, failure.retryAt - now));
    return () => window.clearTimeout(timer);
  }, [failure.retryAt, now, remaining]);

  return (
    <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900" role="status">
      <p>{failure.message}</p>
      {failure.retryable && (
        <button
          type="button"
          disabled={remaining > 0}
          onClick={onRetry}
          className="mt-2 rounded-lg bg-white px-3 py-1.5 font-semibold text-blue-700 disabled:opacity-60"
        >
          {remaining > 0 ? `Thử lại sau ${remaining} giây` : 'Thử lại'}
        </button>
      )}
    </div>
  );
}
