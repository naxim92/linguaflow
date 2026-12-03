// Runtime configuration: the static build receives its API base URL and the
// replaceable dev learner context from `/config.js` at deployment time
// (written by the container entrypoint), falling back to build-time VITE_*
// values and then to the defaults.
import { describe, expect, it } from 'vitest';
import { resolveApiBaseUrl, type RuntimeConfig } from './config';
import { devLearnerContext } from './context/learnerContext';

const noEnv: ImportMetaEnv = {} as ImportMetaEnv;

describe('resolveApiBaseUrl', () => {
  it('defaults to the same-origin API path', () => {
    expect(resolveApiBaseUrl({}, noEnv)).toBe('/api/v1/decks');
  });

  it('uses the build-time value when no runtime value is set', () => {
    const env = { VITE_DECKS_API_BASE_URL: 'http://build.test/api/v1/decks' } as ImportMetaEnv;
    expect(resolveApiBaseUrl({}, env)).toBe('http://build.test/api/v1/decks');
  });

  it('prefers the deployment (runtime) value over the build-time value', () => {
    const env = { VITE_DECKS_API_BASE_URL: 'http://build.test/api/v1/decks' } as ImportMetaEnv;
    const runtime: RuntimeConfig = { apiBaseUrl: 'http://localhost:8000/api/v1/decks' };
    expect(resolveApiBaseUrl(runtime, env)).toBe('http://localhost:8000/api/v1/decks');
  });

  it('ignores blank runtime values', () => {
    expect(resolveApiBaseUrl({ apiBaseUrl: '  ' }, noEnv)).toBe('/api/v1/decks');
  });
});

describe('devLearnerContext', () => {
  it('defaults to the backend dev context', () => {
    expect(devLearnerContext(noEnv, {})).toEqual({
      userId: 'local-dev-user',
      learningLanguage: 'en',
      interfaceLocale: 'ru-RU',
      cefrLevel: 'A1',
    });
  });

  it('prefers runtime values, then build-time values', () => {
    const env = {
      VITE_DECKS_DEV_USER_ID: 'build-user',
      VITE_DECKS_DEV_LEARNING_LANGUAGE: 'tr',
      VITE_DECKS_DEV_CEFR_LEVEL: 'A2',
    } as ImportMetaEnv;
    const runtime: RuntimeConfig = { devUserId: 'runtime-user', devCefrLevel: 'B2' };

    expect(devLearnerContext(env, runtime)).toEqual({
      userId: 'runtime-user',
      learningLanguage: 'tr',
      interfaceLocale: 'ru-RU',
      cefrLevel: 'B2',
    });
  });

  it('falls back to A1 for an unknown CEFR level', () => {
    expect(devLearnerContext(noEnv, { devCefrLevel: 'Z9' }).cefrLevel).toBe('A1');
  });
});
