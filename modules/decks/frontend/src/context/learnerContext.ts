import type { CefrLevel } from '../api/types';
import { firstValue, runtimeConfig, type RuntimeConfig } from '../config';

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
 * Replaceable development context for the standalone prototype. Deployment
 * (runtime) values win over build-time `VITE_DECKS_DEV_*` values; defaults
 * match the backend's dev-only learner context (`DECKS_DEV_*`).
 */
export function devLearnerContext(
  env: ImportMetaEnv = import.meta.env,
  runtime: RuntimeConfig = runtimeConfig(),
): LearnerContext {
  return {
    userId: firstValue(runtime.devUserId, env.VITE_DECKS_DEV_USER_ID) ?? 'local-dev-user',
    learningLanguage:
      firstValue(runtime.devLearningLanguage, env.VITE_DECKS_DEV_LEARNING_LANGUAGE) ?? 'en',
    interfaceLocale:
      firstValue(runtime.devInterfaceLocale, env.VITE_DECKS_DEV_INTERFACE_LOCALE) ?? 'ru-RU',
    cefrLevel: cefrLevel(firstValue(runtime.devCefrLevel, env.VITE_DECKS_DEV_CEFR_LEVEL)),
  };
}
