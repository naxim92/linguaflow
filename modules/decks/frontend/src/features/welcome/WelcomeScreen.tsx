import type { DecksApi } from '../../api/client';
import type { Session, SessionSummary } from '../../api/types';
import type { LearnerContext } from '../../context/learnerContext';

export interface WelcomeScreenProps {
  api: DecksApi;
  learnerContext: LearnerContext;
  /** Called with the backend's session after `POST /sessions` succeeds. */
  onSessionStarted: (session: Session) => void;
  /** Called when the learner chooses an unfinished session to resume. */
  onResumeSession: (session: SessionSummary) => void;
}

/**
 * Practice-start (welcome) screen.
 *
 * Test-first stub: behavior is specified by WelcomeScreen.test.tsx,
 * WelcomeScreen.integration.test.tsx and e2e/welcome.spec.ts and is
 * implemented in the follow-up welcome-screen task.
 */
export function WelcomeScreen(props: WelcomeScreenProps) {
  void props;
  return null;
}
