# Crazyflie rotor model for indoor warehouse simulation

The lab combines a MuJoCo body, a simulator's propulsion coefficients and a motor response fitted on another aircraft. This supports comparisons within the scene. A successful run does not validate a real vehicle. **Yaw is especially model-dependent.** The chosen reaction torque per unit thrust is about 5.52 times one published estimate.

## Body and shaft positions

The [MuJoCo Menagerie CF2 model](https://github.com/google-deepmind/mujoco_menagerie/blob/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2/cf2.xml) supplies a 0.027 kg body, a centre of mass at the body origin, and principal inertias of (2.3951, 2.3951, 3.2347) × 10⁻⁵ kg m². Its stock actuators apply collective thrust and three moments at a common site. The rotor variant replaces them with four force sites.

The site coordinates come from the hub bores in the [propeller mesh](https://github.com/google-deepmind/mujoco_menagerie/blob/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2/assets/cf2_0.obj). These are model coordinates, with no claim of physical measurement accuracy. Each site has z = 0.012953 m. A cross-check using the bounding-box midpoint of the 220 vertices within 0.6 mm of each listed axis agrees within 2 µm in x and y. The apparent blade rotation in a render is a separate visual effect.

| Motor | x (m) | y (m) | Planar radius (mm) | Reaction sign on body | Static trim (RPM) |
|---|---:|---:|---:|---:|---:|
| 0 | 0.032017 | −0.033362 | 46.24 | − | 14461.84 |
| 1 | −0.033299 | −0.033362 | 47.14 | + | 14174.59 |
| 2 | −0.033299 | 0.031954 | 46.15 | − | 14489.76 |
| 3 | 0.032017 | 0.031954 | 45.23 | + | 14770.89 |

## Quantities borrowed from gym-pybullet-drones

The [CF2X URDF](https://github.com/utiasDSL/gym-pybullet-drones/blob/cb844bf22426e1ccbc3011a14c61f87e4887978f/gym_pybullet_drones/assets/cf2x.urdf#L5-L11) supplies the coefficients and the 2.25 thrust-to-weight ratio. The [physics implementation](https://github.com/utiasDSL/gym-pybullet-drones/blob/cb844bf22426e1ccbc3011a14c61f87e4887978f/gym_pybullet_drones/envs/BaseAviary.py#L668-L686) establishes the RPM convention and the signs above. For actual speed n in revolutions per minute, each motor contributes

- upward body force F = KF n², with KF = 3.16 × 10⁻¹⁰ N/RPM²
- axial reaction Q = sign × KM n², with KM = 7.94 × 10⁻¹² N m/RPM²
- total body moment (y F, −x F, Q) in N m, including the force's moment arm.

The source URDF lists a 0.0397 m radial arm and rounds its projected offsets to ±0.028 m. Both the arm geometry and inertia here follow Menagerie. The [upstream speed formulas](https://github.com/utiasDSL/gym-pybullet-drones/blob/cb844bf22426e1ccbc3011a14c61f87e4887978f/gym_pybullet_drones/envs/BaseAviary.py#L115-L118) give 14468.43 RPM at equal load and 21702.64 RPM at the nominal limit with its g = 9.8 m/s². The warehouse uses 9.81 m/s².

| Derived quantity | Warehouse value |
|---|---:|
| Equal-load reference, √(mg / (4 KF)) | 14475.81 RPM |
| Per-motor cap, √(2.25 mg / (4 KF)) | 21713.71 RPM |
| Four-motor thrust at cap, 2.25 mg | 0.5959575 N |

The cap is a simulation choice. At equal RPM the offset hub pattern produces residual roll and pitch moments. The trim above solves for total lift mg and zero moments before clipping. The local allocator inverts this force map and clips each command independently. Saturation can change all four requested components.

## Motor dynamics and evidence

Jonas Eschmann, Dario Albani and Giuseppe Loianno, [Data-Driven System Identification of Quadrotors Subject to Motor Delays](https://doi.org/10.1109/IROS58592.2024.10801441), IEEE/RSJ IROS 2024. Page references below use [arXiv:2404.07837v2](https://arxiv.org/abs/2404.07837v2), 24 September 2024.

- **Model.** [Page 2, Eq. (6), and page 3, derivation after Eq. (8)](https://arxiv.org/pdf/2404.07837v2#page=2) describe first-order motor speed response. For a setpoint u held over h seconds, use n_next = n + (1 − exp(−h / τ)) (u − n). Filter RPM first, then square it. After one τ, speed has completed 63.2% of a step from rest and quadratic thrust has reached about 40.0%.
- **Identification.** [Section IV.A on page 5 and Fig. 2 on page 6](https://arxiv.org/pdf/2404.07837v2#page=5) give τ = 0.072 s for a 27 g Crazyflie 2.1. The authors logged three flights at 1000 Hz and fitted the delay using the first flight. They inferred speed dynamics from onboard measurements. Applying that estimate to all four simulated motors in both directions is a transfer assumption.
- **Yaw limitation.** [Page 2, Eq. (5)](https://arxiv.org/pdf/2404.07837v2#page=2) defines the reaction coefficient relative to thrust. [Page 7, Fig. 7 and adjoining discussion](https://arxiv.org/pdf/2404.07837v2#page=7) report 0.004548 m and substantial uncertainty. The simulator's KM / KF is 0.025127 m. The difference changes available yaw moment for the same thrust imbalance. The lab takes the speed response from this paper and keeps the simulator coefficients.

**Bench comparison.** [Bitcraze's 2015 Crazyflie 2.0 experiment](https://www.bitcraze.io/2015/02/measuring-propeller-rpm-part-3/) reports around 180 ms to reach 25000 RPM for motor M1 on a full battery. Time to reach that speed and the first-order time constant measure different things. This single-motor result cannot establish a four-motor speed cap.

**Sensitivity cases.** Zero lag gives an instantaneous command as in the upstream force law. The 25 ms comparison has a precedent in A. T. Karasahin, Z. Wu and B. B. Kocer, [Research Square v1](https://doi.org/10.21203/rs.3.rs-8603104/v1), 4 March 2026, Table 2 on manuscript page 4 (PDF page 5). They list 0.025 s for a 32.1 g platform with 43 mm arms. That table gives a model value without identifying a time constant for this aircraft. The sources checked here do not establish 20 or 30 ms as measured RPM time constants for the 27 g configuration.
