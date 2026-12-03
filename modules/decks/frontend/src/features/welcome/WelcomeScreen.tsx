import { useCallback, useEffect, useId, useState, type FormEvent } from 'react';
import type { DecksApi } from '../../api/client';
import type {
  AvailableFilters,
  DailyBatchStatus,
  Session,
  SessionFilters,
  SessionSummary,
} from '../../api/types';
import { Facts } from '../../components/Facts';
import { errorMessages } from '../../components/errorMessages';
import type { LearnerContext } from '../../context/learnerContext';
import './WelcomeScreen.css';

export interface WelcomeScreenProps {
  api: DecksApi;
  learnerContext: LearnerContext;
  /** Called with the backend's session after `POST /sessions` succeeds. */
  onSessionStarted: (session: Session) => void;
  /** Called when the learner chooses an unfinished session to resume. */
  onResumeSession: (session: SessionSummary) => void;
}

interface WelcomeData {
  dailyBatch: DailyBatchStatus;
  filters: AvailableFilters;
  unfinishedSessions: SessionSummary[];
}

type LoadState =
  { kind: 'loading' } | { kind: 'error'; error: unknown } | { kind: 'ready'; data: WelcomeData };

function describeFilters(filters: SessionFilters): string {
  const values = [...(filters.tags ?? []), ...(filters.parts_of_speech ?? [])];
  return values.length > 0 ? values.join(', ') : 'All words';
}

function toggle(values: string[], value: string, checked: boolean): string[] {
  return checked ? [...values, value] : values.filter((v) => v !== value);
}

/**
 * Practice-start (welcome) screen: learning context, today's word allowance,
 * optional filters, unfinished sessions to resume and a new-session action.
 * The backend is authoritative for quota, filters and session state.
 */
export function WelcomeScreen({
  api,
  learnerContext,
  onSessionStarted,
  onResumeSession,
}: WelcomeScreenProps) {
  const [load, setLoad] = useState<LoadState>({ kind: 'loading' });
  const [attempt, setAttempt] = useState(0);
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const [selectedPartsOfSpeech, setSelectedPartsOfSpeech] = useState<string[]>([]);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<unknown>(null);
  const ids = {
    context: useId(),
    quota: useId(),
    filters: useId(),
    sessions: useId(),
  };

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      api.getDailyBatch(),
      api.getAvailableFilters(),
      api.listSessions({ status: 'active' }),
    ]).then(
      ([dailyBatch, filters, sessions]) => {
        if (cancelled) return;
        setLoad({
          kind: 'ready',
          data: {
            dailyBatch,
            filters,
            unfinishedSessions: sessions.filter((s) => s.status === 'active'),
          },
        });
      },
      (error: unknown) => {
        if (!cancelled) setLoad({ kind: 'error', error });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [api, attempt]);

  const retry = useCallback(() => {
    setLoad({ kind: 'loading' });
    setAttempt((n) => n + 1);
  }, []);

  const quotaExhausted = load.kind === 'ready' && load.data.dailyBatch.remaining_count <= 0;

  async function startSession(event: FormEvent) {
    event.preventDefault();
    if (starting || quotaExhausted) return;
    setStarting(true);
    setStartError(null);
    try {
      const session = await api.createSession({
        tags: selectedTags,
        parts_of_speech: selectedPartsOfSpeech,
      });
      onSessionStarted(session);
    } catch (error) {
      setStartError(error);
    } finally {
      setStarting(false);
    }
  }

  return (
    <main className="welcome">
      <h1>Practice</h1>

      <section aria-labelledby={ids.context} className="panel">
        <h2 id={ids.context}>Learning context</h2>
        <Facts
          items={[
            ['Learning language', learnerContext.learningLanguage],
            ['Interface language', learnerContext.interfaceLocale],
            ['Level', learnerContext.cefrLevel],
          ]}
        />
      </section>

      {load.kind === 'loading' && (
        <p role="status" className="welcome__status">
          Loading your practice…
        </p>
      )}

      {load.kind === 'error' && (
        <div role="alert" className="error-box">
          <p>Could not load your practice.</p>
          {errorMessages(load.error).map((message, index) => (
            <p key={index}>{message}</p>
          ))}
          <button type="button" onClick={retry}>
            Try again
          </button>
        </div>
      )}

      {load.kind === 'ready' && (
        <>
          <section aria-labelledby={ids.quota} className="panel">
            <h2 id={ids.quota}>Daily allowance</h2>
            <Facts
              items={[
                ['Used today', load.data.dailyBatch.presented_count],
                ['Remaining', load.data.dailyBatch.remaining_count],
                ['Daily limit', load.data.dailyBatch.quota_limit],
              ]}
            />
            {quotaExhausted && (
              <p className="notice">Daily limit reached. Come back tomorrow for new words.</p>
            )}
          </section>

          <section aria-labelledby={ids.sessions} className="panel">
            <h2 id={ids.sessions}>Unfinished sessions</h2>
            {load.data.unfinishedSessions.length === 0 ? (
              <p>No unfinished sessions today.</p>
            ) : (
              <ul aria-labelledby={ids.sessions} className="welcome__sessions">
                {load.data.unfinishedSessions.map((session) => (
                  <li key={session.id}>
                    <span className="welcome__session-label">
                      {describeFilters(session.filters)}
                      <span className="welcome__session-meta">
                        {' '}
                        · words practiced: {session.presented_count}
                      </span>
                    </span>
                    <button type="button" onClick={() => onResumeSession(session)}>
                      Resume
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby={ids.filters} className="panel">
            <h2 id={ids.filters}>New session</h2>
            <form onSubmit={startSession}>
              {load.data.filters.tags.length === 0 &&
              load.data.filters.parts_of_speech.length === 0 ? (
                <p className="notice">
                  No matching words are available for your language and level yet.
                </p>
              ) : (
                <>
                  <p className="welcome__hint">
                    Filters are optional. Leave them empty to practice all words.
                  </p>
                  <FilterGroup
                    legend="Tags"
                    values={load.data.filters.tags}
                    selected={selectedTags}
                    onChange={setSelectedTags}
                  />
                  <FilterGroup
                    legend="Parts of speech"
                    values={load.data.filters.parts_of_speech}
                    selected={selectedPartsOfSpeech}
                    onChange={setSelectedPartsOfSpeech}
                  />
                </>
              )}

              {startError !== null && (
                <div role="alert" className="error-box">
                  <p>Could not start a new session.</p>
                  {errorMessages(startError).map((message, index) => (
                    <p key={index}>{message}</p>
                  ))}
                </div>
              )}

              <button
                type="submit"
                className="welcome__start"
                disabled={quotaExhausted || starting}
                aria-busy={starting || undefined}
              >
                Start new session
              </button>
            </form>
          </section>
        </>
      )}
    </main>
  );
}

interface FilterGroupProps {
  legend: string;
  values: string[];
  selected: string[];
  onChange: (values: string[]) => void;
}

function FilterGroup({ legend, values, selected, onChange }: FilterGroupProps) {
  if (values.length === 0) return null;
  return (
    <fieldset className="welcome__filters">
      <legend>{legend}</legend>
      {values.map((value) => (
        <label key={value} className="welcome__filter">
          <input
            type="checkbox"
            checked={selected.includes(value)}
            onChange={(event) => onChange(toggle(selected, value, event.target.checked))}
          />
          {value}
        </label>
      ))}
    </fieldset>
  );
}
