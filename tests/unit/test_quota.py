from askbot.providers.quota import QuotaCache
from tests.conftest import FakeClock


def test_exhaustion_expires() -> None:
    clock = FakeClock()
    cache = QuotaCache(clock)
    assert not cache.is_exhausted("a")
    cache.mark_exhausted("a", 60)
    assert cache.is_exhausted("a")
    clock.now += 61
    assert not cache.is_exhausted("a")
