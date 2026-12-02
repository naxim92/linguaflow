"""Card reservation and the next-card result variants over HTTP.

api-test-plan.md: API-06, API-07; CT-10 to CT-13.
"""

from __future__ import annotations

# Session filters that leave exactly one eligible seeded word.
ONLY_DOM = {"tags": ["home"], "parts_of_speech": ["noun"]}


def test_next_card_reserves_matching_word_and_updates_quota(decks, decks_test_data, row_count):
    """CT-10: a card matches the context and batch CEFR; the quota reflects it."""
    session = decks.create_session()

    result = decks.next_card(session["id"])

    assert result["kind"] == "card"
    card = result["card"]
    assert card["session_id"] == session["id"]
    assert card["state"] == "awaiting_answer"
    assert card["learning_language"] == "ru"
    assert card["interface_locale"] == "en-US"
    assert card["prompt"] in decks_test_data.eligible_item_ids
    assert result["quota"] == {"limit": 3, "presented": 1, "remaining": 2}
    assert decks.get_session(session["id"])["current_card"]["id"] == card["id"]
    assert row_count("card_presentation") == 1


def test_next_card_honors_both_filters(decks):
    """CT-06: cards satisfy the tag and part-of-speech filters together."""
    session = decks.create_session({"tags": ["travel"], "parts_of_speech": ["verb"]})

    card = decks.reserve_card(session["id"])

    assert card["prompt"] == "ехать"
    assert card["part_of_speech"] == "verb"
    assert "travel" in card["tags"]


def test_no_matching_words_does_not_broaden_filters_or_reserve(decks, row_count):
    """CT-11 / API-07: exhausted filters report no_matching_words."""
    session = decks.create_session(ONLY_DOM)
    decks.practice(session["id"], "house")

    result = decks.next_card(session["id"])

    assert result["kind"] == "no_matching_words"
    assert result["quota"] == {"limit": 3, "presented": 1, "remaining": 2}
    assert row_count("card_presentation") == 1
    resumed = decks.get_session(session["id"])
    assert (resumed["filters"]["tags"], resumed["filters"]["parts_of_speech"]) == (["home"], ["noun"])


def test_word_presented_in_another_session_is_not_repeated(decks, row_count):
    """API-06 / D-006: no repeat within the daily batch across sessions."""
    first = decks.create_session(ONLY_DOM)
    decks.practice(first["id"], "house")
    second = decks.create_session(ONLY_DOM)

    result = decks.next_card(second["id"])

    assert result["kind"] == "no_matching_words"
    assert row_count("card_presentation") == 1


def test_daily_limit_is_shared_and_never_exceeded(decks, decks_test_data, row_count):
    """CT-12 / API-06: unique words up to the quota, then daily_limit_reached."""
    session = decks.create_session()
    prompts = [decks.practice(session["id"], "wrong")[0]["prompt"] for _ in range(3)]

    result = decks.next_card(session["id"])
    other_session = decks.create_session()
    other_result = decks.next_card(other_session["id"])

    assert len(set(prompts)) == 3
    assert set(prompts) <= set(decks_test_data.eligible_item_ids)
    assert result["kind"] == "daily_limit_reached"
    assert result["quota"] == {"limit": 3, "presented": 3, "remaining": 0}
    assert other_result["kind"] == "daily_limit_reached"
    assert row_count("card_presentation") == 3
    status = decks.daily_batch()
    assert (status["presented_count"], status["remaining_count"]) == (3, 0)


def test_completed_session_reports_session_complete(decks, db_connection, row_count):
    """CT-13: a completed session yields session_complete, not a card."""
    session = decks.create_session()
    db_connection.execute(
        "UPDATE decks.practice_session SET status = 'complete', completed_at = now() WHERE id = %s",
        (session["id"],),
    )

    result = decks.next_card(session["id"])

    assert result["kind"] == "session_complete"
    assert row_count("card_presentation") == 0


def test_cannot_advance_before_rating_current_card(decks, row_count):
    """api.md rule 3: advancing before rating the previous card is 409."""
    session = decks.create_session()
    card = decks.reserve_card(session["id"])

    decks.problem("reserveNextCard", 409, None, path_params={"sessionId": session["id"]})
    decks.answer(card["id"], "wrong")
    decks.problem("reserveNextCard", 409, "CARD_NOT_RATED", path_params={"sessionId": session["id"]})

    assert row_count("card_presentation") == 1
