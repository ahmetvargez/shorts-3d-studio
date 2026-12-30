"""Pure Python procedural CC0 sound-effect synthesizer (44.1 kHz, 16-bit mono WAV)."""

from __future__ import annotations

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
