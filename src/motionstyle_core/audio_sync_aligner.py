"""Whisper JSON parsing, keyword/pause-beat tagging, and frame-snapped Remotion alignment."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from motionstyle_core.audio_sync_schema import (
    AudioVisualSyncTimeline,
    RemotionSyncKeyframe,
    SyncEmphasisRole,
    WhisperTranscriptSegment,
    WordTimestampCue,
)


def parse_whisper_json_segments(
    payload: Mapping[str, Any],
    *,
    keyword_terms: Iterable[str] = (),
) -> list[WhisperTranscriptSegment]:
    """Parses OpenAI/faster-whisper JSON output into validated WhisperTranscriptSegment items."""
    raw_segments = payload.get("segments")
    if not isinstance(raw_segments, list):
        raise ValueError("Whisper JSON payload must include a 'segments' list")

    normalized_keywords = {term.strip().lower() for term in keyword_terms if term.strip()}
    parsed_segments: list[WhisperTranscriptSegment] = []

    for idx, seg in enumerate(raw_segments):
        if not isinstance(seg, Mapping):
            continue
        seg_id = int(seg.get("id", idx))
        seg_text = str(seg.get("text", "")).strip() or f"segment-{seg_id}"
        seg_start = max(0.0, float(seg.get("start", 0.0)))
        seg_end = max(seg_start, float(seg.get("end", seg_start)))

        raw_words = seg.get("words") or []
        cues: list[WordTimestampCue] = []
        last_start = 0.0

        for w in raw_words:
            if not isinstance(w, Mapping):
                continue
            word_text = str(w.get("word", "")).strip()
            if not word_text:
                continue
            w_start = max(last_start, float(w.get("start", seg_start)))
            w_end = max(w_start, float(w.get("end", w_start + 0.1)))
            prob = min(1.0, max(0.0, float(w.get("probability", 1.0))))
            stripped_lower = word_text.strip(".,!?;:\"'()[]{}").lower()
            emphasis: SyncEmphasisRole = (
                "keyword_pop" if stripped_lower in normalized_keywords else "normal"
            )
            cues.append(
                WordTimestampCue(
                    word=word_text,
                    start_s=w_start,
                    end_s=w_end,
                    probability=prob,
                    emphasis=emphasis,
                )
            )
            last_start = w_start

        parsed_segments.append(
            WhisperTranscriptSegment(
                segment_id=max(0, seg_id),
                text=seg_text,
                start_s=seg_start,
                end_s=seg_end,
                words=tuple(cues),
            )
        )

    return parsed_segments


def detect_pause_beats(
    segments: Iterable[WhisperTranscriptSegment],
    *,
    min_pause_gap_s: float = 0.35,
) -> list[WhisperTranscriptSegment]:
    """Marks word cues following a spoken silence gap >= min_pause_gap_s as `pause_beat`."""
    if min_pause_gap_s <= 0.0:
        raise ValueError("min_pause_gap_s must be positive")

    annotated: list[WhisperTranscriptSegment] = []
    prev_word_end: float | None = None

    for seg in segments:
        updated_words: list[WordTimestampCue] = []
        for cue in seg.words:
            next_emphasis = cue.emphasis
            if (
                prev_word_end is not None
                and (cue.start_s - prev_word_end) >= min_pause_gap_s
                and cue.emphasis == "normal"
            ):
                next_emphasis = "pause_beat"

            updated_words.append(
                WordTimestampCue(
                    word=cue.word,
                    start_s=cue.start_s,
                    end_s=cue.end_s,
                    probability=cue.probability,
                    emphasis=next_emphasis,
                )
            )
            prev_word_end = cue.end_s

        annotated.append(
            WhisperTranscriptSegment(
                segment_id=seg.segment_id,
                text=seg.text,
                start_s=seg.start_s,
                end_s=seg.end_s,
                words=tuple(updated_words),
            )
        )

    return annotated


def build_aligned_remotion_timeline(
    segments: Iterable[WhisperTranscriptSegment],
    *,
    fps: int = 30,
    style_name: str = "kinetic",
    min_hold_frames: int = 4,
    max_hold_frames: int = 60,
) -> AudioVisualSyncTimeline:
    """Aligns Whisper cues to collision-free Remotion keyframes with emphasis-tuned easing."""
    if fps <= 0:
        raise ValueError("fps must be positive")
    if min_hold_frames < 1 or max_hold_frames < min_hold_frames:
        raise ValueError("Invalid hold frame bounds")

    ease_by_emphasis: dict[SyncEmphasisRole, str] = {
        "normal": "cubic-bezier(0.22, 1, 0.36, 1)",
        "keyword_pop": "spring(damping=12, stiffness=220)",
        "callout": "cubic-bezier(0.16, 1, 0.3, 1)",
        "pause_beat": "cubic-bezier(0.65, 0, 0.35, 1)",
    }

    keyframes: list[RemotionSyncKeyframe] = []
    max_end_s = 0.0
    min_next_frame = 0

    for seg in segments:
        max_end_s = max(max_end_s, seg.end_s)
        for cue in seg.words:
            max_end_s = max(max_end_s, cue.end_s)
            raw_frame = round(cue.start_s * fps)
            frame = max(min_next_frame, raw_frame)
            raw_duration = round(cue.duration_s * fps)
            duration_frames = min(max_hold_frames, max(min_hold_frames, raw_duration))
            keyframes.append(
                RemotionSyncKeyframe(
                    frame=frame,
                    duration_frames=duration_frames,
                    label=cue.word,
                    style_name=style_name,
                    ease_name=ease_by_emphasis[cue.emphasis],
                    emphasis=cue.emphasis,
                )
            )
            min_next_frame = frame + 1

    return AudioVisualSyncTimeline(
        fps=fps,
        total_duration_s=max_end_s,
        style_name=style_name,
        keyframes=tuple(keyframes),
    )
