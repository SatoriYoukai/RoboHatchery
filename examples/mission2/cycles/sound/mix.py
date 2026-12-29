"""Convert solver traces and the final cut into a small reusable Foley plan."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from itertools import groupby
from dataclasses import asdict
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

from foley import Cue, Foley, SR, save, stats

ROOT = Path(__file__).resolve().parent


def waves(rows, name):
    return np.asarray([row[name] for row in rows], dtype='f8')


def traces(run):
    """Return native-time controls, emitters and perceptually distinct cues."""
    f = run['frames']
    t = waves(f, 't')
    dt = float(np.median(np.diff(t)))
    if abs(dt - .002) > 1e-6:
        raise ValueError("This detector expects the 500 Hz solver output")
    pos = {
        'cart': waves(f, 'cart')[:, :3],
        'trolley': np.array([r['poses']['intruder'][:3] for r in f]),
        'air': waves(f, 'cf2')[:, :3],
    }
    pos['trolley'][:, 2] += .13
    ctrl = {f'rpm_{i}': r for i, r in enumerate(waves(f, 'rpm').T)}
    ctrl['wind'] = np.linalg.norm(waves(f, 'wind'), axis=1) / 4.5
    # The mean absolute speed of both wheels also captures an in-place pivot.
    speed = .055 * np.mean(np.abs(np.gradient(waves(f, 'wheels'), dt, axis=0)), axis=1)
    trolley = np.linalg.norm(np.gradient(pos['trolley'][:, :2], dt, axis=0), axis=1)
    for k, v in [('cart', speed), ('trolley', trolley)]:
        s = gaussian_filter1d(v, .012 / dt)
        ctrl[k + '_speed'] = np.maximum(s - .002, 0.)
        accel = np.gradient(gaussian_filter1d(s, .024 / dt), dt)
        ctrl[k + '_load'] = np.clip((np.abs(accel) - .12) / 3., 0., 1.)

    cues = []
    events = {item['event']: item['t'] for item in run.get('events', [])}
    if 'touch' in events:
        cues.append(Cue(events['touch'], 'landing', .43, 'aircraft floor contact', 'air'))
    if 'stopped' in events:
        cues.append(Cue(events['stopped'], 'brake', .79, 'stopped'))
    if 'settle' in events:
        idx = np.flatnonzero((t >= events['settle']) & (speed < .005))
        if len(idx):
            cues.append(Cue(t[idx[0]], 'park', .69, 'settle & wheel speed < .005 m/s'))
    if trolley.max() > .1:
        idx = np.flatnonzero((t > t[np.argmax(trolley)]) & (trolley < .01))
        if len(idx):
            cues.append(Cue(t[idx[0]], 'trolley', .46, 'trolley speed < .01 m/s', 'trolley'))
    if 'cart' in run.get('hits', {}):
        hit = run['hits']['cart']
        cues.append(Cue(hit['t'], 'bumper', .86, 'cart contact ' + hit['hit']))

    # Each plate may touch the left and right tyres at different instants.
    # Keep a strong hit from a chassis contact too, if the solver reports one.
    peaks = {}
    for i, row in enumerate(f):
        for key, force in row['crossing_N'].items():
            ramp, body, _ = key.split(':')
            if body not in ('cart', 'cart_left', 'cart_right'):
                continue
            if body != 'cart' and not ramp.endswith('_ramp_-1'):
                continue
            if force > peaks.get(key, (11., 0))[0]:
                peaks[key] = (force, i)
    for key, (force, i) in sorted(peaks.items()):
        body = key.split(':')[1]
        if body not in pos:
            pos[body] = np.asarray([r['poses'][body][:3] for r in f])
        cues.append(Cue(t[i], 'plate', min(.83, .57 * (force / 43.) ** .54),
                        f'{key}, peak {force:.1f} N', body))
    for i in find_peaks(waves(f, 'cart_az_m_s2'), height=7.8, distance=30)[0]:
        if t[i] > .15 and not any(abs(c.t - t[i]) < .05 for c in cues):
            cues.append(Cue(t[i], 'plate', min(.61, .29 * (f[i]['cart_az_m_s2'] / 10.) ** .5),
                            f"vertical acceleration {f[i]['cart_az_m_s2']:.1f} m/s^2"))

    # The model reports first floor hits but no bearing-to-insert force trace.
    # Infer likely insert contacts from the rising vertical velocity near it.
    def local_z(pose):
        w, x, y, z = pose[:, 3:].T
        return np.stack((2 * (x * z + w * y), 2 * (y * z - w * x),
                         1 - 2 * (x * x + y * y)), axis=1)

    tote = waves(f, 'bin')
    pos['bin'] = tote[:, :3]
    up = local_z(tote)
    fall = np.zeros((len(f), 6))
    floor = np.zeros_like(fall)
    floor_times = {name: hit['t'] for name, hit in run.get('hits', {}).items()
                   if hit['hit'] == 'floor'}
    for name, stamp in floor_times.items():
        if name == 'bin' or name.startswith('bearing_'):
            kind, level = ('tote', .92) if name == 'bin' else ('steel', .54)
            cues.append(Cue(stamp, kind, level, name + ' first floor contact', name))
    for j in range(6):
        q = np.array([r['poses'][f'bearing_{j}'] for r in f])
        name = f'bearing_{j}'
        pos[name] = q[:, :3]
        z = np.sum((q[:, :3] - tote[:, :3]) * up, axis=1)
        center = z[0] - .0023
        direction = local_z(q)
        axis = np.clip(np.abs(np.sum(up * direction, axis=1)), 0., 1.)
        rim = z - center * axis - .019 * np.sqrt(1. - axis ** 2)
        dv = np.pad(np.diff(q[:, 2], n=2) / dt, 1)
        within = (np.linalg.norm(q[:, :3] - tote[:, :3], axis=1) < .088) & (t < floor_times.get(name, np.inf))
        fall[:, j] = np.where(within & (rim > -.002) & (rim < .003) & (t > .15), dv, 0.)
        if name in floor_times:
            axis = np.clip(np.abs(direction[:, 2]), 0., 1.)
            rim = q[:, 2] - center * axis - .019 * np.sqrt(1. - axis ** 2)
            floor[:, j] = np.where((t > floor_times[name] + .035) & (rim < .001), dv, 0.)
    # Use the strongest member of each nearby cluster.
    mag = fall.max(axis=1)
    for i in find_peaks(mag, height=.028, distance=12)[0]:
        j = np.argmax(fall[i])
        cues.append(Cue(t[i], 'bearing', min(.85, .41 * (mag[i] / .052) ** .44),
                        f'bearing_{j} near insert, vertical dv {mag[i]:.3f} m/s', f'bearing_{j}'))
    mag = floor.max(axis=1)
    for i in find_peaks(mag, height=.083, distance=24)[0]:
        j = np.argmax(floor[i])
        cues.append(Cue(t[i], 'steel', min(.48, .31 * (mag[i] / .24) ** .45),
                        f'bearing_{j} near floor, vertical dv {mag[i]:.3f} m/s', f'bearing_{j}'))
    v = np.diff(tote[:, 2]) / dt
    dv = np.pad(np.diff(v), 1)
    for i in find_peaks(dv, height=.043, distance=22)[0]:
        if t[i] > .15 and np.min(v[i-5:i]) < -.03 and abs(t[i] - floor_times.get('bin', -1)) > .05:
            cues.append(Cue(t[i], 'tote', min(.82, .56 * (dv[i] / .15) ** .56),
                            f'tote vertical dv {dv[i]:.3f} m/s', 'bin'))
    return t, ctrl, pos, sorted(cues, key=lambda c: c.t)


def projection(eyes, aims, pos):
    # Filmic stereo panning. Reduce the lateral effect when looking straight down.
    right = np.cross(aims - eyes, np.array([0., 0., 1.]))
    right /= np.maximum(np.linalg.norm(right, axis=1, keepdims=True), .012)
    ray = pos - eyes
    dist = np.maximum(np.linalg.norm(ray, axis=1), .08)
    pan = np.clip(1.26 * np.sum(right * ray, axis=1) / dist, -.78, .78)
    return dist, pan


def plan(timeline, runs, fps, expected):
    from hashlib import sha256
    frames = json.loads(timeline.read_bytes())
    if [r['i'] for r in frames] != list(range(len(frames))):
        raise ValueError("Expected consecutive frame indices starting from zero")
    spans = [list(g) for key, g in groupby(frames, lambda r: (r['clip'], r['case']))]
    cuts, control, cues, sources = [], {}, [], {}
    for case in sorted({s[0]['case'] for s in spans}):
        blob = (runs / (case + '.json')).read_bytes()
        sources[case] = sha256(blob).hexdigest()
        if expected is not None and sources[case] != expected[case]:
            raise ValueError(case + " does not match the cut's source hash")
        times, src, pos, hits = traces(json.loads(blob))
        del blob
        for shot in spans:
            if shot[0]['case'] != case:
                continue
            clip = shot[0]['clip']
            first, end = shot[0]['i'], shot[-1]['i'] + 1
            s = waves(shot, 't')
            if np.any(np.diff(s) < 0.) or s.min() < times[0] - 1e-5 or s.max() > times[-1] + 1e-5:
                raise ValueError(clip + " has out-of-range or reverse playback")
            eyes, aims = waves(shot, 'eye'), waves(shot, 'aim')
            cuts.append(dict(clip=clip, case=case, first=first, end=end,
                             start_sim_s=s[0], end_sim_s=s[-1]))
            data = {k: np.interp(s, times, v) for k, v in src.items()}
            for name in ('air', 'trolley', 'cart'):
                p = pos[name]
                xyz = np.stack([np.interp(s, times, v) for v in p.T], axis=1)
                data[name + '_range'], data[name + '_pan'] = projection(eyes, aims, xyz)
            for k, v in data.items():
                control.setdefault(k, np.zeros(len(frames)))[first:end] = v
            if s[0] == s[-1]:
                continue
            for h in hits:
                if s[0] <= h.t <= s[-1]:
                    frame = first + np.interp(h.t, s, np.arange(len(s)))
                    def at(v, clock=s):
                        return np.array([[np.interp(h.t, clock, q) for q in v.T]])
                    dist, pan = projection(at(eyes), at(aims), at(pos[h.body], times))
                    cues.append(Cue(frame / fps, h.kind, round(float(h.gain), 5),
                                    f"{case} {h.t:.3f}s | {h.tag}", h.body,
                                    round(float(dist[0]), 5), round(float(pan[0]), 5),
                                    float(h.t), case, clip))

    # Keep pitch continuous and soften abrupt changes in perspective at edits.
    for k, values in control.items():
        sigma = 1.30 if k.endswith(('_pan', '_range')) else .52
        control[k] = gaussian_filter1d(values, sigma).round(8).tolist()
    ordered = []
    for cue in sorted(cues, key=lambda c: c.t):
        if not any(c.tag == cue.tag and cue.t - c.t < 1.01 / fps for c in ordered[-12:]):
            ordered.append(cue)
    return dict(fps=fps, frames=len(frames), controls=control,
                cues=[asdict(c) for c in ordered], cuts=sorted(cuts, key=lambda item: item['first']),
                source_sha256=sources, timeline_sha256=sha256(timeline.read_bytes()).hexdigest())


def mix(data):
    fps, n = data['fps'], data['frames']
    grid = np.arange(n) / fps
    return Foley(n / fps, grid, data['controls'], [Cue(**c) for c in data['cues']]).render()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--timeline', type=Path, help="Rebuild the controls from the cut and the solver logs")
    p.add_argument('--runs', type=Path, default=ROOT.parents[3] / 'runs' / 'mission2')
    p.add_argument('--fps', type=int, default=24)
    p.add_argument('--plan', type=Path, default=ROOT / 'controls.json')
    p.add_argument('--out', type=Path, default=ROOT / 'mission.wav')
    a = p.parse_args()
    if a.timeline:
        lookup = a.timeline.with_name('sources.json')
        expected = json.loads(lookup.read_bytes()) if lookup.is_file() else None
        data = plan(a.timeline, a.runs, a.fps, expected)
        a.plan.write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
    data = json.loads(a.plan.read_bytes())
    x = mix(data)
    if len(x) != round(data['frames'] * SR / data['fps']):
        raise ValueError('Duration mismatch')
    save(a.out, x)
    from scipy.io import wavfile
    rate, pcm = wavfile.read(a.out)
    if rate != SR or pcm.shape != x.shape or pcm.dtype != np.int32:
        raise ValueError('Unexpected PCM format')
    report = stats((pcm / (2 ** 31)).astype(np.float32))
    report.update(sample_rate=SR, picture_frames=data['frames'], cues=len(data['cues']))
    print(json.dumps(report, indent=2))
    a.out.with_suffix('.stats.json').write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
