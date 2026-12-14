
import json
from datetime import datetime

import pytest

from app.services.realtime import (
    STREAM_TOPICS,
    detect_changes,
    encode_sse,
    build_stream_payload,
)


@pytest.fixture
def versions():
    return {
        topic: [0, None]
        for topic in STREAM_TOPICS
    }


def test_no_changes(versions):
    assert detect_changes(
        versions,
        versions.copy(),
    ) == []


@pytest.mark.parametrize(
    "topic",
    STREAM_TOPICS,
)
def test_single_resource_change(versions, topic):
    current = versions.copy()

    current[topic] = [
        1,
        "2026-12-14T10:00:00+00:00",
    ]

    assert detect_changes(
        versions,
        current,
    ) == [topic]


def test_multiple_resource_changes(versions):
    current = versions.copy()

    current["devices"] = [2, "updated"]
    current["events"] = [5, "updated"]
    current["incidents"] = [1, "updated"]

    assert detect_changes(
        versions,
        current,
    ) == [
        "devices",
        "events",
        "incidents",
    ]


def test_update_without_count_change(versions):
    previous = versions.copy()
    current = versions.copy()

    previous["incidents"] = [5, "old"]
    current["incidents"] = [5, "new"]

    assert detect_changes(
        previous,
        current,
    ) == ["incidents"]


def test_sse_message_format():
    message = encode_sse(
        "update",
        {"changed": ["devices"]},
    )

    assert message.startswith("event: update\n")
    assert message.endswith("\n\n")

    data_line = message.splitlines()[1]

    payload = json.loads(
        data_line.removeprefix("data: ")
    )

    assert payload["changed"] == ["devices"]


def test_sse_payload_with_newlines():
    message = encode_sse(
        "update",
        {"message": "line one\nline two"},
    )

    lines = message.splitlines()

    payload = json.loads(
        lines[1].removeprefix("data: ")
    )

    assert payload["message"] == (
        "line one\nline two"
    )


def test_invalid_sse_event_name():
    with pytest.raises(ValueError):
        encode_sse(
            "update\ninvalid",
            {},
        )


def test_stream_payload():
    payload = build_stream_payload(
        ["events", "incidents"]
    )

    assert payload["changed"] == [
        "events",
        "incidents",
    ]

    timestamp = datetime.fromisoformat(
        payload["timestamp"]
    )

    assert timestamp.tzinfo is not None


def test_snapshot_contains_all_topics():
    payload = build_stream_payload(
        list(STREAM_TOPICS)
    )

    assert len(payload["changed"]) == 6
    assert set(payload["changed"]) == set(
        STREAM_TOPICS
    )
