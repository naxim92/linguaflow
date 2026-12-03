import { useEffect, useId, useState } from 'react';
import type { ProgressApi } from '../../api/client';
import type { ProgressPeriod, ProgressSummary } from '../../api/types';
import { errorMessages } from '../../components/errorMessages';
import './ProgressScreen.css';

export interface ProgressScreenProps {
  api: ProgressApi;
}

type LoadState =
  | { kind: 'loading' }
  | { kind: 'error'; error: unknown }
  | { kind: 'ready'; summary: ProgressSummary };

const PERIODS: { value: ProgressPeriod; label: string }[] = [
  { value: 'day', label: 'Day' },
  { value: 'week', label: 'Week' },
  { value: 'month', label: 'Month' },
];

const NOT_AVAILABLE = '—';

/** Presentation only: the backend computes every figure. */
function percent(rate: number | null): string {
  return rate === null ? NOT_AVAILABLE : `${Math.round(rate * 1000) / 10}%`;
}

function difficulty(mean: number | null): string {
  return mean === null ? `${NOT_AVAILABLE} (no ratings yet)` : String(Math.round(mean * 100) / 100);
}

/** Progress history for the current day, ISO week or month, from `GET /progress`. */
export function ProgressScreen({ api }: ProgressScreenProps) {
  const [period, setPeriod] = useState<ProgressPeriod>('day');
  const [attempt, setAttempt] = useState(0);
  const [load, setLoad] = useState<LoadState>({ kind: 'loading' });
  const ids = { summary: useId(), periodName: useId() };

  useEffect(() => {
    let cancelled = false;
    api.getProgress(period).then(
      (summary) => {
        if (!cancelled) setLoad({ kind: 'ready', summary });
      },
      (error: unknown) => {
        if (!cancelled) setLoad({ kind: 'error', error });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [api, period, attempt]);

  function select(next: ProgressPeriod) {
    if (next === period) return;
    setLoad({ kind: 'loading' });
    setPeriod(next);
  }

  return (
    <main className="progress">
      <h1>Progress history</h1>

      <fieldset className="progress__periods">
        <legend>Period</legend>
        {PERIODS.map(({ value, label }) => (
          <label key={value} className="progress__period">
            <input
              type="radio"
              name={ids.periodName}
              value={value}
              checked={period === value}
              onChange={() => select(value)}
            />
            {label}
          </label>
        ))}
      </fieldset>

      {load.kind === 'loading' && <p role="status">Loading your progress…</p>}

      {load.kind === 'error' && (
        <div role="alert" className="error-box">
          <p>Could not load your progress.</p>
          {errorMessages(load.error).map((message, index) => (
            <p key={index}>{message}</p>
          ))}
          <button
            type="button"
            onClick={() => {
              setLoad({ kind: 'loading' });
              setAttempt((n) => n + 1);
            }}
          >
            Try again
          </button>
        </div>
      )}

      {load.kind === 'ready' && (
        <section aria-labelledby={ids.summary} className="panel" aria-live="polite">
          <h2 id={ids.summary}>Summary</h2>
          {load.summary.attempts === 0 ? (
            <p className="notice">No practice in this period yet.</p>
          ) : (
            <dl className="facts progress__facts">
              <Fact label="Attempts" value={load.summary.attempts} />
              <Fact label="Successful attempts" value={load.summary.successful_attempts} />
              <Fact label="Success rate" value={percent(load.summary.success_rate)} />
              <Fact label="✓ Exact" value={load.summary.outcomes.exact} />
              <Fact label="≈ Near" value={load.summary.outcomes.near} />
              <Fact label="✗ Incorrect" value={load.summary.outcomes.incorrect} />
              <Fact label="Mean difficulty" value={difficulty(load.summary.mean_difficulty)} />
            </dl>
          )}
          <p className="progress__scale">
            Difficulty is rated from 1 (easy) to 5 (very difficult).
          </p>
        </section>
      )}
    </main>
  );
}

function Fact({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <dt>{label}</dt> <dd>{value}</dd>{' '}
    </div>
  );
}
