# Decks: answer assessment formulas

**Status:** `READY FOR REVIEW`

This document defines the server-side formula for classifying a submitted translation as green, yellow, or red. The API computes the result; clients only display it.

## Inputs and normalization

Let `u` be the submitted answer and `a_i` each accepted answer for the card's interface locale. Apply Unicode case folding only:

`U = casefold(u)` and `A_i = casefold(a_i)`

Do not trim, normalize whitespace, remove punctuation, or strip diacritics. Compute string lengths and edit distance in Unicode code points after case folding.

## Distance and error percentage

Levenshtein distance `D(U, A_i)` is the minimum number of single-character insertions, deletions, and substitutions needed to transform `U` into `A_i`. An insertion or deletion costs 1; a substitution costs 1 (and matching characters cost 0).

For each accepted answer, define:

`E_i = 100 × D(U, A_i) / max(|U|, |A_i|)`

The content rules require every accepted answer to be non-empty, so the denominator is nonzero. For multiple accepted answers, use the minimum error percentage:

`E = min_i(E_i)`

## Classification

Let `T` be the configured near-answer threshold, expressed as a percentage; its proposed initial value is `20`.

- **Green (exact):** `exists i: U = A_i`.
- **Yellow (near):** no exact match and `E ≤ T`.
- **Red (incorrect):** no exact match and `E > T`.

The exact-match rule takes precedence. The threshold comparison is inclusive for yellow. Missing or empty submitted answers are red when accepted answers are non-empty.

## Example

Expected answer `держать, занимать` and submitted answer `ДЕРЖАТЬ, ЗАНИМАТЬ` become equal after case folding, so the result is green. The submitted answer `держать занимать` has a missing comma; that character remains significant and is assessed by the distance formula.

## Configuration and persistence

Store `T` as a module setting in PostgreSQL. Persist the assessment result, the selected closest accepted answer, edit distance, error percentage, and the threshold used with the attempt, so the decision can be explained later if configuration changes.

## Learner progress and review priority

For progress calculations, green and yellow assessments are successful attempts; red assessments are unsuccessful. Let `g`, `y`, and `r` be the counts of green, yellow, and red assessments in the selected scope, and `n = g + y + r`.

### Progress summaries

- Attempts: `n`.
- Successful attempts: `s = g + y`.
- Success rate: `s / n` when `n > 0`; otherwise show “no attempts” rather than 0%.
- Green, yellow, and red rates may also be shown separately as `g/n`, `y/n`, and `r/n` when `n > 0`.
- Mean reported difficulty: arithmetic mean of recorded 1–5 ratings in the scope; omit it when there are no ratings.

The scope is the requested calendar period, using the application's configured timezone. Filter attempts by their assessment timestamp. Overall user success rate is calculated from attempt counts, not as an unweighted average of per-word rates.

### Per-word mastery estimate

For each word, count all its assessed attempts across the user's progress identity (user, learning language, and CEFR level): `s_w = green + yellow`, `f_w = red`, `n_w = s_w + f_w`.

Use a Beta(1,1) prior to avoid treating a word with one successful attempt as fully mastered:

`M_w = (s_w + 1) / (n_w + 2)`

`M_w` is between 0 and 1. A word with no history starts at `M_w = 0.5`.

### Review priority

Normalize the mean difficulty rating for the word, `R_w` (scale 1–5), to `[0,1]`:

`D_w = (R_w - 1) / 4`

When no rating exists, use neutral difficulty `D_w = 0.5`. Let `t_w` be whole elapsed days since the most recent assessed attempt. For a word with no history, set `t_w = 7`.

`U_w = min(t_w / 7, 1)`

Calculate a priority score, with larger values selected sooner:

`P_w = 0.50 × (1 - M_w) + 0.30 × D_w + 0.20 × U_w`

The initial coefficients sum to 1.0. Thus weak mastery contributes most, learner-reported difficulty next, and time since review adds an urgency boost capped at seven days. Ratings are averaged over all recorded ratings for that word; answers count equally in mastery regardless of their age. These constants are module policy defaults and should be configurable for later tuning.

### Mixing and selection

First apply language, batch CEFR snapshot, session filters, and daily-batch exclusion rules to find eligible words. Rank eligible words by descending `P_w`; break ties with a uniformly random order. To keep practice mixed, choose between:

- with probability `0.80`, take the highest-priority remaining word;
- with probability `0.20`, take a uniformly random remaining eligible word.

Use a server-side random source. Remove the selected word from the candidate set before selecting again. This preserves a clear priority bias while allowing exploration; `0.80` is an initial configurable policy value.

Progress and priority are computed server-side. Store or derive the component counts and scores from persisted attempts and ratings; do not accept them from the client.
