# Numerical limits and negative evidence

The first pre-mounted test used three hinges with no axial degree of freedom. At 100 µs it produced the following MuJoCo warning. Its work integral was invalid and is excluded.

```text
WARNING: Nan, Inf or huge value in QPOS at DOF 0. The simulation is unstable. Time = 0.1826.
```

In that configuration the translational part of each body inverse weight was zero. A diagnostic found an almost zero constraint diagonal approximation before an extreme angular velocity. This is a clue, not a proven root cause. The working bench allows the middle wheel to slide vertically against a lower stop in all cases where it exists. Failed simulations stop the runner. The 22 reported cases use this revised model.

A separate check varied the idler starting angle by ±0.01 pitch (±0.09°) before a forward drop. Both signs remained about 10 mm above the seat at 0.18 s for 100, 50 and 25 µs steps. [Additional measurements](phase-check.csv) used the same geometry with an independently written simulation loop. To repeat the perturbation set the initial idler hinge angle to ±0.01 × 2π / 40 radians in a fresh guided-drop run, before the first step. All subsequent movement comes from the simulation. These few points show sensitivity to alignment. They do not define a tolerance interval.

最初的三个纯转动关节在 100 微秒步长下数值失稳，未采用其功积分。中间轮增加轴向自由度和下限位后，报告中的工况不再出现这一警告。额外改变初相 ±0.09° 时，在三种步长下都观察到卡住。不能据此确定实物公差。
