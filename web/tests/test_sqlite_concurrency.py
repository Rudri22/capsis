"""Room confirmation waits for another local writer instead of failing its lock upgrade."""

import threading

import pytest
from django.conf import settings
from django.db.backends.sqlite3.base import DatabaseWrapper

pytestmark = pytest.mark.django_db(transaction=True)


def test_sqlite_room_confirmation_and_connector_write_serialize(tmp_path):
    if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
        pytest.skip("Local SQLite concurrency behavior only")
    config = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(tmp_path / "rooms.sqlite3"),
        "OPTIONS": dict(settings.DATABASES["default"].get("OPTIONS", {})),
        "CONN_MAX_AGE": 0,
        "CONN_HEALTH_CHECKS": False,
        "AUTOCOMMIT": True,
        "ATOMIC_REQUESTS": False,
        "TIME_ZONE": None,
        "TEST": {},
    }
    seed = DatabaseWrapper(config)
    with seed.cursor() as cursor:
        cursor.execute("CREATE TABLE rooms (capacity INTEGER, confirmed INTEGER)")
        cursor.execute("INSERT INTO rooms VALUES (12, 0)")
    seed.close()
    first_ready = threading.Event()
    second_attempt = threading.Event()
    release_first = threading.Event()
    second_done = threading.Event()
    failures = []
    observed = []

    def first():
        db = DatabaseWrapper(config)
        try:
            db.ensure_connection()
            db._start_transaction_under_autocommit()
            db.cursor().execute("SELECT capacity FROM rooms").fetchone()
            first_ready.set()
            assert release_first.wait(5)
            db.cursor().execute("UPDATE rooms SET confirmed=1")
            db.commit()
        except BaseException as exc:
            failures.append(exc)
        finally:
            db.close()

    def second():
        db = DatabaseWrapper(config)
        try:
            assert first_ready.wait(5)
            second_attempt.set()
            db.ensure_connection()
            db._start_transaction_under_autocommit()
            observed.append(db.cursor().execute("SELECT confirmed FROM rooms").fetchone()[0])
            db.cursor().execute("UPDATE rooms SET capacity=12")
            db.commit()
        except BaseException as exc:
            failures.append(exc)
        finally:
            db.close()
            second_done.set()

    one = threading.Thread(target=first)
    two = threading.Thread(target=second)
    one.start()
    two.start()
    try:
        assert second_attempt.wait(5)
        assert not second_done.wait(0.1), "Second writer bypassed the reservation"
    finally:
        release_first.set()
        one.join(5)
        two.join(5)
    assert not one.is_alive() and not two.is_alive()
    assert not failures
    assert observed == [1]
