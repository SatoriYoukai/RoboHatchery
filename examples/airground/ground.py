"""Loaded differential-drive cart with two driven wheels and two low-friction skids."""

from math import atan2, cos, sin, hypot
import mujoco as mj
import numpy as np

HOME = (-1.45, 0)
DOCK = (1.45, 0)
LANE = .7
RADIUS = .055
TRACK = .23
DT = .01


def plant(blocked, *, screens=False):
    if blocked not in (-1, 0, 1):
        raise ValueError("Use -1 for south, 0 for clear, +1 for north")
    pallet = (f'<geom name="pallet" type="box" size=".19 .24 .18" '
              f'pos="0 {blocked * LANE} .18" rgba=".88 .35 .16 1"/>') if blocked else ''
    panels = ''.join(
        f'<geom type="box" size=".98 .01 .275" pos="0 {side * .225} .275"/>'
        for side in (-1, 1)) if screens else ''
    xml = f"""
    <mujoco model="aisle">
      <option timestep=".002" integrator="implicitfast" cone="elliptic"/>
      <worldbody>
        <light pos="0 0 3" dir="0 0 -1" directional="true"/>
        <geom name="floor" type="plane" size="3 2 .1" rgba=".8 .82 .86 1"/>
        <geom name="rack" type="box" size="1 .24 .11" pos="0 0 .11" rgba=".15 .29 .4 1"/>
        {pallet}
        {panels}
        <body name="cart" pos="{HOME[0]} 0 .056">
          <freejoint/>
          <geom type="box" size=".14 .094 .023" pos="0 0 .038" mass="1.1" rgba=".05 .5 .49 1"/>
          <geom type="sphere" size=".018" pos=".115 0 -.037" friction=".005" priority="1" mass=".02"/>
          <geom type="sphere" size=".018" pos="-.115 0 -.037" friction=".005" priority="1" mass=".02"/>
          <body pos="0 {TRACK/2} 0">
            <joint name="left" axis="0 1 0"/>
            <geom type="cylinder" size="{RADIUS} .019" zaxis="0 1 0" mass=".15" rgba=".12 .15 .17 1"/>
          </body>
          <body pos="0 {-TRACK/2} 0">
            <joint name="right" axis="0 1 0"/>
            <geom type="cylinder" size="{RADIUS} .019" zaxis="0 1 0" mass=".15" rgba=".12 .15 .17 1"/>
          </body>
        </body>
        <body name="bin" pos="{HOME[0]} 0 .154">
          <freejoint/>
          <geom type="box" size=".074 .058 .035" mass=".25" rgba=".95 .65 .12 1"/>
        </body>
      </worldbody>
      <actuator>
        <velocity joint="left" kv=".15" forcerange="-.16 .16"/>
        <velocity joint="right" kv=".15" forcerange="-.16 .16"/>
      </actuator>
    </mujoco>
    """
    model = mj.MjModel.from_xml_string(xml)
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    return model, data


def range_m(model, data, origin, direction):
    ray = np.array(direction, dtype=float)
    ray /= np.linalg.norm(ray)
    return mj.mj_ray(model, data, np.asarray(origin, dtype=float), ray, None,
                     True, -1, np.zeros(1, dtype=np.int32))


def occupancy(model, data, pose):
    """Test two surveyed lane centres using ideal world-aligned slant ranges."""
    occupied = []
    ranges = []
    for side in (1, -1):
        ray = np.array([0, side * LANE, 0]) - pose
        measured = range_m(model, data, pose, ray)
        if measured <= 0:
            raise ValueError("No return from the survey beam")
        ranges.append(round(measured, 5))
        if np.linalg.norm(ray) - measured > .08:
            occupied.append(side)
    return occupied, ranges


def route(side, offset=LANE):
    left = (HOME[0], side * offset)
    right = (DOCK[0], side * offset)
    return [left, right, DOCK, right, left, HOME]


