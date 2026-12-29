"""Small feedback policies for five Gymnasium-Robotics tasks. No hidden state access."""

import numpy as np


class Feedback:
    """Expose the same action interface as an external policy, one instance per episode."""

    def __init__(self, task, initial):
        self.task = task
        self.goal = initial["desired_goal"].copy()
        self.start = initial["achieved_goal"].copy()
        self.waypoints = []
        if task == "point-maze":
            # Both arms of this particular U join at x = 1.
            if abs(self.goal[1] - self.start[1]) > 0.6:
                self.waypoints = [np.array([1., round(p[1])]) for p in (self.start, self.goal)]
            self.waypoints.append(self.goal)

    def __call__(self, obs, step):
        state, item = obs["observation"], obs["achieved_goal"]
        if self.task == "point-maze":
            if len(self.waypoints) > 1 and np.linalg.norm(self.waypoints[0] - item) < 0.20:
                self.waypoints.pop(0)
            force = 1.6 * (self.waypoints[0] - item) - 0.45 * state[2:4]
            return np.clip(force, -1, 1).astype(np.float32)

        hand = state[:3]
        grip = 0.0
        if self.task == "fetch-reach":
            target = self.goal
        elif self.task == "fetch-pick":
            grip = 1.0 if step < 13 else -1.0
            if step < 7:
                target = item + [0, 0, 0.09]
            elif step < 17:
                target = item + [0, 0, -0.008]
            elif step < 23:
                target = self.start + [0, 0, 0.12]
            else:
                target = self.goal + [0, 0, 0.08 if step < 34 else 0.035]
        else:
            direction = self.goal - self.start
            direction[2] = 0
            direction /= max(np.linalg.norm(direction), 1e-8)
            behind = self.start - 0.09 * direction
            if step < 4:
                target = np.array([*hand[:2], 0.53])
            elif step < 12:
                target = behind + [0, 0, 0.10]
            elif step < 17:
                target = behind
            elif self.task == "fetch-push":
                remaining = float((self.goal - item) @ direction)
                target = self.goal - (max(remaining - 0.025, 0.0) + 0.038) * direction
            elif self.task == "fetch-slide":
                target = self.start + min(0.11, -0.09 + 0.03 * (step - 15)) * direction
            else:
                raise ValueError(self.task)
        return np.clip(np.r_[20.0 * (target - hand), grip], -1, 1).astype(np.float32)
