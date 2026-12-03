import type { Problem } from './types';

/**
 * A Decks API failure. Callers branch on `status` and the stable Problem
 * Details `code`; `problem` is absent when the response was not
 * `application/problem+json` (for example, a network failure).
 */
export class DecksApiError extends Error {
  readonly status: number;
  readonly code: string | undefined;
  readonly problem: Problem | undefined;

  constructor(status: number, problem?: Problem, message?: string) {
    super(message ?? problem?.detail ?? `Decks API request failed with status ${status}`);
    this.name = 'DecksApiError';
    this.status = status;
    this.code = problem?.code;
    this.problem = problem;
  }
}
