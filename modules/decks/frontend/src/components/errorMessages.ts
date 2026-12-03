import { DecksApiError } from '../api/errors';

/** A readable explanation of a failed Decks request, including field-level validation details. */
export function errorMessages(error: unknown): string[] {
  if (error instanceof DecksApiError) {
    const fieldErrors = error.problem?.errors?.map((e) => e.message) ?? [];
    return [error.message, ...fieldErrors];
  }
  return ['Something went wrong. Please try again.'];
}

/** Transient failures whose write may or may not have been saved: retry the identical request. */
export function isTransient(error: unknown): boolean {
  return !(error instanceof DecksApiError) || error.status === 0 || error.status >= 500;
}

export function problemCode(error: unknown): string | undefined {
  return error instanceof DecksApiError ? error.code : undefined;
}
