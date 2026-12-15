import sqlite3
from datetime import timedelta

import pytest

from services import (
    book_slot,
    cancel_booking,
    complete_booking,
    create_offer,
    get_member_balance,
    get_state,
    init_db,
    iso,
    now_utc,
    rate_booking,
    parse_dt,
    seed_demo_data,
    shift_booking_time,
)


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:", timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    init_db(connection)
    seed_demo_data(connection)
    yield connection
    connection.close()


def test_successful_booking_debits_wallet_and_writes_ledger(conn):
    result = book_slot(conn, "m2", "o1-s3")

    assert result["ok"] is True
    assert result["balance"] == 7
    state = get_state(conn, "m2")
    assert state["balance"] == 7
    assert state["ledger_sum"] == -3
    assert state["ledger"][0]["type"] == "Booking"
    assert state["ledger"][0]["amount"] == -3
    assert state["ledger"][0]["running_balance"] == 7


def test_own_offer_is_blocked(conn):
    result = book_slot(conn, "m1", "o1-s3")
    assert result["ok"] is False
    assert "own offer" in result["message"].lower()
    assert get_member_balance(conn, "m1") == 10


def test_taken_slot_is_blocked_for_second_learner(conn):
    first = book_slot(conn, "m2", "o1-s3")
    second = book_slot(conn, "m3", "o1-s3")

    assert first["ok"] is True
    assert second["ok"] is False
    assert "taken" in second["message"].lower()
    assert get_member_balance(conn, "m3") == 10


def test_insufficient_credits_are_blocked(conn):
    assert book_slot(conn, "m2", "o1-s3")["ok"] is True
    assert book_slot(conn, "m2", "o1-s4")["ok"] is True
    result = book_slot(conn, "m2", "o8-s1")

    assert result["ok"] is False
    assert "not enough credits" in result["message"].lower()
    assert get_member_balance(conn, "m2") == 4


def test_three_active_booking_limit_is_enforced(conn):
    slots = [iso(now_utc() + timedelta(hours=h)) for h in (1, 4, 7, 10)]
    created = create_offer(conn, "m2", {
        "title": "Regression test offer",
        "category": "Programming",
        "level": "Beginner",
        "duration": 30,
        "cost": 1,
        "slots": slots,
    })
    assert created["ok"] is True

    offer_id = created["offer_id"]
    for index in range(1, 4):
        assert book_slot(conn, "m3", f"{offer_id}-s{index}")["ok"] is True

    fourth = book_slot(conn, "m3", f"{offer_id}-s4")
    assert fourth["ok"] is False
    assert "at most 3" in fourth["message"].lower()
    assert get_member_balance(conn, "m3") == 7


def test_overlapping_session_is_blocked(conn):
    first = book_slot(conn, "m2", "o2-s1")
    overlapping = book_slot(conn, "m2", "o3-s1")

    assert first["ok"] is True
    assert overlapping["ok"] is False
    assert "overlap" in overlapping["message"].lower()
    assert get_member_balance(conn, "m2") == 6


def test_past_slot_is_blocked(conn):
    past_start = iso(now_utc() - timedelta(hours=1))
    past_end = iso(now_utc() - timedelta(minutes=30))
    conn.execute(
        "UPDATE slots SET start_at=?, end_at=? WHERE id=?",
        (past_start, past_end, "o1-s3"),
    )
    conn.commit()

    result = book_slot(conn, "m2", "o1-s3")
    assert result["ok"] is False
    assert "past" in result["message"].lower()
    assert get_member_balance(conn, "m2") == 10


def test_cancellation_with_more_than_two_hours_remaining_refunds_fully(conn):
    booked = book_slot(conn, "m2", "o1-s3")
    assert booked["ok"] is True
    assert shift_booking_time(conn, "m1", booked["booking_id"], 5)["ok"] is True

    cancelled = cancel_booking(conn, "m2", booked["booking_id"])
    assert cancelled["ok"] is True
    assert cancelled["refund"] == 3
    assert cancelled["balance"] == 10
    assert conn.execute(
        "SELECT COUNT(*) FROM ledger WHERE member_id=? AND booking_id=? AND type='Refund'",
        ("m2", booked["booking_id"]),
    ).fetchone()[0] == 1


