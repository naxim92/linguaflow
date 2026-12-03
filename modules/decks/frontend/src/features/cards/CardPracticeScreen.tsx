import type { CardPracticeApi } from '../../api/client';

export interface CardPracticeScreenProps {
  api: CardPracticeApi;
  /** Session to practise, from the `/sessions/{sessionId}` route. */
  sessionId: string;
}

/**
 * Card-practice screen.
 *
 * Test-first stub: behavior is specified by CardPracticeScreen.test.tsx,
 * CardPracticeScreen.integration.test.tsx and e2e/card-practice.spec.ts and
 * is implemented in the follow-up card-practice task.
 */
export function CardPracticeScreen(props: CardPracticeScreenProps) {
  void props;
  return null;
}
