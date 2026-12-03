// Frontend names for the Decks wire types. Every type here is derived from the
// declarations generated from docs/modules/decks/openapi.yaml
// (`npm run api:generate`), so `npm run typecheck` fails when frontend use
// drifts from the contract.
import type { components } from './generated/decks';

type Schemas = components['schemas'];

export type CefrLevel = Schemas['CefrLevel'];
export type SessionStatus = Schemas['SessionStatus'];
export type DailyBatchStatus = Schemas['DailyBatchStatus'];
export type AvailableFilters = Schemas['AvailableFilters'];
export type SessionFilters = Schemas['SessionFilters'];
export type CreateSessionRequest = Schemas['CreateSessionRequest'];
export type SessionSummary = Schemas['SessionSummary'];
export type Session = Schemas['Session'];
export type Problem = Schemas['Problem'];
export type Card = Schemas['Card'];
export type CardState = Card['state'];
export type QuotaUsage = Schemas['QuotaUsage'];
export type NextCardResult = Schemas['NextCardResult'];
export type AssessmentOutcome = Schemas['AssessmentOutcome'];
export type AssessmentColor = Schemas['AssessmentColor'];
export type SubmitAnswerRequest = Schemas['SubmitAnswerRequest'];
export type AnswerAssessment = Schemas['AnswerAssessment'];
export type SetRatingRequest = Schemas['SetRatingRequest'];
export type Rating = Schemas['Rating'];
export type ProgressSummary = Schemas['ProgressSummary'];
export type ProgressPeriod = ProgressSummary['period'];
