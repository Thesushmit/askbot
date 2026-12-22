from askbot.core.rate_limit import SlidingWindowRateLimiter


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def test_blocks_after_limit_and_reports_wait() -> None:
    clock = Clock()
    limiter = SlidingWindowRateLimiter(2, 60, clock=clock)
    assert limiter.check("ip") is None
    clock.now = 10
    assert limiter.check("ip") is None
    wait = limiter.check("ip")
    assert wait is not None
    assert 49 < wait <= 50


def test_window_slides() -> None:
    clock = Clock()
    limiter = SlidingWindowRateLimiter(1, 60, clock=clock)
    assert limiter.check("ip") is None
    assert limiter.check("ip") is not None
    clock.now = 61
    assert limiter.check("ip") is None


def test_keys_are_independent_and_zero_disables() -> None:
    limiter = SlidingWindowRateLimiter(1, 60, clock=Clock())
    assert limiter.check("a") is None
    assert limiter.check("b") is None
    off = SlidingWindowRateLimiter(0)
    assert all(off.check("a") is None for _ in range(100))


def test_memory_is_bounded() -> None:
    limiter = SlidingWindowRateLimiter(5, 60, clock=Clock(), max_keys=10)
    for i in range(50):
        limiter.check(f"ip{i}")
    assert len(limiter._hits) <= 10
