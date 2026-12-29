"""Post hoc control using only the pre-grasp battery x and the grasp command log."""

import argparse
from pathlib import Path

from robotfoundry.sim import run

from .run import Pick, Place, fit_base, layouts, shifted_xml, write


class EarlyOnly(Place):
    def observe(self, model, data, frame):
        if self.initial_x is None and frame["stage"] == "approach":
            self.initial_x = float(data.body("battery").xpos[0])


def trial(base, kind, seed, shift_mm):
    pick = Pick(base, shift_mm if kind == "drift" else 0)

    def correct(late_mm, early_mm):
        if late_mm is not None:
            raise RuntimeError("The control must not read the post-lift offset")
        # Both errors use the same nominal source x, which cancels.
        return pick.grasp_error_mm - early_mm

    place = EarlyOnly(base, correct)
    xml = (lambda layout: shifted_xml(layout, shift_mm)) if kind == "registration" else None
    result, _ = run(seed, 1, pick=pick, place=place, capture=place.observe,
                    xml_factory=xml, label="no_late")
    return dict(seed=seed, shift_mm=shift_mm, measured_mm=place.measured_mm,
                early_mm=getattr(place, "early_mm", None), grasp_error_mm=pick.grasp_error_mm,
                command_mm=place.command_mm, success=result["success"], failure=result["failure"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    base = fit_base()
    for kind, first in (("registration", 912000), ("drift", 922000)):
        rows = [trial(base, kind, seed, shift) for seed, m in layouts(first, 3)
                for shift in (-m, m)]
        folder = args.out / kind
        folder.mkdir()
        write(folder / "no_late.json", rows)
        print(f"{kind}: {sum(row['success'] for row in rows)}/{len(rows)}")


if __name__ == "__main__":
    main()
