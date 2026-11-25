"""Запись с микрофона, воспроизведение и проверки качества."""
from __future__ import annotations

import collections
import threading

import numpy as np

from .storage import SAMPLE_RATE

CLIP_LEVEL = 32000  # int16: почти максимум
QUIET_LEVEL = 1500  # пик ниже -> слишком тихо
MIN_SECONDS = 1.0


def list_input_devices() -> list[tuple[str, int]]:
    """[(подпись, индекс)] только устройства ввода."""
    import sounddevice as sd

    hostapis = sd.query_hostapis()
    out = []
    for idx, dev in enumerate(sd.query_devices()):
        if dev["max_input_channels"] > 0:
            api = hostapis[dev["hostapi"]]["name"]
            out.append((f"{dev['name']} [{api}]", idx))
    return out


class Recorder:
    """Микрофонный поток открыт всё время на экране записи (мгновенный старт и живая шкала)."""

    BLOCK = 1024

    def __init__(self, device_label: str = ""):
        self._device_label = device_label
        self._stream = None
        self._lock = threading.Lock()
        self._chunks: list[np.ndarray] = []
        self._recording = False
        self._frames = 0
        self._peaks: collections.deque[float] = collections.deque(maxlen=2000)

    # ----- поток -----
    def open(self) -> None:
        import sounddevice as sd

        device = None
        if self._device_label:
            for label, idx in list_input_devices():
                if label == self._device_label:
                    device = idx
                    break
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=self.BLOCK,
            device=device,
            callback=self._callback,
        )
        self._stream.start()

    def close(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None

    def _callback(self, indata, frames, time_info, status) -> None:  # аудио-поток
        block = indata[:, 0]
        peak = float(np.max(np.abs(block.astype(np.int32)))) / 32768.0 if len(block) else 0.0
        with self._lock:
            self._peaks.append(peak)
            if self._recording:
                self._chunks.append(block.copy())
                self._frames += len(block)

    # ----- управление -----
    @property
    def recording(self) -> bool:
        return self._recording

    @property
    def seconds(self) -> float:
        return self._frames / SAMPLE_RATE

    def start(self) -> None:
        with self._lock:
            self._chunks = []
            self._frames = 0
            self._recording = True

    def stop(self) -> np.ndarray:
        with self._lock:
            self._recording = False
            if not self._chunks:
                return np.zeros(0, dtype=np.int16)
            return np.concatenate(self._chunks)

    def cancel(self) -> None:
        with self._lock:
            self._recording = False
            self._chunks = []
            self._frames = 0

    def pop_peaks(self) -> list[float]:
        with self._lock:
            peaks = list(self._peaks)
            self._peaks.clear()
        return peaks


def trim_silence(audio: np.ndarray, pad_sec: float = 0.2, threshold: float = 0.02) -> np.ndarray:
    """Обрезает тишину по краям, оставляя pad_sec запаса."""
    if audio.size == 0:
        return audio
    amp = np.abs(audio.astype(np.int32)) / 32768.0
    # сглаживание по 10 мс, чтобы одиночный щелчок не считался речью
    win = max(1, int(SAMPLE_RATE * 0.01))
    kernel = np.ones(win) / win
    env = np.convolve(amp, kernel, mode="same")
    idx = np.where(env > threshold)[0]
    if idx.size == 0:
        return audio
    pad = int(SAMPLE_RATE * pad_sec)
    start = max(0, int(idx[0]) - pad)
    end = min(len(audio), int(idx[-1]) + pad)
    return audio[start:end]


def check_quality(audio: np.ndarray) -> list[str]:
    """Список предупреждений для диктора."""
    warnings: list[str] = []
    if audio.size == 0:
        return ["пустая запись"]
    if audio.size / SAMPLE_RATE < MIN_SECONDS:
        warnings.append("слишком короткая запись (< 1 с)")
    peak = int(np.max(np.abs(audio.astype(np.int32))))
    if peak >= CLIP_LEVEL:
        warnings.append("перегруз: звук слишком громкий, отодвиньтесь от микрофона")
    elif peak < QUIET_LEVEL:
        warnings.append("слишком тихо: говорите громче или поднимите уровень микрофона")
    return warnings


def play(audio: np.ndarray) -> None:
    import sounddevice as sd

    sd.stop()
    sd.play(audio, SAMPLE_RATE)


def stop_playback() -> None:
    import sounddevice as sd

    sd.stop()
