"""Pure Python procedural CC0 sound-effect synthesizer (44.1 kHz, 16-bit mono WAV)."""

from __future__ import annotations

import hashlib
import re
import wave
from pathlib import Path
from typing import Callable

import numpy as np

SAMPLE_RATE = 44_100


def _write_wav(path: Path, samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> float:
    """Normalize safely and write float32/float64 waveform [-1, 1] to 16-bit PCM WAV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if peak > 1e-6:
        samples = samples / peak * 0.85
    pcm = np.clip(samples * 32767.0, -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return round(len(pcm) / float(sample_rate), 3)


def _moving_average(x: np.ndarray, window: int) -> np.ndarray:
    if window <= 1:
        return x
    kernel = np.ones(window, dtype=np.float64) / window
    return np.convolve(x, kernel, mode="same")


def _lowpass_fft(x: np.ndarray, cutoff_hz: float, sr: int = SAMPLE_RATE) -> np.ndarray:
    freqs = np.fft.rfftfreq(len(x), d=1.0 / sr)
    spec = np.fft.rfft(x)
    mask = 1.0 / (1.0 + (freqs / max(cutoff_hz, 1.0)) ** 4)
    return np.fft.irfft(spec * mask, n=len(x))


def _bandpass_fft(
    x: np.ndarray, low_hz: float, high_hz: float, sr: int = SAMPLE_RATE
) -> np.ndarray:
    freqs = np.fft.rfftfreq(len(x), d=1.0 / sr)
    spec = np.fft.rfft(x)
    hp = np.where(freqs > 0, 1.0 / (1.0 + (low_hz / np.maximum(freqs, 1.0)) ** 4), 0.0)
    lp = 1.0 / (1.0 + (freqs / max(high_hz, 1.0)) ** 4)
    return np.fft.irfft(spec * hp * lp, n=len(x))


def _loop_fade(x: np.ndarray, fade_s: float = 0.12, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Crossfade loop ends smoothly so Unity AudioSource loops seamlessly."""
    n = min(int(fade_s * sr), len(x) // 4)
    if n <= 1:
        return x
    out = x.copy()
    w = np.linspace(0.0, 1.0, n)
    out[:n] = x[:n] * w + x[-n:] * (1.0 - w)
    return out[:-n]


def _synth_pop(rng: np.random.Generator) -> tuple[np.ndarray, bool]:
    dur = 0.18
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    freq = 210.0 + 520.0 * np.exp(-t * 28.0)
    phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    env = np.sin(np.minimum(t / 0.012, 1.0) * np.pi * 0.5) * np.exp(-t * 22.0)
    click = rng.normal(0.0, 0.25, len(t)) * np.exp(-t * 140.0)
    return np.sin(phase) * env + _bandpass_fft(click, 900, 3200), False


def _synth_whoosh(rng: np.random.Generator) -> tuple[np.ndarray, bool]:
    dur = 0.55
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    noise = rng.normal(0.0, 1.0, len(t))
    low = _bandpass_fft(noise, 180, 900)
    high = _bandpass_fft(noise, 800, 3800)
    sweep = np.sin(np.pi * (t / dur))
    env = sweep**1.6
    blend = low * (1.0 - 0.65 * sweep) + high * (0.65 * sweep)
    return blend * env, False


def _synth_thud_concrete(rng: np.random.Generator) -> tuple[np.ndarray, bool]:
    dur = 0.42
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    freq = 52.0 + 115.0 * np.exp(-t * 24.0)
    phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    sub = np.sin(phase) * np.exp(-t * 11.5)
    gravel = _lowpass_fft(rng.normal(0.0, 0.6, len(t)), 520.0) * np.exp(-t * 24.0)
    crack = _bandpass_fft(rng.normal(0.0, 0.4, len(t)), 700.0, 2400.0) * np.exp(-t * 90.0)
    return sub + 0.55 * gravel + 0.25 * crack, False


def _synth_alarm_toxic(rng: np.random.Generator) -> tuple[np.ndarray, bool]:
    dur = 1.4
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    pulse = ((t * 2.2) % 1.0) < 0.55
    env = _moving_average(pulse.astype(np.float64), int(SAMPLE_RATE * 0.015))
    f = 620.0 + 180.0 * np.sin(2.0 * np.pi * 4.4 * t)
    phase = 2.0 * np.pi * np.cumsum(f) / SAMPLE_RATE
    tone = 0.65 * np.sin(phase) + 0.22 * np.sin(2.0 * phase)
    tail_fade = np.minimum(1.0, (dur - t) / 0.08)
    return tone * env * tail_fade, False


def _synth_toxic_hiss_loop(rng: np.random.Generator) -> tuple[np.ndarray, bool]:
    dur = 2.6
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    noise = rng.normal(0.0, 1.0, len(t))
    hiss = _bandpass_fft(noise, 1400.0, 5600.0)
    rumble = _bandpass_fft(noise, 110.0, 380.0) * 0.45
    lfo = 0.65 + 0.35 * np.sin(2.0 * np.pi * (1.0 / dur) * 2.0 * t)
    sig = (hiss * 0.7 + rumble) * lfo
    return _loop_fade(sig, 0.18), True


def _synth_fan_hum_loop(rng: np.random.Generator) -> tuple[np.ndarray, bool]:
    dur = 2.4
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    hum = 0.45 * np.sin(2.0 * np.pi * 92.0 * t) + 0.22 * np.sin(2.0 * np.pi * 184.0 * t)
    blade_mod = 0.72 + 0.28 * np.sin(2.0 * np.pi * 18.0 * t)
    air = _bandpass_fft(rng.normal(0.0, 0.55, len(t)), 260.0, 1450.0) * blade_mod
    return _loop_fade(hum * 0.55 + air * 0.85, 0.15), True


def _synth_rain_storm_loop(rng: np.random.Generator) -> tuple[np.ndarray, bool]:
    dur = 3.2
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    base = rng.normal(0.0, 1.0, len(t))
    wash = _bandpass_fft(base, 420.0, 4800.0) * 0.55
    low_rumble = _lowpass_fft(base, 190.0) * 0.40
    # Scattered droplet clicks
    drops = np.zeros_like(t)
    drop_indices = rng.integers(0, len(t) - 200, size=140)
    for idx in drop_indices:
        amp = rng.uniform(0.25, 0.85)
        k = np.arange(160)
        drops[idx : idx + 160] += amp * np.exp(-k / 24.0) * np.sin(2.0 * np.pi * rng.uniform(1200, 3600) * k / SAMPLE_RATE)
    gust = 0.78 + 0.22 * np.sin(2.0 * np.pi * (1.0 / dur) * t)
    return _loop_fade((wash + low_rumble + 0.35 * drops) * gust, 0.22), True


def _synth_water_drain_loop(rng: np.random.Generator) -> tuple[np.ndarray, bool]:
    dur = 2.6
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    flow = _bandpass_fft(rng.normal(0.0, 1.0, len(t)), 260.0, 2200.0) * 0.5
    glug_lfo = 0.5 + 0.5 * np.sin(2.0 * np.pi * 3.5 * t + 0.7 * np.sin(2.0 * np.pi * 1.1 * t))
    bubbles = np.zeros_like(t)
    for idx in rng.integers(0, len(t) - 1200, size=34):
        k = np.arange(1100)
        f0 = rng.uniform(240.0, 620.0)
        freq = f0 * (1.0 + 0.9 * (k / 1100.0))
        phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
        bubbles[idx : idx + 1100] += np.sin(phase) * np.exp(-k / 280.0) * rng.uniform(0.2, 0.55)
    return _loop_fade(flow * (0.55 + 0.45 * glug_lfo) + bubbles * 0.65, 0.20), True


def _synth_spark_zap(rng: np.random.Generator) -> tuple[np.ndarray, bool]:
    dur = 0.38
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    crackle = _bandpass_fft(rng.normal(0.0, 1.0, len(t)), 1600.0, 8200.0)
    gate = (rng.random(len(t)) > 0.78).astype(np.float64)
    gate = _moving_average(gate, 120)
    zap = np.sin(2.0 * np.pi * (420.0 + 1800.0 * np.exp(-t * 16.0)) * t)
    env = np.exp(-t * 9.5)
    return (crackle * gate * 1.4 + 0.35 * zap) * env, False


def _synth_success_chime(rng: np.random.Generator) -> tuple[np.ndarray, bool]:
    dur = 1.15
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    notes = [(0.0, 523.25), (0.11, 659.25), (0.22, 783.99), (0.36, 1046.50)]
    sig = np.zeros_like(t)
    for onset, freq in notes:
        mask = t >= onset
        dt = t[mask] - onset
        env = np.sin(np.minimum(dt / 0.015, 1.0) * np.pi * 0.5) * np.exp(-dt * 4.2)
        sig[mask] += (0.72 * np.sin(2.0 * np.pi * freq * dt) + 0.22 * np.sin(4.0 * np.pi * freq * dt)) * env
    return sig, False


SFX_SPECS: dict[str, tuple[str, list[str], Callable[[np.random.Generator], tuple[np.ndarray, bool]]]] = {
    "pop": ("UI / Asset Pop-In", ["ui", "pop", "appear"], _synth_pop),
    "whoosh": ("Camera / Slide Whoosh", ["transition", "whoosh", "camera"], _synth_whoosh),
    "thud_concrete": ("Concrete Structure Impact", ["impact", "concrete", "bunker", "drop"], _synth_thud_concrete),
    "alarm_toxic": ("Toxic Air Warning Alarm", ["alarm", "warning", "toxic", "danger"], _synth_alarm_toxic),
    "toxic_hiss_loop": ("Toxic Gas Hiss (Loop)", ["toxic", "gas", "hiss", "loop"], _synth_toxic_hiss_loop),
    "fan_hum_loop": ("Exhaust Fan Hum (Loop)", ["fan", "airflow", "vent", "loop"], _synth_fan_hum_loop),
    "rain_storm_loop": ("Rain & Storm Ambience (Loop)", ["rain", "storm", "weather", "loop"], _synth_rain_storm_loop),
    "water_drain_loop": ("Water Draining & Gurgle (Loop)", ["water", "drain", "pipe", "loop"], _synth_water_drain_loop),
    "spark_zap": ("Electrical Spark Zap", ["spark", "electric", "zap", "fail"], _synth_spark_zap),
    "success_chime": ("Problem Solved Chime", ["success", "chime", "payoff", "complete"], _synth_success_chime),
}


def generate_starter_sfx_files(target_dir: Path, overwrite: bool = False) -> list[dict]:
    """Generate all 10 procedural CC0 WAV sound effects into `target_dir`."""
    target_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    results: list[dict] = []

    for sfx_id, (name, tags, builder) in SFX_SPECS.items():
        wav_path = target_dir / f"{sfx_id}.wav"
        if wav_path.exists() and not overwrite:
            with wave.open(str(wav_path), "rb") as wf:
                duration_s = round(wf.getnframes() / float(wf.getframerate()), 3)
            _, loopable = sfx_id.endswith("_loop"), sfx_id.endswith("_loop")
        else:
            samples, loopable = builder(rng)
            duration_s = _write_wav(wav_path, samples)
        results.append(
            {
                "id": sfx_id,
                "name": name,
                "tags": tags,
                "path": str(wav_path),
                "duration_s": duration_s,
                "loopable": loopable,
            }
        )
    return results


_ARCHETYPE_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("shatter", ("shatter", "glass", "crack", "break", "crunch", "snap")),
    ("explosion", ("explosion", "boom", "blast", "rumble", "thunder", "quake")),
    ("impact", ("impact", "slam", "thud", "drop", "clang", "metal", "door", "hatch", "bolt", "hammer")),
    ("water", ("water", "splash", "bubble", "pour", "rain", "flood", "drain", "drip", "liquid", "steam")),
    ("wind", ("wind", "whoosh", "air", "gas", "hiss", "vent", "spray", "leak", "pressure")),
    ("motor", ("motor", "engine", "fan", "drill", "generator", "saw", "machine", "hum", "pump", "turbine")),
    ("electric", ("electric", "zap", "weld", "laser", "spark", "buzz", "shock", "arc")),
    ("alarm", ("alarm", "siren", "beep", "alert", "warning", "sensor", "radar")),
    ("chime", ("chime", "ding", "bell", "success", "unlock", "click", "switch", "latch", "tick")),
]


def _infer_archetype(sfx_id: str, prompt: str, category: str = "auto") -> str:
    if category and category.strip().lower() != "auto":
        return category.strip().lower()
    haystack = f"{sfx_id} {prompt}".lower()
    tokens = set(re.findall(r"[a-z0-9]+", haystack))
    for archetype, keywords in _ARCHETYPE_KEYWORDS:
        if any(kw in tokens or kw in haystack for kw in keywords):
            return archetype
    return "generic"


def _build_archetype_samples(
    archetype: str,
    dur: float,
    rng: np.random.Generator,
    prompt_text: str,
) -> np.ndarray:
    n = max(int(SAMPLE_RATE * dur), 256)
    t = np.linspace(0.0, dur, n, endpoint=False)

    if archetype == "shatter":
        noise = rng.normal(0.0, 1.0, n)
        crash = _bandpass_fft(noise, 1800.0, 9000.0) * np.exp(-t * 6.5)
        shards = np.zeros(n, dtype=np.float64)
        for idx in rng.integers(0, max(1, n - 1800), size=28):
            k = np.arange(min(1800, n - idx))
            f = rng.uniform(2200.0, 6800.0)
            shards[idx : idx + len(k)] += (
                np.sin(2.0 * np.pi * f * k / SAMPLE_RATE) * np.exp(-k / rng.uniform(90.0, 420.0)) * rng.uniform(0.25, 0.7)
            )
        return crash * 0.8 + shards * 0.55

    if archetype == "explosion":
        freq = 38.0 + 110.0 * np.exp(-t * 9.0)
        phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
        sub = np.sin(phase) * np.exp(-t * 2.8)
        roar = _lowpass_fft(rng.normal(0.0, 1.0, n), 680.0) * np.exp(-t * 2.2)
        crack = _bandpass_fft(rng.normal(0.0, 0.6, n), 900.0, 4200.0) * np.exp(-t * 14.0)
        return sub * 0.9 + roar * 0.75 + crack * 0.4

    if archetype == "impact":
        freq = 64.0 + 145.0 * np.exp(-t * 26.0)
        phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
        thump = np.sin(phase) * np.exp(-t * 10.0)
        is_metal = any(kw in prompt_text for kw in ("metal", "hatch", "clang", "door", "steel", "bolt"))
        body = _lowpass_fft(rng.normal(0.0, 0.7, n), 700.0) * np.exp(-t * 18.0)
        if is_metal:
            ring = (
                0.35 * np.sin(2.0 * np.pi * 310.0 * t)
                + 0.22 * np.sin(2.0 * np.pi * 587.0 * t)
                + 0.14 * np.sin(2.0 * np.pi * 942.0 * t)
            ) * np.exp(-t * 6.5)
            return thump * 0.85 + body * 0.45 + ring
        return thump * 0.95 + body * 0.6

    if archetype == "water":
        base = rng.normal(0.0, 1.0, n)
        wash = _bandpass_fft(base, 360.0, 3200.0) * 0.55
        bubbles = np.zeros(n, dtype=np.float64)
        count = max(12, int(dur * 16))
        for idx in rng.integers(0, max(1, n - 1200), size=count):
            k = np.arange(min(1200, n - idx))
            f0 = rng.uniform(260.0, 880.0)
            freq = f0 * (1.0 + 1.1 * (k / max(1, len(k))))
            ph = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
            bubbles[idx : idx + len(k)] += np.sin(ph) * np.exp(-k / 240.0) * rng.uniform(0.2, 0.6)
        env = np.minimum(1.0, t / 0.05) * np.minimum(1.0, (dur - t) / 0.08)
        return (wash + bubbles * 0.65) * env

    if archetype == "wind":
        noise = rng.normal(0.0, 1.0, n)
        low = _bandpass_fft(noise, 180.0, 950.0)
        high = _bandpass_fft(noise, 1100.0, 4800.0)
        sweep = 0.5 + 0.5 * np.sin(2.0 * np.pi * max(0.5, 1.0 / dur) * t)
        env = np.sin(np.pi * np.clip(t / max(dur, 1e-3), 0.0, 1.0)) ** 0.75
        return (low * (1.0 - 0.6 * sweep) + high * (0.6 * sweep)) * env

    if archetype == "motor":
        f_base = 68.0 if any(kw in prompt_text for kw in ("engine", "generator", "pump")) else 108.0
        hum = (
            0.48 * np.sin(2.0 * np.pi * f_base * t)
            + 0.28 * np.sin(2.0 * np.pi * f_base * 2.0 * t)
            + 0.14 * np.sin(2.0 * np.pi * f_base * 3.0 * t)
        )
        pulse = 0.68 + 0.32 * np.sin(2.0 * np.pi * 16.0 * t)
        air = _bandpass_fft(rng.normal(0.0, 0.5, n), 240.0, 1800.0) * pulse
        return hum * 0.65 + air * 0.7

    if archetype == "electric":
        crackle = _bandpass_fft(rng.normal(0.0, 1.0, n), 1800.0, 8800.0)
        gate = _moving_average((rng.random(n) > 0.72).astype(np.float64), 90)
        arc = np.sin(2.0 * np.pi * (380.0 + 1600.0 * np.exp(-t * 10.0) + 120.0 * np.sin(2.0 * np.pi * 32.0 * t)) * t)
        env = np.minimum(1.0, t / 0.015) * np.exp(-t * max(1.2, 3.2 / max(dur, 0.3)))
        return (crackle * gate * 1.45 + 0.38 * arc) * env

    if archetype == "alarm":
        rate = 2.6
        gate = ((t * rate) % 1.0) < 0.55
        env = _moving_average(gate.astype(np.float64), int(SAMPLE_RATE * 0.012))
        f = 740.0 + 220.0 * np.sin(2.0 * np.pi * rate * t)
        ph = 2.0 * np.pi * np.cumsum(f) / SAMPLE_RATE
        return (0.65 * np.sin(ph) + 0.25 * np.sin(1.5 * ph)) * env

    if archetype == "chime":
        is_click = any(kw in prompt_text for kw in ("click", "switch", "latch", "tick"))
        if is_click:
            click = _bandpass_fft(rng.normal(0.0, 1.0, n), 1400.0, 6200.0) * np.exp(-t * 95.0)
            tone = np.sin(2.0 * np.pi * 920.0 * t) * np.exp(-t * 45.0) * 0.5
            return click + tone
        notes = [(0.0, 587.33), (0.09, 880.0), (0.18, 1174.66)]
        sig = np.zeros(n, dtype=np.float64)
        for onset, freq in notes:
            mask = t >= onset
            dt = t[mask] - onset
            env = np.sin(np.minimum(dt / 0.012, 1.0) * np.pi * 0.5) * np.exp(-dt * 4.5)
            sig[mask] += (0.72 * np.sin(2.0 * np.pi * freq * dt) + 0.22 * np.sin(4.0 * np.pi * freq * dt)) * env
        return sig

    # Generic deterministic foley sweep
    center_lo = float(rng.uniform(240.0, 650.0))
    center_hi = float(rng.uniform(1100.0, 3200.0))
    noise = _bandpass_fft(rng.normal(0.0, 1.0, n), center_lo, center_hi)
    tone_f = float(rng.uniform(180.0, 480.0))
    env = np.sin(np.pi * np.clip(t / max(dur, 1e-3), 0.0, 1.0)) ** 0.8
    return (noise * 0.65 + 0.35 * np.sin(2.0 * np.pi * tone_f * t)) * env


def synthesize_custom_sfx(
    sfx_id: str,
    prompt: str,
    out_wav: Path,
    duration_s: float | None = None,
    loopable: bool | None = None,
    category: str = "auto",
) -> dict:
    """Deterministically synthesize a custom CC0 WAV SFX from an ID & natural-language prompt."""
    norm_id = re.sub(r"[^a-z0-9_]+", "_", sfx_id.strip().lower()).strip("_") or "custom_sfx"
    is_loop = loopable if loopable is not None else norm_id.endswith("_loop")
    seed_int = int.from_bytes(hashlib.sha256(norm_id.encode("utf-8")).digest()[:8], "little")
    rng = np.random.default_rng(seed_int)

    if norm_id in SFX_SPECS:
        name, tags, builder = SFX_SPECS[norm_id]
        samples, starter_loop = builder(rng)
        actual_loop = loopable if loopable is not None else starter_loop
        if actual_loop and not starter_loop:
            samples = _loop_fade(samples, 0.12)
        dur_out = _write_wav(out_wav, samples)
        return {
            "id": norm_id,
            "name": name,
            "tags": tags,
            "path": str(out_wav),
            "duration_s": dur_out,
            "loopable": actual_loop,
            "archetype": f"starter:{norm_id}",
        }

    default_dur = 2.6 if is_loop else 0.85
    dur = max(0.15, min(12.0, float(duration_s) if duration_s is not None else default_dur))
    archetype = _infer_archetype(norm_id, prompt, category=category)
    samples = _build_archetype_samples(archetype, dur, rng, f"{norm_id} {prompt}".lower())
    if is_loop:
        samples = _loop_fade(samples, min(0.16, dur * 0.12))
    dur_out = _write_wav(out_wav, samples)

    return {
        "id": norm_id,
        "name": norm_id.replace("_", " ").title(),
        "tags": ["sfx", "procedural", archetype],
        "path": str(out_wav),
        "duration_s": dur_out,
        "loopable": is_loop,
        "archetype": archetype,
    }

