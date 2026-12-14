"""Typed contracts for Whisper word-timestamp and Remotion keyframe synchronization.

Defines immutable data structures and timeline scaffolding for aligning spoken audio
transcripts (Whisper JSON segments/words) with kinetic typography and motion-style
keyframes across 30/60 FPS video compositions.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any, Literal

SyncEmphasisRole = Literal["normal", "callout", "keyword_pop", "pause_beat"]


def _require_finite(value: float, field_name: str) -> None:
    if not math.isfinite(value):
        raise ValueError(f"{field_name} must be finite, got {value!r}")


@dataclass(frozen=True, slots=True)
class WordTimestampCue:
    """Single Whisper-aligned word span with speech confidence and emphasis role."""

    word: str
    start_s: float
    end_s: float
    probability: float = 1.0
    emphasis: SyncEmphasisRole = "normal"

    def __post_init__(self) -> None:
        if not self.word.strip():
            raise ValueError("word must be non-empty")
        _require_finite(self.start_s, "start_s")
        _require_finite(self.end_s, "end_s")
        _require_finite(self.probability, "probability")
        if self.start_s < 0.0:
            raise ValueError(f"start_s must be non-negative, got {self.start_s}")
        if self.end_s < self.start_s:
            raise ValueError(f"end_s ({self.end_s}) cannot precede start_s ({self.start_s})")
        if not (0.0 <= self.probability <= 1.0):
            raise ValueError(f"probability must lie in [0, 1], got {self.probability}")

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s


@dataclass(frozen=True, slots=True)
class WhisperTranscriptSegment:
    """Spoken utterance segment containing ordered word-level timestamp cues."""

    segment_id: int
    text: str
    start_s: float
    end_s: float
    words: tuple[WordTimestampCue, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.segment_id < 0:
            raise ValueError("segment_id must be non-negative")
        if not self.text.strip():
            raise ValueError("text must be non-empty")
        _require_finite(self.start_s, "start_s")
        _require_finite(self.end_s, "end_s")
        if self.end_s < self.start_s:
            raise ValueError("segment end_s cannot precede start_s")
        prev_start = -1.0
        for cue in self.words:
            if cue.start_s < prev_start:
                raise ValueError("word cues must be sorted monotonically by start_s")
            prev_start = cue.start_s


@dataclass(frozen=True, slots=True)
class RemotionSyncKeyframe:
    """Frame-accurate Remotion cue derived from a Whisper word boundary."""

    frame: int
    duration_frames: int
    label: str
    style_name: str
    ease_name: str
    emphasis: SyncEmphasisRole

    def __post_init__(self) -> None:
        if self.frame < 0:
            raise ValueError("frame must be non-negative")
        if self.duration_frames < 1:
            raise ValueError("duration_frames must be >= 1")
        if not self.label.strip():
            raise ValueError("label must be non-empty")


@dataclass(frozen=True, slots=True)
class AudioVisualSyncTimeline:
    """Complete Remotion timeline contract aligning speech segments to video frames."""

    fps: int
    total_duration_s: float
    style_name: str
    keyframes: tuple[RemotionSyncKeyframe, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.fps <= 0:
            raise ValueError("fps must be positive")
        _require_finite(self.total_duration_s, "total_duration_s")
        if self.total_duration_s < 0.0:
            raise ValueError("total_duration_s must be non-negative")

    @property
    def total_frames(self) -> int:
        return math.ceil(self.total_duration_s * self.fps)

    def to_dict(self) -> dict[str, Any]:
        return {
            "fps": self.fps,
            "total_duration_s": self.total_duration_s,
            "total_frames": self.total_frames,
            "style_name": self.style_name,
            "keyframes": [asdict(kf) for kf in self.keyframes],
        }


def build_sync_timeline_skeleton(
    segments: tuple[WhisperTranscriptSegment, ...] | list[WhisperTranscriptSegment],
    *,
    fps: int = 30,
    style_name: str = "kinetic",
    default_ease: str = "ease-out-back",
) -> AudioVisualSyncTimeline:
    """Builds a frame-quantized AudioVisualSyncTimeline from Whisper word segments."""
    if fps <= 0:
        raise ValueError("fps must be positive")

    keyframes: list[RemotionSyncKeyframe] = []
    max_end_s = 0.0

    for seg in segments:
        max_end_s = max(max_end_s, seg.end_s)
        for cue in seg.words:
            max_end_s = max(max_end_s, cue.end_s)
            start_frame = round(cue.start_s * fps)
            duration_frames = max(1, round(cue.duration_s * fps))
            keyframes.append(
                RemotionSyncKeyframe(
                    frame=start_frame,
                    duration_frames=duration_frames,
                    label=cue.word,
                    style_name=style_name,
                    ease_name=default_ease,
                    emphasis=cue.emphasis,
                )
            )

    return AudioVisualSyncTimeline(
        fps=fps,
        total_duration_s=max_end_s,
        style_name=style_name,
        keyframes=tuple(keyframes),
    )
