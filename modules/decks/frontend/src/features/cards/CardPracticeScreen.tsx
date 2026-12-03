import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { newIdempotencyKey, type CardPracticeApi } from '../../api/client';
import type {
  AnswerAssessment,
  AssessmentOutcome,
  Card,
  NextCardResult,
  QuotaUsage,
  Session,
} from '../../api/types';
import { Facts } from '../../components/Facts';
import { Link } from '../../components/Link';
import { errorMessages, isTransient, problemCode } from '../../components/errorMessages';
import { routePath } from '../../routes';
import './CardPracticeScreen.css';

export interface CardPracticeScreenProps {
  api: CardPracticeApi;
  /** Session to practise, from the `/sessions/{sessionId}` route. */
  sessionId: string;
}

type TerminalKind = Exclude<NextCardResult['kind'], 'card'>;

/** Answer entry for one card; the key is reused for every retry of the same submission. */
interface AnswerStep {
  step: 'answer';
  text: string;
  pending: boolean;
  /** Kept after a transient failure: only an identical retry (same key and text) is offered. */
  retryKey: string | null;
  error: unknown;
}

/** Assessment shown (null when resumed after assessment) and the required rating. */
interface RateStep {
  step: 'rate';
  assessment: AnswerAssessment | null;
  value: number | null;
  pending: boolean;
  saved: boolean;
  error: unknown;
  /** Reserving the next card after the confirmed rating. */
  advancing: boolean;
}

type View =
  | { kind: 'loading' }
  | { kind: 'error'; error: unknown }
  | { kind: 'card'; card: Card; stage: AnswerStep | RateStep }
  | { kind: 'terminal'; result: TerminalKind };

const OUTCOME_LABELS: Record<AssessmentOutcome, { icon: string; label: string }> = {
  exact: { icon: '✓', label: 'Exact match' },
  near: { icon: '≈', label: 'Almost right' },
  incorrect: { icon: '✗', label: 'Incorrect' },
};

const TERMINAL_MESSAGES: Record<TerminalKind, { title: string; detail: string }> = {
  session_complete: {
    title: 'Session complete.',
    detail: 'You have practised every word available to this session.',
  },
  daily_limit_reached: {
    title: 'Daily limit reached.',
    detail: 'Come back tomorrow for new words.',
  },
  no_matching_words: {
    title: 'No matching words for this session.',
    detail: 'Start a new session with different filters.',
  },
};

const RATING_LABELS: Record<number, string> = {
  1: '1 (easy)',
  2: '2',
  3: '3',
  4: '4',
  5: '5 (very difficult)',
};

function answerStep(): AnswerStep {
  return { step: 'answer', text: '', pending: false, retryKey: null, error: null };
}

function rateStep(assessment: AnswerAssessment | null): RateStep {
  return {
    step: 'rate',
    assessment,
    value: null,
    pending: false,
    saved: false,
    error: null,
    advancing: false,
  };
}

/** The view for the card the backend reports as current (awaiting an answer or assessed). */
function viewForCard(card: Card): View {
  return { kind: 'card', card, stage: card.state === 'assessed' ? rateStep(null) : answerStep() };
}

/**
 * Card-practice screen: answer -> backend assessment with the canonical answer
 * -> required 1-5 difficulty rating -> next card. The backend is authoritative
 * for the current card, the assessment, saved ratings and the quota. Entering
 * (or retrying after a failure) always reads the session before reserving, so
 * a lost `next-card` response never reserves a second card.
 */
