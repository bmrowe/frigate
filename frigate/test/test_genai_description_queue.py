"""Descriptions reach the GenAI provider one at a time; summaries don't wait."""

import json
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

from frigate.genai import GenAIClient

REVIEW = {
    "id": "1.0-abc",
    "camera": "Pool",
    "zones": [],
    "start": "Monday, 10:10 AM",
    "duration": 10,
    "unified_objects": ["person"],
}
RESPONSE = json.dumps(
    {
        "observations": ["A person walks."],
        "scene": "A person walks.",
        "title": "person walks",
        "shortSummary": "A person walks.",
        "confidence": 0.9,
        "potential_threat_level": 0,
    }
)


class RecordingClient(GenAIClient):
    """Counts how many requests are in flight at once."""

    def __init__(self, fail_first: bool = False) -> None:
        super().__init__(MagicMock())
        self.lock = threading.Lock()
        self.active = 0
        self.peak = 0
        self.calls: list[dict] = []
        self.fail_first = fail_first

    def _send(self, prompt, images, response_format=None, **kwargs):
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)
            self.calls.append({"images": images, "format": response_format, **kwargs})
            first = len(self.calls) == 1
        try:
            time.sleep(0.05)
            if first and self.fail_first:
                raise RuntimeError("provider went away")
            return RESPONSE
        finally:
            with self.lock:
                self.active -= 1

    def describe(self, captions=None):
        return self.generate_review_description(
            REVIEW, [b"a", b"b"], [], None, False, "", "detailed", captions
        )


def run_all(targets) -> None:
    threads = [threading.Thread(target=t) for t in targets]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert not any(t.is_alive() for t in threads)


class TestDescriptionQueue(unittest.TestCase):
    def test_review_burst_is_sent_one_at_a_time(self) -> None:
        client = RecordingClient()
        results = []
        run_all([lambda: results.append(client.describe())] * 6)

        self.assertEqual(client.peak, 1)
        self.assertEqual(len(client.calls), 6)
        self.assertTrue(all(r and r.title == "Person walks" for r in results))

    def test_review_and_object_descriptions_share_the_queue(self) -> None:
        client, other = RecordingClient(), RecordingClient()
        other.lock = client.lock
        peak = []

        def watch(c):
            def send(*args, **kwargs):
                with client.lock:
                    client.active += 1
                    peak.append(client.active)
                time.sleep(0.05)
                with client.lock:
                    client.active -= 1
                return RESPONSE

            c._send = send

        watch(client)
        watch(other)
        with patch(
            "frigate.genai.build_object_description_prompt", return_value="prompt"
        ):
            run_all(
                [
                    client.describe,
                    lambda: other.generate_object_description(None, [b"a"], None),
                ]
                * 3
            )

        self.assertEqual(len(peak), 6)
        self.assertEqual(max(peak), 1)

    def test_failed_request_frees_the_queue(self) -> None:
        client = RecordingClient(fail_first=True)

        with self.assertRaises(RuntimeError):
            client.describe()

        results = []
        run_all([lambda: results.append(client.describe())])
        self.assertEqual(results[0].title, "Person walks")

    def test_frame_captions_and_format_reach_the_provider(self) -> None:
        client = RecordingClient()
        client.describe(["Frame 1", "Frame 2"])

        self.assertEqual(client.calls[0]["image_captions"], ["Frame 1", "Frame 2"])
        self.assertIsNotNone(client.calls[0]["format"])

    def test_summary_does_not_wait_for_descriptions(self) -> None:
        client = RecordingClient()
        release = threading.Event()
        started = threading.Event()

        def slow(*args, **kwargs):
            started.set()
            release.wait(5)
            return RESPONSE

        client._send = slow
        description = threading.Thread(target=client.describe)
        description.start()
        self.assertTrue(started.wait(5))

        client._send = lambda *args, **kwargs: "summary"
        try:
            begin = time.monotonic()
            summary = client.generate_review_summary(0, 1, [], None, False)
            self.assertEqual(summary, "summary")
            self.assertLess(time.monotonic() - begin, 1)
        finally:
            release.set()
            description.join(5)


if __name__ == "__main__":
    unittest.main()
