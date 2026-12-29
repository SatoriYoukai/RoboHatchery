# Warehouse mission Foley

The solver supplies motion and contact information for this stereo track.
The timbres, mixing levels and room acoustics are sound design choices. No
external recordings, speech, music or audio service are involved.

## Rebuild from the included controls

In this directory, use Python 3.10 or 3.11 and run the following commands.

```sh
python -m pip install -r requirements.txt
python mix.py
python check.py
```

The compact `controls.json` supplies the cut, control curves, cue times,
camera-relative positions and source hashes. No simulation, renderer or
network access is needed after installing the dependencies. The scripts use
fixed random seeds. Numerical library and CPU differences can affect the
last bits of the output.

* `mission.wav` is stereo 48 kHz, 24-bit PCM. The 1,945 frames at 24 fps
  correspond to 3,890,000 samples per channel, or 81.042 seconds.
* `mission.stats.json` reports loudness and peak values measured by reopening
  the PCM. The meter applies stereo K-weighting, 400 ms windows at 100 ms
  intervals, absolute and relative gates, and a fourfold oversampled peak
  estimate. This file is refreshed on each render.
* `check.py` verifies file format, duration, headroom, fades, frame coverage
  and discrete cue positions on the shot clock. Perceived attacks also
  depend on each sound's envelope and room tail.

A separate FFmpeg check of the reference WAV gave -18.7 LUFS integrated,
9.8 LU loudness range and -2.8 dBTP. To repeat that optional check locally,
use the following command.

```sh
ffmpeg -hide_banner -i mission.wav -af ebur128=peak=true -f null -
```

## Change the edit

If you have the original 500 Hz logs and an updated cut, replace the paths
below as needed. The first command writes new controls and a new WAV.

```sh
python mix.py --timeline ../../../../work/timeline.json --runs ../../../../runs/mission2
python check.py --timeline ../../../../work/timeline.json
```

The timeline is a JSON array of consecutive zero-based frames. Each frame
has `i`, `clip`, `case`, simulation time `t` in seconds, camera position
`eye` and look-at point `aim` in metres. Each case refers to a solver
trace named `<case>.json` in the runs directory. If `sources.json` accompanies
the timeline, source hashes must match. The optional timeline argument to
`check.py` verifies its hash and compares cue timing to the actual frames.

## What drives the sound

* Four simulated RPM curves drive shaft, blade-passage and wake components.
  Each uses a small random fluctuation. The wind speed shapes the gust.
  Playback speed changes event spacing while leaving motor pitch tied to
  simulated RPM. Shutdown follows motor decay in the landing trace.
* Mean absolute wheel speed keeps the tug audible during pivots. The larger
  red trolley uses its simulated body speed and a different noise spectrum.
* Ramp forces and vertical acceleration peaks trigger short damped impacts.
  The tray and each bearing have their own position at the strike. First
  floor hits come directly from the solver log. Additional taps are estimated
  from vertical velocity changes near the insert or floor. Nearby secondary
  taps are grouped, so the cue count cannot measure physical impacts.
* Moving camera distance and direction control direct level, stereo balance,
  high-frequency roll-off and a shared short room tail. The room response and
  quiet ventilation bed are generated locally.

## Dependencies

The render uses Python's standard library, NumPy 2.2.6 and SciPy 1.15.2.
NumPy and SciPy use BSD-3-Clause licenses and are installed separately.
FFmpeg is optional for the independent check. No third-party audio assets
are bundled.

