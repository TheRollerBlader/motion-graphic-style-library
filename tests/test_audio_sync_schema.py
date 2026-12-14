"""Unit tests for Whisper-to-Remotion audio-visual sync schema contracts."""

import pytest

from motionstyle_core.audio_sync_schema import (
    WhisperTranscriptSegment,
    WordTimestampCue,
    build_sync_timeline_skeleton,
)


def test_word_cue_and_segment_validation() -> None:
    with pytest.raises(ValueError):
        WordTimestampCue(word="hello", start_s=1.5, end_s=1.0)

    with pytest.raises(ValueError):
        WordTimestampCue(word="hello", start_s=0.0, end_s=0.5, probability=1.2)

    c1 = WordTimestampCue(word="Kinetic", start_s=0.4, end_s=0.8, emphasis="keyword_pop")
    c2 = WordTimestampCue(word="motion", start_s=0.1, end_s=0.3)
    with pytest.raises(ValueError):
        WhisperTranscriptSegment(
            segment_id=0,
            text="Kinetic motion",
            start_s=0.0,
            end_s=1.0,
            words=(c1, c2),
        )


def test_build_sync_timeline_skeleton_frame_quantization() -> None:
    seg = WhisperTranscriptSegment(
        segment_id=0,
        text="Build faster systems",
        start_s=0.0,
        end_s=1.5,
        words=(
            WordTimestampCue(word="Build", start_s=0.0, end_s=0.4, emphasis="normal"),
            WordTimestampCue(word="faster", start_s=0.4, end_s=0.9, emphasis="keyword_pop"),
            WordTimestampCue(word="systems", start_s=0.9, end_s=1.5, emphasis="callout"),
        ),
    )
    timeline = build_sync_timeline_skeleton([seg], fps=30, style_name="swiss")
    assert timeline.total_frames == 45
    assert len(timeline.keyframes) == 3
    assert timeline.keyframes[0].frame == 0
    assert timeline.keyframes[0].duration_frames == 12
    assert timeline.keyframes[1].frame == 12
    assert timeline.keyframes[1].emphasis == "keyword_pop"
    assert timeline.keyframes[2].frame == 27
    assert timeline.to_dict()["style_name"] == "swiss"
