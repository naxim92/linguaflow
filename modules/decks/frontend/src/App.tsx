import { useMemo } from 'react';
import { createDecksApi } from './api/client';
import { apiBaseUrl } from './config';
import { devLearnerContext } from './context/learnerContext';
import { WelcomeScreen } from './features/welcome/WelcomeScreen';

/**
 * Minimal application shell. Routing to the card-practice and history screens
 * is added by later tasks; start/resume navigation lands with the welcome
 * screen implementation.
 */
export function App() {
  const learnerContext = useMemo(() => devLearnerContext(), []);
  const api = useMemo(
    () => createDecksApi({ baseUrl: apiBaseUrl, learnerContext }),
    [learnerContext],
  );
  return (
    <WelcomeScreen
      api={api}
      learnerContext={learnerContext}
      onSessionStarted={() => {}}
      onResumeSession={() => {}}
    />
  );
}
