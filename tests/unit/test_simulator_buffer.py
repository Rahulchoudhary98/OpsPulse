
from simulator.buffer import EventBuffer


def test_add_and_read(tmp_path):

    buffer = EventBuffer(
        str(tmp_path / "buffer.db")
    )

    try:
        buffer.add({"event_id": "event-1"})

        assert buffer.count() == 1

        assert buffer.peek()[0]["event"] == {
            "event_id": "event-1"
        }

    finally:
        buffer.close()


def test_duplicate_events_are_preserved(tmp_path):

    buffer = EventBuffer(
        str(tmp_path / "buffer.db")
    )

    try:
        event = {"event_id": "same-event"}

        buffer.add_many([event, event])

        rows = buffer.peek()

        assert len(rows) == 2

        assert rows[0]["buffer_id"] != rows[1]["buffer_id"]

    finally:
        buffer.close()


def test_fifo_order(tmp_path):

    buffer = EventBuffer(
        str(tmp_path / "buffer.db")
    )

    try:
        buffer.add_many([
            {"event_id": "first"},
            {"event_id": "second"},
            {"event_id": "third"},
        ])

        rows = buffer.peek(2)

        assert [
            row["event"]["event_id"]
            for row in rows
        ] == ["first", "second"]

    finally:
        buffer.close()


def test_remove_acknowledged_events(tmp_path):

    buffer = EventBuffer(
        str(tmp_path / "buffer.db")
    )

    try:
        buffer.add_many([
            {"event_id": "first"},
            {"event_id": "second"},
        ])

        first = buffer.peek(1)[0]

        buffer.remove([first["buffer_id"]])

        assert buffer.count() == 1

        assert buffer.peek()[0]["event"]["event_id"] == "second"

    finally:
        buffer.close()


def test_buffer_survives_restart(tmp_path):

    path = str(tmp_path / "buffer.db")

    buffer = EventBuffer(path)

    buffer.add({"event_id": "persistent"})

    buffer.close()

    restarted = EventBuffer(path)

    try:
        assert restarted.count() == 1

        assert restarted.peek()[0]["event"]["event_id"] == (
            "persistent"
        )

    finally:
        restarted.close()


def test_empty_buffer(tmp_path):

    buffer = EventBuffer(
        str(tmp_path / "buffer.db")
    )

    try:
        assert buffer.count() == 0
        assert buffer.peek() == []

        buffer.remove([])

    finally:
        buffer.close()
