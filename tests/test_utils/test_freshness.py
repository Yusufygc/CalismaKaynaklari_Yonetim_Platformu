from datetime import datetime, timedelta, timezone

from utils.freshness import freshness
from utils.linkedin_utils import activity_published_at

NOW = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)


def test_published_at_from_urn():
    ms = int(datetime(2025, 3, 1, tzinfo=timezone.utc).timestamp() * 1000)
    assert activity_published_at(f"urn:li:activity:{ms << 22}") == datetime(2025, 3, 1, tzinfo=timezone.utc)


def test_published_at_rejects_bad_urn():
    assert activity_published_at("urn:li:activity:abc") is None
    assert activity_published_at(None) is None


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


def test_published_at_oversized_urn_is_none():
    assert activity_published_at("urn:li:activity:99999999999999999999999") is None
