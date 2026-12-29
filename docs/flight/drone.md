# Crazyflie 2 for the warehouse replay

Load `engine.js` and then `drone.js` as classic scripts. Call `const {group, spin} = window.makeDrone()` once. Apply the recorded body pose to `group` in metres with Z up and X forward. Call `spin(timeInSeconds)` on playback and on seeks. The four blade angles depend only on the supplied time.

## Source and licence

The visual meshes come from [MuJoCo Menagerie, bitcraze_crazyflie_2](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2), revision `0b8773ab17a2472e819ac366cd9f73d4df352435`. Their MIT notice, copyright (c) 2024 whoenig, is included in [CF2-LICENSE.txt](CF2-LICENSE.txt) and in the script. The viewer supplies Three.js r180 and its rounded box geometry under [THREE-LICENSE.txt](THREE-LICENSE.txt).

## Geometry and movement

The source frame and body origin are preserved. The script embeds the visual OBJ positions in metres (Float32), unit normals (signed normalized Int16), and triangle indices (Uint16) as little-endian Base64 data. No model or texture request is required when opened from a local file.

- `cf2_0.obj` is split into quadrants. Each propeller retains its original 843 vertices, 792 triangles, face winding and rest orientation. Subtracting the shaft centre from the positions and putting it back as the mesh translation gives each rotor an independent pivot.
- `cf2_1.obj`, `cf2_2.obj`, `cf2_4.obj`, `cf2_5.obj` and `cf2_6.obj` provide the deck, pin headers, motor cans, board and motor mounts. The coplanar top edges of the motor supports are raised 0.025 mm to prevent flicker.
- A rounded cell replaces the cuboid in `cf2_3.obj` using its 20.11 × 29.83 × 6.92 mm envelope. The wrap, label, wiring, contacts, indicators, connectors and underside circuit layout are illustrative. The label is drawn locally. Its barcode is decorative. These details do not change physics or sensors.

The shaft locations and signed apparent speeds follow `examples/warehouse/rotors.py`. The angle in radians is 2π times the signed revolutions per second times the replay time. This is a visual shutter effect. It provides no estimate of motor RPM or thrust.

| X (mm) | Y (mm) | Apparent rev/s |
| ---: | ---: | ---: |
| −33.299 | −33.362 | +4.12 |
| −33.299 | +31.954 | −4.26 |
| +32.017 | −33.362 | −4.05 |
| +32.017 | +31.954 | +4.19 |

With the battery print enabled, the model contains 31,972 triangles across 14 meshes. Fixed detail geometry is batched by finish. Only four rotations change during playback.
