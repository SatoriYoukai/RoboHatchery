# Watch a rover take shape

[Watch the full run](media/assembly.mp4) or open the [looping preview](../assets/preview.gif).
In this 15.52-second episode, the gantry installs a blue controller and an
orange battery. The rover powers up at 11.52 seconds and rolls 30.3 cm to
the left. The simulation clock continues across the camera cuts.

The recording uses the merged [AB policy](policy.md) on development seed 500
at level 2 with no injected fault. A picks each part and B places it.
The simulator supplies the phase schedule, the return to the starting pose
between parts, the power check and the wheel controller.

The large caption gives the current instruction. Check what happened in the
MuJoCo view and the three readings beside it.

- **Seated** counts modules in place out of the number required by this level.
- **Power** shows whether the simulated rover has power.
- **Travel** gives the signed change in the rover's x position since the start,
  in centimetres. Compare it with the signed target during the drive.

The clip illustrates one episode. Use the evaluation report to judge repeatability.

## Record another episode

Install the recording dependencies from the repository root with
`python -m pip install -e ".[video]"`. Follow the [training steps](cli.md#train-a-pick-policy-then-add-placement)
for A and B, then use the same output directory containing `AB.npz`.

```bash
python -m robotfoundry demo --out runs/primary --level 2 --seed 500 --policy AB --video runs/demo.mp4 --gif runs/preview.gif
```

Open `runs/primary/demo-AB.json` to check the result. Omit `--gif` to record
only the video. Matching output files, including the report, are overwritten.
MuJoCo needs an OpenGL context even when rendering offscreen.
On a headless Linux machine, set `MUJOCO_GL=egl` before launching Python if
an EGL driver is available.

The recorder encodes 25 frames per simulated second as a silent 1440 × 960 H.264
MP4. FFmpeg builds the optional GIF from that recording and reduces the frame
rate and dimensions as needed to stay under 4 MB. Installed fonts and graphics
drivers can change the appearance of a recording.
