/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_DECKS_API_BASE_URL?: string;
  readonly VITE_DECKS_DEV_USER_ID?: string;
  readonly VITE_DECKS_DEV_LEARNING_LANGUAGE?: string;
  readonly VITE_DECKS_DEV_INTERFACE_LOCALE?: string;
  readonly VITE_DECKS_DEV_CEFR_LEVEL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
