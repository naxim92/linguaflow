/** Decks API base URL; same-origin path by default (proxied by Vite in development). */
export const apiBaseUrl: string = import.meta.env.VITE_DECKS_API_BASE_URL || '/api/v1/decks';