export function CardPracticeScreen({ api, sessionId }: CardPracticeScreenProps) {
  const [view, setView] = useState<View>({ kind: 'loading' });
  const [quota, setQuota] = useState<QuotaUsage | null>(null);
  const [sessionCount, setSessionCount] = useState<number | null>(null);
  const [attempt, setAttempt] = useState(0);
  const active = useRef(true);
  const ids = { word: useId(), assessment: useId(), quota: useId(), progress: useId() };

  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
    };
  }, []);

  const applyResult = useCallback((result: NextCardResult) => {
    setQuota(result.quota);
    if (result.kind === 'card') {
      setSessionCount((count) => (count ?? 0) + 1);
      setView(viewForCard(result.card));
    } else {
      setView({ kind: 'terminal', result: result.kind });
    }
  }, []);

  /** Shows the session's current card or completion; false when a card must be reserved. */
  const showFromSession = useCallback((session: Session): boolean => {
    setSessionCount(session.presented_count);
    if (session.status === 'complete') {
      setView({ kind: 'terminal', result: 'session_complete' });
      return true;
    }
    if (session.current_card && session.current_card.state !== 'rated') {
      setView(viewForCard(session.current_card));
      return true;
    }
    return false;
  }, []);

  /** Reserve the next card; on a state conflict the session tells which card is current. */
  const reserve = useCallback(async () => {
    try {
      const result = await api.reserveNextCard(sessionId);
      if (active.current) applyResult(result);
    } catch (error) {
      const code = problemCode(error);
      if (code === 'CARD_NOT_ASSESSED' || code === 'CARD_NOT_RATED') {
        const session = await api.getSession(sessionId);
        if (active.current && showFromSession(session)) return;
      }
      throw error;
    }
  }, [api, sessionId, applyResult, showFromSession]);

  // Entry, resume and every retry: session state first, reserve only without a current card.
  useEffect(() => {
    let cancelled = false;
    async function enter() {
      const session = await api.getSession(sessionId);
      if (cancelled || showFromSession(session)) return;
      await reserve();
    }
    enter().catch((error: unknown) => {
      if (!cancelled && active.current) setView({ kind: 'error', error });
    });
    return () => {
      cancelled = true;
    };
  }, [api, sessionId, attempt, showFromSession, reserve]);

  const reload = () => {
    setView({ kind: 'loading' });
    setAttempt((n) => n + 1);
  };

  function updateStage<S extends AnswerStep | RateStep>(cardId: string, patch: Partial<S>) {
    setView((current) =>
      current.kind === 'card' && current.card.id === cardId
        ? { ...current, stage: { ...current.stage, ...patch } as AnswerStep | RateStep }
        : current,
    );
  }

  async function submitAnswer(card: Card, stage: AnswerStep, event: FormEvent) {
    event.preventDefault();
    if (stage.pending) return;
    const key = stage.retryKey ?? newIdempotencyKey();
    updateStage<AnswerStep>(card.id, { pending: true, error: null, retryKey: key });
    try {
      const result = await api.submitAnswer(card.id, { answer: stage.text }, key);
      if (!active.current) return;
      setView((current) =>
        current.kind === 'card' && current.card.id === card.id
          ? { ...current, card: { ...current.card, state: 'assessed' }, stage: rateStep(result) }
          : current,
      );
    } catch (error) {
      if (!active.current) return;
      if (problemCode(error) === 'CARD_ALREADY_ASSESSED') {
        // An earlier request was saved: continue from the backend state.
        reload();
        return;
      }
      // A transient failure may still have been saved: keep the answer and the
      // key so the retry is the identical request. Other errors allow editing.
      updateStage<AnswerStep>(card.id, {
        pending: false,
        error,
        retryKey: isTransient(error) ? key : null,
      });
    }
  }

  async function saveRating(card: Card, value: number) {
    updateStage<RateStep>(card.id, { value, pending: true, error: null });
    try {
      await api.setCardRating(card.id, { value });
      if (active.current) updateStage<RateStep>(card.id, { pending: false, saved: true });
    } catch (error) {
      if (!active.current) return;
      if (problemCode(error) === 'RATING_ALREADY_RECORDED') {
        updateStage<RateStep>(card.id, { pending: false, saved: true });
        return;
      }
      updateStage<RateStep>(card.id, { pending: false, error });
    }
  }

  async function nextCard(card: Card) {
    updateStage<RateStep>(card.id, { advancing: true });
    try {
      await reserve();
    } catch (error) {
      // Uncertain reservation: the retry re-reads the session before reserving again.
      if (active.current) setView({ kind: 'error', error });
    }
  }

  return (
    <main className="card-practice">
      <h1>Practice session</h1>
      <p className="card__toolbar">
        <Link href={routePath({ screen: 'start' })}>Back to start</Link>
      </p>

      {(quota || sessionCount !== null) && (
        <div className="card__meta">
          {quota && (
            <section aria-labelledby={ids.quota} className="panel">
              <h2 id={ids.quota}>Daily allowance</h2>
              <Facts
                items={[
                  ['Used today', quota.presented],
                  ['Remaining', quota.remaining],
                  ['Limit', quota.limit],
                ]}
              />
            </section>
          )}
          {sessionCount !== null && (
            <section aria-labelledby={ids.progress} className="panel">
              <h2 id={ids.progress}>Session progress</h2>
              <Facts items={[['Words in this session', sessionCount]]} />
            </section>
          )}
        </div>
      )}

      {view.kind === 'loading' && <p role="status">Loading your card…</p>}

      {view.kind === 'error' && (
        <div role="alert" className="error-box">
          <p>Could not load this session.</p>
          {errorMessages(view.error).map((message, index) => (
            <p key={index}>{message}</p>
          ))}
          <button type="button" onClick={reload}>
            Try again
          </button>
        </div>
      )}

      {view.kind === 'terminal' && (
        <section className="panel" aria-live="polite">
          <p className="card__terminal-title">{TERMINAL_MESSAGES[view.result].title}</p>
          <p>{TERMINAL_MESSAGES[view.result].detail}</p>
          <p>
            <Link href={routePath({ screen: 'progress' })}>View history</Link>
          </p>
        </section>
      )}

      {view.kind === 'card' && (
        <>
          <section aria-labelledby={ids.word} className="panel">
            <h2 id={ids.word}>Word to translate</h2>
            <p className="card__prompt" lang={view.card.learning_language}>
              {view.card.prompt}
            </p>
            <p className="card__card-meta">
              {[view.card.part_of_speech, ...view.card.tags].join(' · ')}
            </p>
          </section>

          {view.stage.step === 'answer' && (
            <AnswerForm
              card={view.card}
              stage={view.stage}
              onChange={(text) => updateStage<AnswerStep>(view.card.id, { text })}
              onSubmit={(event) => submitAnswer(view.card, view.stage as AnswerStep, event)}
            />
          )}

          {view.stage.step === 'rate' && (
            <>
              {view.stage.assessment ? (
                <AssessmentResult labelId={ids.assessment} assessment={view.stage.assessment} />
              ) : (
                <p className="notice">
                  Your answer to this word was already checked. Rate how difficult it was to
                  continue.
                </p>
              )}
              <RatingStep
                stage={view.stage}
                onRate={(value) => saveRating(view.card, value)}
                onNext={() => nextCard(view.card)}
              />
            </>
          )}
        </>
      )}
    </main>
  );
}

