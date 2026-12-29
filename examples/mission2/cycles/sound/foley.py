"""Procedural stereo mechanical Foley. All sources are local synthesis.
The resonances, room and mix are design choices, not acoustic measurements.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import wave
import numpy as np
from scipy import signal

SR = 48_000
TAU = 2 * np.pi
F = np.float32


@dataclass(frozen=True)
class Cue:
    t: float
    kind: str
    gain: float = 1.
    tag: str = ""
    body: str = 'cart'
    distance: float | None = None
    pan: float | None = None
    sim_s: float | None = None
    case: str = ''
    clip: str = ''


def db(x):
    return float(20. * np.log10(max(1e-12, float(x))))


def integrated(x):
    """Stereo 48 kHz K-weighting, absolute and relative gated integration."""
    sections = np.array([
        [1.53512485958697, -2.69169618940638, 1.19839281085285, 1., -1.69065929318241, .73248077421585],
        [1., -2., 1., 1., -1.99004745483398, .99007225036621],
    ])
    hop = SR // 10
    n = len(x) // hop
    if n < 4:
        return integrated(np.pad(x, ((0, 4 * hop - len(x)), (0, 0))))
    energy = np.zeros(n)
    for k in range(2):
        y = signal.sosfilt(sections, x[:n * hop, k])
        energy += np.mean(y.reshape(n, hop) ** 2, axis=1)
    blocks = np.convolve(energy, np.full(4, .25), 'valid')
    blocks = blocks[blocks > 10. ** ((-70. + .691) / 10.)]
    if not len(blocks):
        raise ValueError("No audible frames")
    return float(-.691 + 10. * np.log10(blocks[blocks > .1 * blocks.mean()].mean()))


def peak(x):
    """Estimated intersample peak with fourfold sinc interpolation."""
    return max(float(np.max(np.abs(signal.resample_poly(x[:, k], 4, 1,
               window=('kaiser', 8.))))) for k in range(2))


def stats(x):
    return {
        "samples_per_channel": len(x), "seconds": len(x) / SR,
        "integrated_lufs": round(integrated(x), 2),
        "sample_peak_dbfs": round(db(np.abs(x).max()), 2),
        "true_peak_4x_dbtp": round(db(peak(x)), 2),
        "lr_correlation": round(float(np.corrcoef(x.T)[0, 1]), 3),
    }


def master(x, target=-18.7):
    """Common stereo gain, preserving the balance of all shots."""
    x = filt(x, 32., 'highpass')
    for side, seconds in [(x, .23), (x[::-1], .72)]:
        m = min(len(x), round(seconds * SR))
        side[:m] *= np.sin(np.linspace(0., np.pi / 2., m, dtype=F))[:, None] ** 2
    x *= 10. ** ((target - integrated(x)) / 20.)
    a = np.abs(x)
    knee = .49
    over = a > knee
    x[over] = np.sign(x[over]) * (knee + .24 * np.tanh((a[over] - knee) / .24))
    x *= min(10. ** ((target - integrated(x)) / 20.), .775 / peak(x))
    if not np.isfinite(x).all():
        raise ValueError("Non-finite samples")
    return x


def save(path: Path, x):
    """Interleaved 24-bit PCM, deterministic TPDF dither."""
    if np.max(np.abs(x)) >= 1:
        raise ValueError("Clipped signal")
    rng = np.random.default_rng(8007)
    with wave.open(str(path), "wb") as f:
        f.setparams((2, 3, SR, len(x), 'NONE', 'PCM'))
        for first in range(0, len(x), SR):
            p = x[first:first + SR].astype(np.float64).ravel() * 2 ** 23
            p += rng.random(len(p)) - rng.random(len(p))
            f.writeframesraw(np.rint(p).astype('<i4').view('u1').reshape(-1, 4)[:, :3].tobytes())


def filt(x, cut, mode):
    sos = signal.butter(2, cut, btype=mode, fs=SR, output="sos")
    return signal.sosfilt(sos, x, axis=0).astype(F)


def unit(x):
    return x / max(1e-10, np.sqrt(np.mean(x * x)))


def phase(hz):
    return (np.cumsum(hz, dtype='f8') * (TAU / SR) % TAU).astype(F)


# Contact noise passband, decay, structural modes (Hz, amplitude, decay), gain.
MATERIALS = {
    "plate": ((147, 1680), .024, [(151, 1.18, .041), (274, .92, .031),
              (427, .60, .023), (1024, .32, .015)], 1.89),
    "bearing": ((620, 5100), .008, [(530, .44, .019), (961, .88, .019),
                (1637, .94, .025), (2611, .55, .021), (4774, .28, .022)], 1.24),
    "steel": ((740, 6490), .009, [(733, .38, .024), (1365, 1.14, .035),
              (2281, 1.03, .037), (4187, .56, .024), (5983, .19, .021)], 1.56),
    "tote": ((260, 2760), .012, [(244, 1.06, .024), (472, .72, .021),
             (738, .59, .019), (1248, .36, .014)], 1.58),
    "brake": ((205, 980), .042, [(153, 1.07, .051), (235, 1.1, .042),
              (693, .29, .032)], 1.44),
    "park": ((180, 1840), .019, [(172, 1.42, .04), (293, 1.02, .019),
             (805, .34, .018)], 1.18),
    "trolley": ((84, 1620), .031, [(95, 1.8, .067), (227, .79, .055),
                (474, .52, .065), (765, .38, .035)], 2.55),
    "bumper": ((77, 2450), .029, [(91, 1.7, .058), (219, 1.16, .061),
               (419, .77, .082), (827, .54, .042), (1674, .22, .029)], 2.53),
    "landing": ((250, 2220), .013, [(214, .75, .02), (416, .61, .024),
                (928, .49, .031), (1541, .17, .016)], 1.02),
}


class Foley:
    """Film-time controls, independent moving emitters and one shared room.

    Every control is a vector on 'time' in seconds. Range in metres, negative
    pan for left. RPM and speed control the timbre even during slow motion.
    """
    def __init__(self, duration, time, control, cues, seed=63251):
        self.n = round(duration * SR)
        self.time = np.asarray(time, dtype='f8')
        self.grid = np.arange(self.n, dtype='f8') / SR
        self.control = control
        self.cues = cues
        self.rng = np.random.default_rng(seed)
        self.dry = np.zeros((self.n, 2), dtype=F)
        self.send = np.zeros(self.n, dtype=F)
        if not np.all(np.diff(self.time) > 0):
            raise ValueError("Time must increase strictly")
        for k, v in control.items():
            if np.shape(v) != self.time.shape or not np.all(np.isfinite(v)):
                raise ValueError(k)
        for cue in cues:
            if not 0. <= cue.t < duration or cue.kind not in MATERIALS:
                raise ValueError(cue)

    def c(self, name):
        return np.interp(self.grid, self.time, self.control[name]).astype(F)

    def band(self, lo, hi, n=None):
        white = self.rng.standard_normal(n or self.n, dtype=F)
        return unit(filt(white, (lo, hi), 'bandpass'))

    def wobble(self, hz):
        knots = np.arange(0., self.n + SR / hz, SR / hz)
        return np.interp(self.grid, knots / SR, self.rng.normal(size=len(knots))).astype(F)

    def hit(self, cue):
        (lo, hi), decay, modes, vol = MATERIALS[cue.kind]
        start = round(cue.t * SR)
        u = np.arange(round(.46 * SR), dtype=F) / SR
        a = self.rng.uniform(.92, 1.085)
        out = self.band(lo, hi, len(u)) * np.exp(-u / decay)
        for freq, weight, tau in modes:
            f = freq * a * self.rng.uniform(.97, 1.03)
            ph = self.rng.uniform(0., TAU)
            out += weight * np.sin(TAU * f * u + ph) * np.exp(-u / tau)
        out *= (1. - np.exp(-u / .0012)) * vol * cue.gain
        end = min(self.n, start + len(u))
        d, pan = cue.distance, cue.pan
        if d is None or pan is None:
            d = np.interp(cue.t, self.time, self.control[cue.body + '_range'])
            pan = np.interp(cue.t, self.time, self.control[cue.body + '_pan'])
        self.route(out[:end - start], d, pan, slice(start, end))

    def emitter(self, name, x):
        self.route(x, self.c(name + '_range'), self.c(name + '_pan'), slice(None))

    def route(self, x, distance, pan, span):
        d = np.maximum(.05, distance)
        pan = np.clip(pan, -.83, .83)
        near = .62 / (.62 + d)
        soft = filt(x, 1180., 'lowpass')
        x = soft + (.33 + .88 * near) * (x - soft)
        self.send[span] += x * (.13 + .17 * near)
        x *= (.49 / (.24 + d)) ** .71
        self.dry[span, 0] += x * np.sqrt(.5 - .5 * pan)
        self.dry[span, 1] += x * np.sqrt(.5 + .5 * pan)

    def air(self):
        a = np.zeros(self.n, dtype=F)
        power = np.zeros_like(a)
        for i in range(4):
            r = np.abs(self.c('rpm_' + str(i))) / 60.
            g = np.minimum(r / 265., 1.65) ** 1.38
            power += .25 * g
            # Separate blade passage, shaft and turbulent wake components.
            phi = phase(r * (1 + .005 * self.wobble(12) + .013 * self.wobble(49)))
            blade = np.sin(2. * phi) + .26 * np.sin(4. * phi + .3)
            grain = self.band(370, 1690)
            a += g * ((.145 * blade + .151 * np.sin(phi)) *
                      (1. + .16 * self.wobble(8.3)) + .10 * grain * (1 + .34 * blade))
        a += (.22 * self.band(94, 410) + .085 * self.band(1060, 4220)) * power
        self.emitter('air', a * 1.02)

    def drive(self, name):
        heavy = name == 'trolley'
        speed = np.abs(self.c(name + '_speed'))
        v = np.minimum(speed / .54, 1.53)
        turn = phase(speed / (TAU * (.044 if heavy else .055)))
        drive = phase(speed * (243 if heavy else 383) * (1. + .017 * self.wobble(35)))
        body = .46 * self.band(63, 196) + .31 * self.band(229, 472)
        if heavy:
            body += .23 * self.band(404, 600) * (.44 + np.abs(self.wobble(14)))
        else:
            body += .13 * self.band(500, 1700)
        rough = 1. + .14 * np.sin(turn) + .09 * np.sin(3. * turn + .13)
        body *= rough * (1. + .105 * self.wobble(23) + .048 * self.wobble(82))
        motor = (.228 * np.sin(drive) + .109 * np.sin(2. * drive + .6) +
                 .065 * np.sin(5. * drive + 1.3)) * (1. + .18 * self.wobble(16))
        motor *= 1. / (1. + (speed / .64) ** 2.3)
        a = (body + motor) * np.minimum(v * 8., 1.) * v ** .60
        load = np.clip(self.c(name + '_load'), 0, 1)
        a += load * (.33 * self.band(170, 320) + .19 * self.band(571, 1720) + .31 * motor)
        self.emitter(name, a * (1.11 if heavy else .98))

    def space(self):
        # Early wall reflections and a short, dark diffuse tail.
        u = np.arange(round(.62 * SR), dtype=F) / SR
        for k in range(2):
            h = self.band(140, 2870, len(u)) * np.exp(-u / .088)
            h[u < .033] = 0
            h *= .62 / np.linalg.norm(h)
            for ms, gain in [(6.4, .34), (17.4, -.23), (24.9, .26), (36.8, .17)]:
                h[round((ms + self.rng.uniform(-2., 2.)) * .001 * SR)] += gain
            self.dry[:, k] += signal.oaconvolve(self.send, h)[:self.n]
        # Air circulation and crosswind with a coherent low end.
        flow = np.maximum(0., self.c("wind")) ** .78
        vent = .046 * self.band(60, 140) + .027 * self.band(172, 357)
        shared = vent * (1. + .09 * self.wobble(.63))
        shared += .26 * flow * self.band(55, 172) * (1. + .14 * self.wobble(12))
        shared += .17 * flow * self.band(720, 2580) * (1. + .22 * self.wobble(6))
        for k in range(2):
            air = .018 * self.band(280, 1290) + .008 * self.band(1250, 5100)
            gust = .185 * self.band(149, 475) + .142 * self.band(476, 1550)
            air += gust * flow * (1. + .24 * self.wobble(7.6))
            self.dry[:, k] += shared + air

    def render(self):
        self.air()
        self.drive("cart")
        self.drive("trolley")
        for cue in self.cues:
            self.hit(cue)
        self.space()
        return master(self.dry)
