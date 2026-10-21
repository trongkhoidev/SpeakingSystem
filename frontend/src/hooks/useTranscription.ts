import { useCallback } from 'react';
import { useSpeechRecognition, SpeechRecognitionStatus } from './useSpeechRecognition';

export type TranscriptionStatus = SpeechRecognitionStatus;

interface UseTranscriptionReturn {
  interimTranscript: string;
  finalTranscript: string;
  status: TranscriptionStatus;
  isFallback: boolean;
  startTranscribing: (stream: MediaStream) => Promise<void>;
  stopTranscribing: () => void;
  resetTranscript: () => void;
}

export function useTranscription(): UseTranscriptionReturn {
  const browser = useSpeechRecognition();

  const startTranscribing = useCallback(async (_stream: MediaStream) => {
    browser.resetTranscript();
    browser.startListening();
  }, [browser]);

  const stopTranscribing = useCallback(() => {
    browser.stopListening();
  }, [browser]);

  const resetTranscript = useCallback(() => {
    browser.resetTranscript();
  }, [browser]);

  return {
    interimTranscript: browser.interimTranscript,
    finalTranscript: browser.finalTranscript,
    status: browser.status,
    isFallback: true,
    startTranscribing,
    stopTranscribing,
    resetTranscript
  };
}
