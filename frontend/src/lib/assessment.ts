import axios from 'axios';
import api, { apiErrorMessage } from './api';

export interface TranscriptPhoneme {
  phoneme: string;
  accuracy_score: number;
  error_type?: string | null;
  /** ARPAbet phone the model heard instead, when mispronounced. */
  heard?: string | null;
}

export interface TranscriptWord {
  word: string;
  color: 'green' | 'amber' | 'red' | 'neutral';
  accuracy_score: number | null;
  phonemes: TranscriptPhoneme[];
  error_type?: string | null;
  note?: string | null;
}

export type LegacyTranscriptWord = Omit<TranscriptWord, 'color' | 'accuracy_score' | 'phonemes'> & {
  color: TranscriptWord['color'] | 'orange';
  accuracy_score?: number | null;
  phonemes?: TranscriptPhoneme[];
  error?: string;
};

export interface SpeechEvidence {
  accuracy_score?: number | null;
  fluency_score?: number | null;
  prosody_score?: number | null;
  completeness_score?: number | null;
  pronunciation_score?: number | null;
  diagnostic_only?: boolean;
}

export interface RecordingFailure {
  message: string;
  retryAt: number;
  retryable: boolean;
}

export function submitRecording(path: string, form: FormData, key: string) {
  return api.post(path, form, {
    headers: { 'Content-Type': 'multipart/form-data', 'Idempotency-Key': key },
  });
}

export function recordingFailure(error: unknown): RecordingFailure {
  const response = axios.isAxiosError(error) ? error.response : undefined;
  const status = response?.status;
  const retry = response?.headers['retry-after'];
  const now = Date.now();
  const retryAt = typeof retry === 'string'
    ? (/^\d+$/.test(retry) ? now + Number(retry) * 1000 : Date.parse(retry))
    : now;
  const messages: Record<number, string> = {
    429: 'Hệ thống đang xử lý nhiều bài. Vui lòng thử lại sau.',
    502: 'Dịch vụ chấm bài gặp lỗi. Bạn có thể gửi lại bản ghi.',
    503: 'Dịch vụ chấm bài tạm thời gián đoạn. Vui lòng thử lại sau.',
    504: 'Đã hết thời gian xử lý bài nói. Bạn có thể gửi lại bản ghi.',
  };
  return {
    message: status && messages[status] ? messages[status] : apiErrorMessage(error, 'Không thể gửi bản ghi. Vui lòng thử lại.'),
    retryAt: Number.isFinite(retryAt) ? retryAt : now,
    retryable: !status || status in messages,
  };
}