def test_cancellation_within_two_hours_refunds_half_rounded_down(conn):
    booked = book_slot(conn, "m2", "o1-s3")
    assert booked["ok"] is True
    assert shift_booking_time(conn, "m1", booked["booking_id"], 1)["ok"] is True

    cancelled = cancel_booking(conn, "m2", booked["booking_id"])
    assert cancelled["ok"] is True
    assert cancelled["refund"] == 1
    assert cancelled["balance"] == 8
    state = get_state(conn, "m2")
    assert state["ledger_sum"] == -2


def test_completion_awards_mentor_once_and_rating_is_limited_to_one(conn):
    booked = book_slot(conn, "m2", "o1-s3")
    assert booked["ok"] is True
    assert shift_booking_time(conn, "m1", booked["booking_id"], -1)["ok"] is True

    completed = complete_booking(conn, "m1", booked["booking_id"])
    assert completed["ok"] is True
    assert completed["balance"] == 13
    duplicate_completion = complete_booking(conn, "m1", booked["booking_id"])
    assert duplicate_completion["ok"] is False
    assert get_member_balance(conn, "m1") == 13

    assert rate_booking(conn, "m2", booked["booking_id"], 5)["ok"] is True
    assert rate_booking(conn, "m2", booked["booking_id"], 4)["ok"] is False


def test_booking_and_wallet_survive_database_reopen(tmp_path):
    db_path = tmp_path / "skillswap-test.db"
    first_connection = sqlite3.connect(db_path)
    first_connection.row_factory = sqlite3.Row
    first_connection.execute("PRAGMA foreign_keys = ON")
    init_db(first_connection)
    seed_demo_data(first_connection)
    booked = book_slot(first_connection, "m2", "o1-s3")
    first_connection.close()

    reopened = sqlite3.connect(db_path)
    reopened.row_factory = sqlite3.Row
    reopened.execute("PRAGMA foreign_keys = ON")
    init_db(reopened)
    state = get_state(reopened, "m2")

    assert booked["ok"] is True
    assert state["balance"] == 7
    assert len(state["my_sessions"]) == 3
    assert any(item["id"] == booked["booking_id"] for item in state["my_sessions"])
    reopened.close()


def test_one_credit_cancellation_records_zero_refund_ledger_row(conn):
    booked = book_slot(conn, "m2", "o11-s3")
    assert booked["ok"] is True
    assert shift_booking_time(conn, "m1", booked["booking_id"], 1)["ok"] is True

    cancelled = cancel_booking(conn, "m2", booked["booking_id"])
    assert cancelled["ok"] is True
    assert cancelled["refund"] == 0
    row = conn.execute(
        "SELECT type, amount FROM ledger WHERE member_id=? AND booking_id=? AND type='Refund'",
        ("m2", booked["booking_id"]),
    ).fetchone()
    assert row is not None
    assert row["amount"] == 0


def test_seed_slots_cover_seven_days_and_o12_remains_fully_booked(conn):
    state = get_state(conn, "m1")
    offers = {offer["id"]: offer for offer in state["offers"]}
    assert len(offers["o1"]["slots"]) == 6
    assert len(offers["o14"]["slots"]) == 4
    assert offers["o12"]["open_slots"] == 0
    latest = max(offers["o1"]["slots"], key=lambda slot: slot["start_at"])
    assert (parse_dt(latest["start_at"]) - now_utc()).total_seconds() > 5 * 24 * 3600
    assert isinstance(offers["o1"]["avg_rating"], float)


def test_invalid_completion_and_offer_creation_are_rejected(conn):
    booked = book_slot(conn, "m2", "o1-s3")
    assert booked["ok"] is True
    early = complete_booking(conn, "m1", booked["booking_id"])
    assert early["ok"] is False

    invalid_offer = create_offer(conn, "m2", {
        "title": "", "category": "Programming", "level": "Beginner",
        "duration": 30, "cost": 2, "slots": [],
    })
    assert invalid_offer["ok"] is False
