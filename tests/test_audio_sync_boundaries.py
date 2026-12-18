"""Boundary and invariant tests for Whisper audio sync parsing and Remotion alignment."""

import pytest

from motionstyle_core.audio_sync_aligner import (
    build_aligned_remotion_timeline,
    detect_pause_beats,
    parse_whisper_json_segments,
)
from motionstyle_core.audio_sync_schema import (
    WhisperTranscriptSegment,
    WordTimestampCue,
)


def test_parse_whisper_strips_keyword_punctuation_and_clamps_probabilities() -> None:
    payload = {
        "segments": [
            {
                "id": 0,
                "text": "Launch, now!",
                "start": 0.0,
                "end": 1.2,
                "words": [
                    {"word": "Launch,", "start": 0.1, "end": 0.5, "probability": 1.4},
                    {"word": "now!", "start": 0.6, "end": 1.0, "probability": -0.2},
                    {"word": "   ", "start": 1.0, "end": 1.1},
                ],
            }
        ]
    }
    segments = parse_whisper_json_segments(payload, keyword_terms=["  LAUNCH  "])
    assert len(segments) == 1
    words = segments[0].words
    assert len(words) == 2
    assert words[0].emphasis == "keyword_pop"
    assert words[0].probability == 1.0
    assert words[1].emphasis == "normal"
    assert words[1].probability == 0.0

    with pytest.raises(ValueError, match="segments"):
        parse_whisper_json_segments({"segments": "invalid"})


def test_detect_pause_beats_threshold_boundary_and_validation() -> None:
    seg = WhisperTranscriptSegment(
        segment_id=0,
        text="one two three",
        start_s=0.0,
        end_s=2.0,
        words=(
            WordTimestampCue("one", 0.0, 0.3, emphasis="normal"),
            WordTimestampCue("two", 0.64, 0.9, emphasis="normal"),  # gap 0.34 < 0.35
            WordTimestampCue("three", 1.25, 1.6, emphasis="normal"),  # gap 0.35 >= 0.35
        ),
    )
    annotated = detect_pause_beats([seg], min_pause_gap_s=0.35)
    assert [w.emphasis for w in annotated[0].words] == ["normal", "normal", "pause_beat"]

    with pytest.raises(ValueError, match="min_pause_gap_s"):
        detect_pause_beats([seg], min_pause_gap_s=0.0)


def test_aligned_timeline_prevents_frame_collisions_and_clamps_hold_frames() -> None:
    seg = WhisperTranscriptSegment(
        segment_id=0,
        text="fast burst long",
        start_s=0.0,
        end_s=5.0,
        words=(
            WordTimestampCue("fast", 0.0, 0.01, emphasis="keyword_pop"),
            WordTimestampCue("burst", 0.01, 0.03, emphasis="normal"),
            WordTimestampCue("long", 1.0, 4.5, emphasis="callout"),
        ),
    )
    timeline = build_aligned_remotion_timeline(
        [seg],
        fps=30,
        min_hold_frames=4,
        max_hold_frames=20,
    )
    kfs = timeline.keyframes
    assert len(kfs) == 3
    # Minimum hold duration enforced
    assert kfs[0].duration_frames == 4
    # Same-frame rounded cue (round(0.01*30)=0) is bumped to strictly monotonic frame = 1
    assert kfs[1].frame == kfs[0].frame + 1
    # Long hold clamped to max_hold_frames
    assert kfs[2].duration_frames == 20
    assert timeline.total_frames == 150

    with pytest.raises(ValueError, match="fps"):
        build_aligned_remotion_timeline([seg], fps=0)
    with pytest.raises(ValueError, match="Invalid hold frame"):
        build_aligned_remotion_timeline([seg], min_hold_frames=10, max_hold_frames=5)
