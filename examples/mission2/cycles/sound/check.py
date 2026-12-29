"""Check the rendered WAV against its controls and optional timeline."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import wave

import numpy as np
from scipy.io import wavfile

from foley import SR, stats

ROOT = Path(__file__).resolve().parent


def verify(plan, wav, timeline=None):
    data = json.loads(plan.read_bytes())
    n, fps = data['frames'], data['fps']
    with wave.open(str(wav), 'rb') as stream:
        if (stream.getframerate(), stream.getnchannels(), stream.getsampwidth(),
            stream.getnframes()) != (SR, 2, 3, round(n * SR / fps)):
            raise ValueError('Expected film-length stereo 48 kHz PCM24')
    x = (wavfile.read(wav)[1] / 2**31).astype('f4')
    result = stats(x)
    if result['true_peak_4x_dbtp'] > -1 or np.max(np.abs(x[[0, -1]])) > .00001:
        raise ValueError('Check peak or fades')
    if any(len(row) != n for row in data['controls'].values()):
        raise ValueError('Mismatched number of control frames')
    if timeline:
        raw = timeline.read_bytes()
        if hashlib.sha256(raw).hexdigest() != data['timeline_sha256']:
            raise ValueError('Camera edit changed, regenerate the controls')
        clock = [frame['t'] for frame in json.loads(raw)]
    expected = 0
    for cut in data['cuts']:
        if cut['first'] != expected:
            raise ValueError('Missing or repeated frame')
        expected = cut['end']
    if expected != n:
        raise ValueError('Missing end of cut')
    worst = 0.
    for cue in data['cues']:
        f = cue['t'] * fps
        shot = next(s for s in data['cuts'] if s['first'] <= f + 1e-6 < s['end'])
        if (shot['case'], shot['clip']) != (cue['case'], cue['clip']):
            raise ValueError(cue)
        first, last = shot['first'], shot['end'] - 1
        if timeline:
            t = np.interp(f, np.arange(first, last+1), clock[first:last+1])
        else:
            t = np.interp(f, (first, last), (shot['start_sim_s'], shot['end_sim_s']))
        worst = max(worst, abs(t - cue['sim_s']))
    if worst > 1.e-5:
        raise ValueError('Cue time does not match this cut')
    result.update(picture_frames=n, cuts=len(data['cuts']), cues=len(data['cues']),
                  kinds=dict(Counter(c['kind'] for c in data['cues'])),
                  max_cue_clock_error_s=round(float(worst), 9),
                  timeline_hash_checked=bool(timeline))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, default=ROOT / 'controls.json')
    parser.add_argument('--wav', type=Path, default=ROOT / 'mission.wav')
    parser.add_argument('--timeline', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.plan, args.wav, args.timeline), indent=2))
