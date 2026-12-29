"""Run the warehouse intervention with physically simulated robots and cargo."""
import argparse
import json
from math import atan2, cos, degrees, hypot, sin
from pathlib import Path

import mujoco as mj
import numpy as np

from examples.airground.ground import HOME, DOCK, TRACK, RADIUS, LANE
from examples.warehouse.run import ray

if __package__:
    from . import air, rough, shop, world
else:
    import air, rough, shop, world

MODES = ("main", "fast", "no_wind", "blind", "lost", "flat", "flat_fast", "stress", "flat_stress")
STEP = .002
GATE = (HOME[0], LANE)
ENTRY = (HOME[0], -LANE)
EXIT = (DOCK[0], -LANE)


def check_lanes(m, d):
    o = d.camera("survey").xpos.copy()
    blocked, beams = [], []
    for side in (1, -1):
        target = [0, side * LANE, 0]
        distance, hit = ray(m, d, o, target, "cf2")
        if distance < 0:
            raise RuntimeError("Unresolved return")
        if distance < np.linalg.norm(target - o) - .08:
            blocked.append(side)
        beams.append(dict(side=side, origin=o.tolist(), target=target, range_m=distance, hit=hit))
    return dict(blocked=blocked, beams=beams)


def decision(blocked):
    return "reverse" if blocked == [1] else "hold"


def drive_to(dx, dy, yaw, limit, reverse=False):
    angle = atan2(dy, dx) - yaw + (np.pi if reverse else 0)
    error = atan2(sin(angle), cos(angle))
    turn = max(-2., min(2., 4 * error))
    speed = min(limit, 2.5 * hypot(dx, dy)) if abs(error) < .15 else 0.
    return (-speed if reverse else speed), turn


class Route:
    def __init__(self, mode):
        self.mode = mode
        self.events = []
        self.phase = "stage"
        self.request = None
        self.stopped = False
        self.arrived = None
        self.finished = False
        self.beams = []
        self.cross_speed = 1.8 if mode.endswith("stress") else 1.5 if mode.endswith("fast") else .35

    def update(self, m, d, t):
        cart = d.body("cart")
        x, y = xy = cart.xpos[:2]
        yaw = atan2(cart.xmat[3], cart.xmat[0])
        speed = turn = 0.
        v = hypot(*cart.cvel[3:5])

        def event(label, **fields):
            self.events.append(dict(t=t, event=label, **fields))

        if self.phase == "stage":
            if hypot(*(GATE - xy)) < .025:
                self.phase = "wait"
                event("staged")
            else:
                speed, turn = drive_to(*(GATE - xy), yaw, .43)
        if self.phase == "wait":
            turn = max(-2., min(2., -4 * yaw))
            if t >= 4.2:
                report = check_lanes(m, d)
                event("first_scan", **report)
                if 1 not in report["blocked"]:
                    self.phase = "north"
                    event("choose_north")
                else:
                    self.phase = "hold"
        if self.phase == "north":
            speed, turn = drive_to(*(np.subtract((DOCK[0], LANE), xy)), yaw, .40)
            origin = [x + .161*cos(yaw), y + .161*sin(yaw), .10]
            target = [origin[0] + cos(yaw), origin[1] + sin(yaw), .10]
            distance, hit = ray(m, d, origin, target, "cart")
            reading = dict(origin=origin, target=target, range_m=distance, hit=hit)
            self.beams.append(dict(t=t, **reading))
            if 0 < distance < .40 and self.request is None:
                event("alert", **reading, speed_m_s=v)
                self.request = t
                if self.mode != "blind":
                    self.phase = "brake"
                    event("brake")
                event("request")
        if self.phase == "brake":
            speed = turn = 0.
            if v < .005 and not self.stopped:
                self.stopped = True
                event("stopped", speed_m_s=v, xy=xy.tolist())
            if t >= round(self.request + air.RECHECK_S, 3):
                report = check_lanes(m, d)
                event("recheck", **report)
                packet = report["blocked"] if self.mode != "lost" else None
                event("packet", blocked=packet)
                self.phase = decision(packet) if self.stopped else "hold"
                event("choose_south" if self.phase == "reverse" else "hold")
        if self.phase in ("reverse", "transfer", "cross", "dock"):
            goals = {"reverse": GATE, "transfer": ENTRY, "cross": EXIT, "dock": DOCK}
            next_phase = {"reverse": "transfer", "transfer": "cross", "cross": "dock", "dock": "settle"}
            delta = goals[self.phase] - xy
            if hypot(*delta) < .025:
                self.phase = next_phase[self.phase]
                event(self.phase, xy=xy.tolist())
                if self.phase == "settle":
                    self.arrived = t
            else:
                limit = {"reverse": .36, "transfer": .46, "cross": .45, "dock": .37}[self.phase]
                if self.phase == "cross" and -.95 <= x < .80:
                    limit = self.cross_speed
                speed, turn = drive_to(*delta, yaw, limit, self.phase == "reverse")
        if self.phase == "settle" and t >= self.arrived + 1.:
            self.finished = True
        if self.phase == "hold" and self.request and t > self.request + air.RECHECK_S + 1.:
            self.finished = True
        d.actuator("left_speed").ctrl[0] = (speed - turn * TRACK / 2) / RADIUS
        d.actuator("right_speed").ctrl[0] = (speed + turn * TRACK / 2) / RADIUS


