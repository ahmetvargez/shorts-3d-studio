"""TikTok / Reels / Shorts word-highlighted ASS & SRT subtitle generator."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from common.models import Storyboard, WordTiming


@dataclass(frozen=True)
class SubtitleStyle:
    name: str
    font_name: str
    font_size: int
    primary_color: str     # ASS &HAABBGGRR&
    highlight_color: str   # Active spoken word color
    outline_color: str
    back_color: str
    outline: int
    shadow: int
    margin_v: int


STYLES: dict[str, SubtitleStyle] = {
    "viral_yellow": SubtitleStyle(
        name="viral_yellow",
        font_name="DejaVu Sans",
        font_size=76,
        primary_color="&H00FFFFFF&",
        highlight_color="&H0000EAFF&",  # Crisp bright yellow (#FFEA00)
        outline_color="&H00000000&",
        back_color="&H80000000&",
        outline=6,
        shadow=3,
        margin_v=380,
    ),
    "cyan_science": SubtitleStyle(
        name="cyan_science",
        font_name="DejaVu Sans",
        font_size=74,
        primary_color="&H00FFFFFF&",
        highlight_color="&H00FFE600&",  # Bright cyan (#00E6FF)
        outline_color="&H00121212&",
        back_color="&H80000000&",
        outline=6,
        shadow=3,
        margin_v=380,
    ),
    "clean_white": SubtitleStyle(
        name="clean_white",
        font_name="DejaVu Sans",
        font_size=68,
        primary_color="&H00E8E8E8&",
        highlight_color="&H00FFFFFF&",
        outline_color="&H00000000&",
        back_color="&H80000000&",
        outline=4,
        shadow=2,
        margin_v=360,
    ),
}


def _fmt_ass_time(seconds: float) -> str:
    s = max(0.0, seconds)
    hrs = int(s // 3600)
    mins = int((s % 3600) // 60)
    secs = s % 60.0
    cs = int(round((secs - int(secs)) * 100))
    whole_secs = int(secs)
    if cs == 100:
        cs = 0
        whole_secs += 1
        if whole_secs == 60:
            whole_secs = 0
            mins += 1
            if mins == 60:
                mins = 0
                hrs += 1
    return f"{hrs}:{mins:02d}:{whole_secs:02d}.{cs:02d}"


def _fmt_srt_time(seconds: float) -> str:
    s = max(0.0, seconds)
    hrs = int(s // 3600)
    mins = int((s % 3600) // 60)
    whole_secs = int(s % 60)
    ms = int(round((s - int(s)) * 1000))
    if ms == 1000:
        ms = 0
        whole_secs += 1
        if whole_secs == 60:
            whole_secs = 0
            mins += 1
            if mins == 60:
                mins = 0
                hrs += 1
    return f"{hrs:02d}:{mins:02d}:{whole_secs:02d},{ms:03d}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")")


def chunk_words(
    words: list[WordTiming],
    max_words: int = 3,
    max_chars: int = 18,
    max_gap_s: float = 0.45,
) -> list[list[WordTiming]]:
    """Group word timestamps into punchy 2-4 word vertical-video caption chunks."""
    chunks: list[list[WordTiming]] = []
    cur: list[WordTiming] = []
    cur_len = 0

    for w in words:
        wlen = len(w.text)
        gap = (w.start_s - cur[-1].end_s) if cur else 0.0
        would_exceed = cur and (len(cur) >= max_words or cur_len + 1 + wlen > max_chars or gap > max_gap_s)
        ends_sentence = cur and cur[-1].text.rstrip()[-1:] in ".!?"
        if would_exceed or ends_sentence:
            chunks.append(cur)
            cur = []
            cur_len = 0
        cur.append(w)
        cur_len += wlen + (1 if len(cur) > 1 else 0)

    if cur:
        chunks.append(cur)
    return chunks


def collect_global_words(storyboard: Storyboard) -> list[WordTiming]:
    """Flatten beat-local WordTimings into global timeline timestamps."""
    all_words: list[WordTiming] = []
    for beat in storyboard.beats:
        for w in beat.words:
            # Handle both beat-relative and already-global timings cleanly
            if w.start_s >= beat.start_s - 0.05 and beat.start_s > 0.0 and w.end_s <= beat.end_s + 0.25:
                gs, ge = w.start_s, w.end_s
            else:
                gs, ge = beat.start_s + w.start_s, beat.start_s + w.end_s
            all_words.append(WordTiming(text=w.text, start_s=round(gs, 3), end_s=round(max(gs + 0.03, ge), 3)))
    all_words.sort(key=lambda x: x.start_s)
    return all_words


def generate_ass_subtitles(
    storyboard: Storyboard,
    out_ass_path: Path,
    style_name: str = "viral_yellow",
) -> Path:
    """Write a 1080x1920 word-highlighted `.ass` file positioned in the social safe zone."""
    style = STYLES.get(style_name, STYLES["viral_yellow"])
    global_words = collect_global_words(storyboard)
    chunks = chunk_words(global_words)

    header = f"""[Script Info]
Title: {storyboard.title}
ScriptType: v4.00+
PlayResX: {storyboard.width}
PlayResY: {storyboard.height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{style.font_name},{style.font_size},{style.primary_color},{style.highlight_color},{style.outline_color},{style.back_color},-1,0,0,0,100,100,1,0,1,{style.outline},{style.shadow},2,64,64,{style.margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines: list[str] = []
    for c_idx, chunk in enumerate(chunks):
        next_chunk_start = chunks[c_idx + 1][0].start_s if c_idx + 1 < len(chunks) else None
        for active_idx, active_word in enumerate(chunk):
            ev_start = active_word.start_s
            if active_idx + 1 < len(chunk):
                ev_end = max(active_word.end_s, chunk[active_idx + 1].start_s)
            else:
                ev_end = active_word.end_s + 0.08
                if next_chunk_start is not None:
                    ev_end = min(ev_end, max(ev_start + 0.02, next_chunk_start))

            parts: list[str] = []
            for j, w in enumerate(chunk):
                txt = _escape_ass(w.text.upper())
                if j == active_idx:
                    parts.append(
                        f"{{\\c{style.highlight_color}\\fscx114\\fscy114\\t(0,90,\\fscx106\\fscy106)}}"
                        f"{txt}"
                        f"{{\\c{style.primary_color}\\fscx100\\fscy100}}"
                    )
                else:
                    parts.append(txt)
            line_text = " ".join(parts)
            lines.append(
                f"Dialogue: 0,{_fmt_ass_time(ev_start)},{_fmt_ass_time(ev_end)},Default,,0,0,0,,{line_text}"
            )

    out_ass_path.parent.mkdir(parents=True, exist_ok=True)
    out_ass_path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return out_ass_path


def generate_srt_subtitles(storyboard: Storyboard, out_srt_path: Path) -> Path:
    """Write a clean backup `.srt` subtitle file aligned to caption chunks."""
    global_words = collect_global_words(storyboard)
    chunks = chunk_words(global_words)
    blocks: list[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        start_s = chunk[0].start_s
        end_s = max(start_s + 0.1, chunk[-1].end_s)
        text = " ".join(w.text for w in chunk)
        blocks.append(f"{idx}\n{_fmt_srt_time(start_s)} --> {_fmt_srt_time(end_s)}\n{text}")

    out_srt_path.parent.mkdir(parents=True, exist_ok=True)
    out_srt_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return out_srt_path
