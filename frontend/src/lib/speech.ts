import api from './api';
import type { IELTSAssessmentResult } from '../types/api';

export interface AssessSpeechParams {
  audio: Blob;
  filename: string;
  questionId: string;
  questionText: string;
  userId?: string;
}

/** POST /speech/assess with the multipart payload the backend expects. */
export async function assessSpeech(p: AssessSpeechParams): Promise<IELTSAssessmentResult> {
  const formData = new FormData();
  formData.append('audio_file', p.audio, p.filename);
  formData.append('question_id', p.questionId);
  formData.append('question_text', p.questionText);
  if (p.userId) formData.append('user_id', p.userId);
  formData.append('custom_question_id', p.questionId);
  const res = await api.post<IELTSAssessmentResult>('/speech/assess', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return res.data;
}
