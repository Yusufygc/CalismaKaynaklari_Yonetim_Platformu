from datetime import datetime, timedelta, timezone

from utils.freshness import freshness

NOW = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)


def test_freshness_bands():
    assert freshness(NOW - timedelta(hours=3), NOW) == ("bugün", "fresh")
    assert freshness(NOW - timedelta(days=12), NOW) == ("12 gün", "fresh")
    assert freshness(NOW - timedelta(days=30), NOW) == ("1 ay", "normal")
    assert freshness(NOW - timedelta(days=200), NOW) == ("6 ay", "normal")
    assert freshness(NOW - timedelta(days=365), NOW) == ("1 yıl", "stale")
    assert freshness(NOW - timedelta(days=800), NOW) == ("2 yıl", "stale")


def test_future_date_is_today():
    assert freshness(NOW + timedelta(days=2), NOW) == ("bugün", "fresh")


def test_naive_datetime_treated_as_utc():
    assert freshness(datetime(2026, 11, 24, 12), NOW) == ("10 gün", "fresh")
