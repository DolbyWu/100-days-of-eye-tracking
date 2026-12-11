"""An original six-bar electronic miniature and its measured plot data."""
from pathlib import Path
import json

import numpy as np
from scipy import signal
from scipy.io import wavfile


OUT = Path(__file__).with_name("assets")
RATE = 44100
DURATION = 12
BPM = 120
BEAT = 60 / BPM
SAMPLES = RATE * DURATION
RNG = np.random.default_rng(936134)
MIX = np.zeros((SAMPLES, 2), dtype=np.float64)


def ticks(seconds):
    return np.arange(round(seconds * RATE)) / RATE


def hz(note):
    return 440. * 2. ** ((note - 69.) / 12.)


def env(t, attack, decay, release=.050):
    return (1. - np.exp(-t / attack)) * np.exp(-t / decay) * np.clip((t[-1] - t) / release, 0, 1)


def add(start, sound, gain, pan=0.):
    index = round(start * RATE)
    count = min(SAMPLES - index, len(sound))
    if count > 0:
        levels = np.sqrt(.5 + .5 * np.array([-pan, pan]))
        MIX[index:index + count] += sound[:count, None] * levels * gain


def filtered_noise(t, low, high, order=2):
    coeffs = signal.butter(order, (low, high), btype="bandpass", fs=RATE, output="sos")
    return signal.sosfilt(coeffs, RNG.standard_normal(len(t)))


def kick():
    t = ticks(.38)
    phase = 2 * np.pi * (49. * t + 75. * .022 * (1 - np.exp(-t / .022)))
    body = np.sin(phase) + .13 * np.sin(2 * phase)
    click = .04 * filtered_noise(t, 1600, 5600) * np.exp(-t / .008)
    return (body * env(t, .0025, .087) + click) * .92


def clap():
    t = ticks(.265)
    noise = filtered_noise(t, 900, 7200)
    flutter = np.exp(-t / .016)
    for start in (.011, .022, .036):
        flutter += np.where(t >= start, np.exp(-np.abs(t - start) / .017), 0.) * .65
    buzz = .17 * np.sin(2 * np.pi * 176 * t) * np.exp(-t / .043)
    return (noise * (.33 * flutter + .32 * np.exp(-t / .075)) + buzz) * env(t, .003, .54)


def hat(open_hat=False):
    t = ticks(.24 if open_hat else .079)
    band = filtered_noise(t, 6400, 13700)
    sparkle = .09 * np.sin(2 * np.pi * (9030 * t + 70 * t * t))
    return (band + sparkle) * env(t, .0018, .065 if open_hat else .022)


def pluck(note, length=.36, bright=False):
    t = ticks(length)
    phi = 2 * np.pi * hz(note) * t
    air = .18 * np.sin(2 * phi + .21) + .09 * np.sin(3 * phi + .35)
    if bright:
        air += .055 * np.sin(5 * phi + .45)
    return (.69 * np.sin(phi) + air * np.exp(-t / .13)
            + .18 * np.sin(phi * 1.006 + .6)) * env(t, .0065, .145)


def pad(note, length, lane):
    t = ticks(length)
    phi = 2 * np.pi * hz(note) * t + lane * .81
    bend = .23 * np.sin(2 * np.pi * (.42 + lane * .07) * t + lane)
    warm = .59 * np.sin(phi + bend) + .22 * np.sin(phi * .998 + 1.4)
    warm += .13 * np.sin(2 * phi + .1) + .06 * np.sin(3 * phi + .5)
    shape = (1 - np.exp(-t / .285)) * np.clip((t[-1] - t) / .47, 0, 1)
    return warm * shape


def bass(note, length=.43):
    t = ticks(length)
    phi = 2 * np.pi * hz(note) * t + .08 * np.sin(7 * t)
    fundamental = .79 * np.sin(phi) + .19 * np.sin(2 * phi) + .055 * np.sin(4 * phi)
    return fundamental * env(t, .017, .26, .066)


# Six original bars. Offset values below are seconds at 120 BPM.
chords = [
    (38, (57, 60, 64, 65), (69, 74, 72, 77)),
    (34, (57, 60, 62, 65), (74, 77, 81, 72)),
    (43, (58, 62, 65, 69), (70, 74, 77, 69)),
    (38, (60, 64, 65, 69), (74, 81, 84, 77)),
    (34, (57, 60, 62, 65), (77, 84, 81, 74)),
    (33, (55, 61, 64, 67), (73, 76, 82, 81)),
]
for bar, (root, chord, lead) in enumerate(chords):
    at = bar * 4 * BEAT
    lift = bar >= 3
    for i, note in enumerate(chord):
        add(at, pad(note, 2.30, i), .072 if lift else .061, (-.68, -.25, .28, .69)[i])
    for i, offset in enumerate((.0, .375, .75, 1.125, 1.50, 1.75)):
        note = chord[(i + (bar % 2)) % len(chord)]
        add(at + offset, pluck(note, .39, lift), .101 if lift else .082,
            (-.63, .48, -.33, .61, -.49, .33)[i])
    for i, (offset, note) in enumerate(zip((.0, .625, 1.0, 1.625), (root, root, root + 12, root))):
        add(at + offset, bass(note, .46 if i % 2 == 0 else .31), .268 if lift else .183, 0.)
    for i, (offset, note) in enumerate(zip((.25, .875, 1.25, 1.75), lead)):
        if not lift and i in (1, 3):
            continue
        sound = pluck(note, .41, lift)
        add(at + offset, sound, .112 if lift else .069, (-.21, .26, -.19, .29)[i])
        add(at + offset + .1875, sound, .031 if lift else .018, (.55, -.62, .55, -.62)[i])
    for i in range(4):
        add(at + i * BEAT, kick(), (.64 if lift else .43) * (1 if i % 2 == 0 else .79))
    for i in (1, 3):
        add(at + i * BEAT, clap(), (.22 if lift else .13), -.12 if i == 1 else .13)
    for i in range(8):
        add(at + i * (BEAT / 2), hat(open_hat=i % 2 == 1), (.14 if lift else .083) * (.74 if i % 2 == 0 else 1.),
            -.32 if i % 2 == 0 else .38)
    if lift:
        add(at + 1.875, hat(), .095, -.66)

# Remove sub-audible rumble, round peaks, and release cleanly at the end.
MIX[:] = signal.sosfilt(signal.butter(2, 25, fs=RATE, btype="highpass", output="sos"), MIX, axis=0)
MIX[:] = np.tanh(MIX * 1.42)
MIX[:220] *= np.linspace(0, 1, 220)[:, None]
MIX[-2500:] *= np.linspace(1, 0, 2500)[:, None]
MIX *= .87 / np.max(np.abs(MIX))
pcm = np.rint(MIX * 32767).astype(np.int16)
wavfile.write(OUT / "music-study.wav", RATE, pcm)

# Use the actual written PCM, folded to mono for the graph.
mono = pcm.astype(np.float64).mean(axis=1) / 32767
blocks = mono.reshape(360, -1)
wave = np.rint(127 * np.stack((blocks.min(axis=1), blocks.max(axis=1)), axis=-1)).astype(np.int16)
data = {
    "duration": DURATION,
    "beats": [i * BEAT for i in range(round(DURATION / BEAT))],
    "wave": wave.tolist(),
}
(OUT / "music-study.wave.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")
