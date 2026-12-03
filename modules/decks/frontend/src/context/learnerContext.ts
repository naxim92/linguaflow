import type { CefrLevel } from '../api/types';

/**
 * Learner preferences owned by the hosting application / account module.
 * Timezone and local date are not part of it: they are read from the
 * browser's regional settings for every request.
 */
export interface LearnerContext {
  userId: string;
  learningLanguage: string;
  interfaceLocale: string;
  cefrLevel: CefrLevel;
}

const CEFR_LEVELS: readonly CefrLevel[] = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2'];

function cefrLevel(value: string | undefined): CefrLevel {
  return CEFR_LEVELS.find((level) => level === value) ?? 'A1';
}

/**
 * Replaceable development context for the standalone prototype. Defaults
 * match the backend's dev-only learner context (`DECKS_DEV_*`).
 */
export function devLearnerContext(env: ImportMetaEnv = import.meta.env): LearnerContext {
  return {
    userId: env.VITE_DECKS_DEV_USER_ID || 'local-dev-user',
    learningLanguage: env.VITE_DECKS_DEV_LEARNING_LANGUAGE || 'en',
    interfaceLocale: env.VITE_DECKS_DEV_INTERFACE_LOCALE || 'ru-RU',
    cefrLevel: cefrLevel(env.VITE_DECKS_DEV_CEFR_LEVEL),
  };
}