def drive(model, data, occupied, *, offset=LANE, timeout=55, receive=None):
    """Optionally poll receive(tick) for a single lane report during the trip."""
    initial = side = -1 if 1 in occupied else 1
    waypoints = route(side, offset)
    packet_action = local_trigger_s = None
    switched = False
    delivered = False
    detour = False
    distance = max_slip = 0.
    previous = np.array(HOME)
    trace = []
    collisions = 0
    dock = dock_error = dock_height = dock_speed = None
    rest = 0
    hazards = {model.geom("rack").id}
    if mj.mj_name2id(model, mj.mjtObj.mjOBJ_GEOM, "pallet") >= 0:
        hazards.add(model.geom("pallet").id)
    for tick in range(int(timeout / DT)):
        cart = data.body("cart")
        xy = cart.xpos[:2]
        x, y = xy
        yaw = atan2(cart.xmat[3], cart.xmat[0])
        bin_pos = data.body("bin").xpos
        max_slip = max(max_slip, hypot(*(bin_pos[:2] - xy)))
        distance += hypot(*(xy - previous))
        previous = xy.copy()
        if tick % 20 == 0:
            trace.append([round(float(v), 4) for v in (data.time, x, y, yaw, bin_pos[0], bin_pos[1])])
        if waypoints and hypot(*(waypoints[0] - xy)) < .035:
            reached = waypoints.pop(0)
            if reached == DOCK:
                dock = round(float(data.time), 3)
                dock_error = round(hypot(*(bin_pos[:2] - DOCK)), 5)
                dock_height = round(float(bin_pos[2]), 5)
                dock_speed = round(float(np.linalg.norm(data.qvel[:3])), 5)
                delivered = dock_error < .065 and dock_height > .11
        if receive is not None and packet_action is None:
            message = receive(tick)
            if message is not None:
                if delivered or detour:
                    packet_action = "already_committed"
                elif list(message) != [side]:
                    packet_action = "keep_route"
                else:
                    # Near the fork we can turn directly. Inside an aisle, first backtrack.
                    backtrack = x > HOME[0] + .05
                    prefix = [(HOME[0], side * offset), HOME] if backtrack else []
                    side = -side
                    waypoints = prefix + route(side, offset)
                    switched = True
                    packet_action = "backtrack" if backtrack else "turn_at_fork"
        speed = turn = 0.
        if waypoints:
            dx, dy = waypoints[0] - xy
            error = atan2(sin(atan2(dy, dx) - yaw), cos(atan2(dy, dx) - yaw))
            turn = max(-2., min(2., 4 * error))
            if abs(error) < .15:
                speed = min(.48, 2.5 * hypot(dx, dy))
                origin = [x + .161 * cos(yaw), y + .161 * sin(yaw), .1]
                reading = range_m(model, data, origin, [cos(yaw), sin(yaw), 0])
                if 0 < reading < .45 and not detour and not delivered:
                    detour = True
                    local_trigger_s = round(float(data.time), 3)
                    waypoints = [(HOME[0], side * offset), HOME] + route(-side, offset)
                    speed = turn = 0.
        else:
            rest += 1
            if rest >= 50:
                break
        data.ctrl[:] = [(speed - turn * TRACK / 2) / RADIUS, (speed + turn * TRACK / 2) / RADIUS]
        for _ in range(round(DT / model.opt.timestep)):
            mj.mj_step(model, data)
            collisions += sum(bool(hazards.intersection(c.geom)) for c in data.contact)
    if data.warning.number.any() or not np.isfinite(data.qpos).all():
        raise RuntimeError("Physics failure")
    error = hypot(*(xy - HOME))
    final_speed = float(np.linalg.norm(data.qvel[:3]))
    passed = bool(delivered and rest >= 50 and error < .05 and final_speed < .02
                  and collisions == 0 and max_slip < .05 and bin_pos[2] > .11)
    detail = {} if receive is None else dict(packet_action=packet_action, local_trigger_s=local_trigger_s)
    return dict(passed=passed, initial_lane=initial, replanned=detour or switched, dock_s=dock,
                ground_s=round(float(data.time), 3), distance_m=round(distance, 4),
                home_error_m=round(error, 4), speed_m_s=round(final_speed, 4),
                peak_bin_offset_m=round(max_slip, 4), obstacle_contacts=collisions,
                dock_bin_error_m=dock_error, dock_bin_z_m=dock_height, dock_speed_m_s=dock_speed,
                end_bin_z_m=round(float(bin_pos[2]), 5), trace=trace, **detail)

