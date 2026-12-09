/** Minimal typings for non-standard browser APIs (Web Speech API, webkit AudioContext). */
export interface SpeechRecognitionAlternativeLike {
  transcript: string;
}

export interface SpeechRecognitionResultLike {
  isFinal: boolean;
  length: number;
  [index: number]: SpeechRecognitionAlternativeLike;
}

export interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<SpeechRecognitionResultLike>;
}

export interface SpeechRecognitionErrorEventLike {
  error: string;
}

export interface SpeechRecognitionLike {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  onstart: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

interface BrowserWindow {
  SpeechRecognition?: SpeechRecognitionCtor;
  webkitSpeechRecognition?: SpeechRecognitionCtor;
  webkitAudioContext?: typeof AudioContext;
}

export function getSpeechRecognitionCtor(): SpeechRecognitionCtor | undefined {
  const w = window as unknown as BrowserWindow;
  return w.SpeechRecognition || w.webkitSpeechRecognition;
}

export function getAudioContextCtor(): typeof AudioContext {
  const w = window as unknown as BrowserWindow;
  return window.AudioContext || (w.webkitAudioContext as typeof AudioContext);
}
