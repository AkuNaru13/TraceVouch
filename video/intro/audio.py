"""Build the 30-second intro audio from original synthesis and local Kokoro."""

import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

src = Path(__file__).resolve().parent
root = src.parents[1]
work = root / "build/intro"
work.mkdir(parents=True, exist_ok=True)
cache = Path.home() / ".cache/hyperframes/tts"
rate = 24000
music = np.zeros((30 * rate, 2))
speech = np.zeros(len(music))
lines = [
    (0.15, 2.62, "Your agent says done. Did it?"),
    (2.87, 5.86, "You asked for a draft. It sent the email."),
    (
        6.26,
        10.88,
        "TraceVouch helps developers and QA teams check recorded tool calls.",
    ),
    (11.38, 13.04, "Import a trace locally."),
    (13.26, 15.48, "Step three should save a draft."),
    (15.94, 19.92, "The agent called send email instead. That check fails."),
    (20.74, 22.93, "Fix the agent. Test a fresh run."),
    (23.22, 25.72, "Draft saved. No send recorded."),
    (26.13, 29.68, "TraceVouch. Catch wrong actions before release."),
]


def note(start, key, length, gain, pan=0, decay=3):
    i = round(start * rate)
    a = music[i : i + round(length * rate)]
    t = np.arange(len(a)) / rate
    phase = 2 * np.pi * 440 * 2 ** ((key - 69) / 12) * t
    signal = np.sin(phase + 0.32 * np.sin(2 * phase) * np.exp(-6 * t))
    env = (
        np.minimum(1, t / 0.009)
        * np.exp(-decay * t)
        * np.clip((length - t) / 0.14, 0, 1)
    )
    a += (gain * signal * env)[:, None] * np.sqrt([1 - pan, 1 + pan])


# Original 96 BPM cue. Muted bass pulse, alternating stereo plucks, sustained voicings.
for bar, chord in enumerate(
    [
        (38, 57, 64, 66),
        (35, 54, 61, 62),
        (31, 54, 59, 62),
        (33, 55, 59, 64),
        (38, 57, 62, 66),
        (42, 57, 61, 64),
        (35, 54, 57, 62),
        (31, 55, 59, 66),
        (33, 55, 62, 64),
        (31, 54, 59, 62),
        (33, 57, 61, 64),
        (38, 57, 64, 66),
    ]
):
    start = bar * 2.5
    for j, key in enumerate(chord[1:]):
        note(start + 0.036 * j, key, 2.65, 0.016, (j - 1) * 0.56, 0.69)
    for beat in [0, 1.5, 3] if 2 <= bar < 10 else [0]:
        note(start + 0.625 * beat, chord[0], 0.88, 0.066, decay=3.9)
    for j, beat in enumerate([0, 0.75, 2, 3.5] if bar % 2 == 0 else [0.5, 1.5, 2.75]):
        note(
            start + beat * 0.625,
            chord[1 + (bar + j) % 3] + 12,
            0.76,
            0.029,
            (-1) ** j * 0.4,
            5,
        )
for start, key in [
    (4.44, 46),
    (15.75, 45),
    (22.42, 74),
    (22.61, 81),
    (26, 74),
    (26.25, 78),
]:
    note(start, key, 1.1, 0.049)

model = Kokoro(
    str(cache / "models/kokoro-v1.0.onnx"), str(cache / "voices/voices-v1.0.bin")
)
vtt = ["WEBVTT"]
for start, stop, text in lines:
    speed = 1.0
    for attempt in range(4):
        samples, sr = model.create(
            text.replace("TraceVouch", "Trace Vouch").replace("QA", "Q A"),
            voice="af_bella",
            speed=speed,
        )
        assert sr == rate
        duration = len(samples) / sr
        if duration <= stop - start:
            break
        speed *= duration / (stop - start) * 1.02
    assert duration <= stop - start, text
    print(text, round(duration, 2), round(speed, 2))
    i = round(start * rate)
    speech[i : i + len(samples)] = samples * (0.125 / np.sqrt(np.mean(samples**2)))
    vtt.append(f"00:00:{start:06.3f} --> 00:00:{stop:06.3f}\n{text}")
music *= np.clip((30 - np.arange(len(music)) / rate) / 1.25, 0, 1)[:, None]
sf.write(work / "intro.wav", np.tanh(1.35 * (speech[:, None] + music)), rate)


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


ff("-i", work / "intro.wav", "-ar", "48000", "-b:a", "192k", src / "soundtrack.m4a")
public = root / "frontend/public"
ff(
    "-i",
    public / "walkthrough.mp4",
    "-i",
    src / "soundtrack.m4a",
    "-map",
    "0:v",
    "-map",
    "1:a",
    "-c",
    "copy",
    "-movflags",
    "+faststart",
    work / "voiced.mp4",
)

shutil.copyfile(work / "voiced.mp4", public / "walkthrough.mp4")
(public / "walkthrough.vtt").write_text("\n\n".join(vtt) + "\n", encoding="utf8")
