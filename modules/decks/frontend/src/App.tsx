import { useMemo } from 'react';
import { createDecksApi } from './api/client';
import { apiBaseUrl } from './config';
import { devLearnerContext } from './context/learnerContext';
import { CardPracticeScreen } from './features/cards/CardPracticeScreen';
import { ProgressScreen } from './features/progress/ProgressScreen';
import { WelcomeScreen } from './features/welcome/WelcomeScreen';

const SESSION_ROUTE = /^\/sessions\/([^/]+)\/?$/;

/**
 * Minimal application shell. Routes (D-036): welcome at `/`, card practice at
 * `/sessions/{sessionId}`, progress history at `/progress`. This is a
 * path-to-screen stub only; navigation between screens (start/resume, links)
 * lands with the screen implementation tasks.
 */
export function App() {
  const learnerContext = useMemo(() => devLearnerContext(), []);
  const api = useMemo(
    () => createDecksApi({ baseUrl: apiBaseUrl, learnerContext }),
    [learnerContext],
  );
  const path = window.location.pathname;

  const session = SESSION_ROUTE.exec(path);
  if (session?.[1]) {
    return <CardPracticeScreen api={api} sessionId={decodeURIComponent(session[1])} />;
  }
  if (path === '/progress' || path === '/progress/') {
    return <ProgressScreen api={api} />;
  }
  return (
    <WelcomeScreen
      api={api}
      learnerContext={learnerContext}
      onSessionStarted={() => {}}
      onResumeSession={() => {}}
    />
  );
}
