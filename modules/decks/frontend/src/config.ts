/**
 * Deployment-time configuration of the static build. The container writes
 * `window.__DECKS_CONFIG__` into `/config.js` when it starts (see
 * `docker/40-decks-config.sh`); `public/config.js` is the empty default used
 * by `npm run dev` and builds served without that entrypoint.
 */
export interface RuntimeConfig {
  /** Absolute or same-origin base URL of the versioned Decks API. */
  apiBaseUrl?: string;
  /** Replaceable dev learner context until the account module provides it. */
  devUserId?: string;
  devLearningLanguage?: string;
  devInterfaceLocale?: string;
  devCefrLevel?: string;
}

declare global {
  interface Window {
    __DECKS_CONFIG__?: RuntimeConfig;
  }
}

export function runtimeConfig(): RuntimeConfig {
  return (typeof window !== 'undefined' && window.__DECKS_CONFIG__) || {};
}

/** First non-blank value. */
export function firstValue(...values: (string | undefined)[]): string | undefined {
  return values.map((value) => value?.trim()).find((value) => !!value);
}

/** Runtime value, then build-time `VITE_DECKS_API_BASE_URL`, then the same-origin default. */
export function resolveApiBaseUrl(
  runtime: RuntimeConfig = runtimeConfig(),
  env: ImportMetaEnv = import.meta.env,
): string {
  return firstValue(runtime.apiBaseUrl, env.VITE_DECKS_API_BASE_URL) ?? '/api/v1/decks';
}

/** Decks API base URL; same-origin path by default (proxied by Vite in development). */
export const apiBaseUrl: string = resolveApiBaseUrl();
