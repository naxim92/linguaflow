import { useEffect, useMemo, useState } from 'react';
import { createDecksApi } from './api/client';
import { Link } from './components/Link';
import { apiBaseUrl } from './config';
import { devLearnerContext } from './context/learnerContext';
import { CardPracticeScreen } from './features/cards/CardPracticeScreen';
import { ProgressScreen } from './features/progress/ProgressScreen';
import { WelcomeScreen } from './features/welcome/WelcomeScreen';
import './index.css';
import { navigate, parseRoute, routePath, type Route } from './routes';

function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.pathname));
  useEffect(() => {
    const onChange = () => setRoute(parseRoute(window.location.pathname));
    window.addEventListener('popstate', onChange);
    return () => window.removeEventListener('popstate', onChange);
  }, []);
  return route;
}

/**
 * Application shell. Routes (D-036): welcome at `/`, card practice at
 * `/sessions/{sessionId}`, progress history at `/progress`; Practice/History
 * navigation, and start/resume open the session's card-practice route.
 */
export function App() {
  const learnerContext = useMemo(() => devLearnerContext(), []);
  const api = useMemo(
    () => createDecksApi({ baseUrl: apiBaseUrl, learnerContext }),
    [learnerContext],
  );
  const route = useRoute();
  const openSession = (session: { id: string }) =>
    navigate(routePath({ screen: 'practice', sessionId: session.id }));
  const inPractice = route.screen !== 'progress';

  return (
    <div className="app">
      <nav aria-label="Main" className="app__nav">
        <span className="app__brand">Decks</span>
        <Link href={routePath({ screen: 'start' })} aria-current={inPractice ? 'page' : undefined}>
          Practice
        </Link>
        <Link
          href={routePath({ screen: 'progress' })}
          aria-current={inPractice ? undefined : 'page'}
        >
          History
        </Link>
      </nav>

      {route.screen === 'start' && (
        <WelcomeScreen
          api={api}
          learnerContext={learnerContext}
          onSessionStarted={openSession}
          onResumeSession={openSession}
        />
      )}
      {route.screen === 'practice' && (
        <CardPracticeScreen key={route.sessionId} api={api} sessionId={route.sessionId} />
      )}
      {route.screen === 'progress' && <ProgressScreen api={api} />}
    </div>
  );
}