class Contacts:
    def __init__(self, m):
        self.names = [m.geom(i).name for i in range(m.ngeom)]
        self.bodies = [m.body(i).name for i in m.geom_bodyid]
        self.hits = {}
        self.load = np.zeros(6)

    def read(self, m, d, t):
        forces = {}
        for i, (a, b) in enumerate(d.contact.geom):
            for g, other in ((a, b), (b, a)):
                name, body = self.names[g], self.bodies[other]
                if name.startswith("crossing_"):
                    mj.mj_contactForce(m, d, i, self.load)
                    key = f"{name}:{body}:{other}"
                    forces[key] = forces.get(key, 0.) + float(self.load[0])
                if (body == "cf2" or
                    (body.startswith("cart") and (self.bodies[g].startswith("intruder")
                                                   or name.startswith("rack_"))) or
                    (body.startswith(("bin", "bearing_")) and name == "floor")):
                    self.hits.setdefault(body, dict(t=t, geom_ids=[int(g), int(other)], hit=name))
        return forces


def trial(m, mode):
    d = mj.MjData(m)
    route, aircraft, contacts = Route(mode), air.Controller(m, wind=mode != "no_wind"), Contacts(m)
    names = [m.body(i).name for i in range(1, m.nbody)]
    wheels = [m.joint(s).qposadr[0] for s in ("left", "right")]
    v = m.jnt_dofadr[m.body("cart").jntadr[0]]
    frames = []
    m.opt.wind[:] = 0.
    for i in range(17001):
        t = i / 500
        mj.mj_kinematics(m, d)
        if not i % 5:
            mj.mj_forward(m, d)
            route.update(m, d, t)
        shop.control(m, d)
        aircraft.update(d, route.request is not None)
        q, vel = d.qpos.copy(), d.qvel.copy()
        mj.mj_step(m, d)
        # mj_step has advanced qpos and qvel. Derived fields still describe t.
        poses = dict(zip(names, np.concatenate([d.xpos[1:], d.xquat[1:]], 1).round(9).tolist()))
        cr, ar = d.body("cart").xmat, d.body("cf2").xmat
        forces = contacts.read(m, d, t)
        frames.append(dict(
            t=t, poses=poses, cart=poses["cart"], bin=poses["bin"], cf2=poses["cf2"],
            wheels=q[wheels].tolist(), rpm=aircraft.drive.rpm.tolist(),
            qpos=q.tolist(), qvel=vel.tolist(), ctrl=d.ctrl.tolist(), wind=m.opt.wind.tolist(),
            target=aircraft.target.tolist(), phase=route.phase, crossing_N=forces,
            cart_speed_m_s=hypot(*vel[v:v+2]), cart_az_m_s2=float(d.qacc[v+2]),
            cart_roll_deg=degrees(atan2(cr[7], cr[8])),
            cart_pitch_deg=degrees(atan2(-cr[6], hypot(cr[7], cr[8]))),
            cf2_roll_deg=degrees(atan2(ar[7], ar[8])),
            cf2_error_m=float(np.linalg.norm(d.body("cf2").xpos - aircraft.target)),
        ))
        if route.finished or (mode == "blind" and contacts.hits and
                              t >= next(iter(contacts.hits.values()))["t"] + .1):
            break
    inspection = rough.inspection(m, d)
    return dict(mode=mode, events=route.events, hits=contacts.hits,
                inspection=inspection, beams=route.beams, frames=frames)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--mode", choices=(*MODES, "all"), default="main")
    parser.add_argument("--out", type=Path, default=Path("runs/mission2"))
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    for mode in MODES if args.mode == "all" else [args.mode]:
        m = world.build(args.cache, args.fetch, flat=mode.startswith("flat"))
        run = trial(m, mode)
        print(mode, run["events"], run["hits"], run["inspection"]["count"], flush=True)
        with (args.out / f"{mode}.json").open("w") as f:
            json.dump(run, f, separators=(",", ":"), allow_nan=False)


if __name__ == "__main__":
    main()


