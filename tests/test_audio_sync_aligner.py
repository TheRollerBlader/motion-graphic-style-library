"""Unit tests for Whisper JSON parsing, pause-beat detection, and Remotion keyframe alignment."""

import pytest

from motionstyle_core.audio_sync_aligner import (
    build_aligned_remotion_timeline,
    detect_pause_beats,
    parse_whisper_json_segments,
)


def test_parse_whisper_json_and_detect_pause_beats() -> None:
    payload = {
        "segments": [
            {
                "id": 0,
                "text": "Deterministic builds scale.",
                "start": 0.0,
                "end": 1.8,
                "words": [
                    {"word": "Deterministic", "start": 0.0, "end": 0.45, "probability": 0.96},
                    {"word": "builds", "start": 0.46, "end": 0.72, "probability": 0.99},
                    {"word": "scale.", "start": 1.25, "end": 1.75, "probability": 0.94},
                ],
            }
        ]
    }

    segments = parse_whisper_json_segments(payload, keyword_terms=["deterministic"])
    assert len(segments) == 1
    assert segments[0].words[0].emphasis == "keyword_pop"

    tagged = detect_pause_beats(segments, min_pause_gap_s=0.4)
    assert tagged[0].words[2].emphasis == "pause_beat"

    timeline = build_aligned_remotion_timeline(tagged, fps=30, style_name="editorial", min_hold_frames=5)
    assert timeline.total_frames == 54
    assert timeline.keyframes[0].frame == 0
    assert timeline.keyframes[0].ease_name.startswith("spring(")
    assert timeline.keyframes[1].duration_frames >= 5
    assert timeline.keyframes[2].emphasis == "pause_beat"


def test_parse_whisper_json_rejects_missing_segments() -> None:
    with pytest.raises(ValueError):
        parse_whisper_json_segments({"text": "no segments key"})
