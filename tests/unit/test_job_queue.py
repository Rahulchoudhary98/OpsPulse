
import pytest

from app.services.job_queue import (
    calculate_retry_delay,
)


@pytest.mark.parametrize(
    "attempts,expected",
    [
        (1, 2),
        (2, 4),
        (3, 8),
        (4, 16),
        (5, 32),
        (6, 60),
        (10, 60),
    ],
)
def test_exponential_backoff(
    attempts,
    expected,
):

    result = calculate_retry_delay(
        attempts=attempts,
        base_seconds=2,
        max_seconds=60,
        jitter=False,
    )

    assert result == expected


def test_custom_retry_configuration():

    result = calculate_retry_delay(
        attempts=3,
        base_seconds=5,
        max_seconds=100,
        jitter=False,
    )

    assert result == 20


def test_retry_delay_cap():

    result = calculate_retry_delay(
        attempts=20,
        base_seconds=2,
        max_seconds=30,
        jitter=False,
    )

    assert result == 30


def test_retry_jitter_bounds():

    for _ in range(100):

        result = calculate_retry_delay(
            attempts=3,
            base_seconds=2,
            max_seconds=60,
            jitter=True,
        )

        assert 6.4 <= result <= 9.6


def test_jitter_respects_maximum():

    for _ in range(100):

        result = calculate_retry_delay(
            attempts=10,
            base_seconds=2,
            max_seconds=60,
            jitter=True,
        )

        assert 48 <= result <= 60


@pytest.mark.parametrize(
    "attempts",
    [0, -1, -10],
)
def test_invalid_attempts(attempts):

    with pytest.raises(ValueError):

        calculate_retry_delay(
            attempts=attempts,
        )


@pytest.mark.parametrize(
    "base_seconds,max_seconds",
    [
        (0, 60),
        (-2, 60),
        (2, 0),
        (2, -60),
    ],
)
def test_invalid_retry_configuration(
    base_seconds,
    max_seconds,
):

    with pytest.raises(ValueError):

        calculate_retry_delay(
            attempts=1,
            base_seconds=base_seconds,
            max_seconds=max_seconds,
        )