function AnswerForm({
  card,
  stage,
  onChange,
  onSubmit,
}: {
  card: Card;
  stage: AnswerStep;
  onChange: (text: string) => void;
  onSubmit: (event: FormEvent) => void;
}) {
  const inputId = useId();
  const locked = stage.retryKey !== null && stage.error !== null;
  return (
    <form className="panel card__answer" onSubmit={onSubmit}>
      <label htmlFor={inputId}>Your translation ({card.interface_locale})</label>
      <input
        id={inputId}
        type="text"
        value={stage.text}
        lang={card.interface_locale}
        autoComplete="off"
        autoCapitalize="off"
        spellCheck={false}
        readOnly={stage.pending || locked}
        maxLength={5000}
        onChange={(event) => onChange(event.target.value)}
      />
      {stage.error !== null && (
        <div role="alert" className="error-box">
          <p>Your answer was not saved.</p>
          {errorMessages(stage.error).map((message, index) => (
            <p key={index}>{message}</p>
          ))}
          {locked && (
            <button type="submit" disabled={stage.pending}>
              Try again
            </button>
          )}
        </div>
      )}
      {!locked && (
        <button type="submit" disabled={stage.pending} aria-busy={stage.pending || undefined}>
          Check answer
        </button>
      )}
      {stage.pending && <p className="card__saving">Checking your answer…</p>}
    </form>
  );
}

function AssessmentResult({
  labelId,
  assessment,
}: {
  labelId: string;
  assessment: AnswerAssessment;
}) {
  const { icon, label } = OUTCOME_LABELS[assessment.outcome];
  return (
    <section
      aria-labelledby={labelId}
      aria-live="polite"
      className={`panel card__result card__result--${assessment.outcome}`}
    >
      <h2 id={labelId}>Assessment</h2>
      <p className="card__outcome">
        <span aria-hidden="true">{icon}</span> {label}
      </p>
      <p>
        Correct answer: <strong>{assessment.canonical_answer}</strong>
      </p>
    </section>
  );
}

function RatingStep({
  stage,
  onRate,
  onNext,
}: {
  stage: RateStep;
  onRate: (value: number) => void;
  onNext: () => void;
}) {
  const busy = stage.pending || stage.advancing;
  return (
    <div className="panel card__rating">
      <fieldset disabled={stage.saved || busy}>
        <legend>Difficulty: how hard was it to recall?</legend>
        <div className="card__rating-buttons">
          {[1, 2, 3, 4, 5].map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={stage.value === value}
              onClick={() => onRate(value)}
            >
              {RATING_LABELS[value]}
            </button>
          ))}
        </div>
      </fieldset>
      <p role="status" className="card__saving">
        {stage.pending ? 'Saving rating…' : stage.saved ? 'Rating saved.' : ''}
      </p>
      {stage.error !== null && (
        <div role="alert" className="error-box">
          <p>Your rating was not saved.</p>
          {errorMessages(stage.error).map((message, index) => (
            <p key={index}>{message}</p>
          ))}
          <button
            type="button"
            disabled={busy}
            onClick={() => stage.value !== null && onRate(stage.value)}
          >
            Try again
          </button>
        </div>
      )}
      {stage.saved && (
        <button type="button" className="primary" disabled={busy} onClick={onNext}>
          Next card
        </button>
      )}
    </div>
  );
}
