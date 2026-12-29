"""Read only pinned data files from MuJoCo Playground and Menagerie."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import mujoco as mj

from robotfoundry import bodies


PLAYGROUND = "f295d3dd9d63c4f32fa79abc0a7e11e0da05c0a4"
POLICY = "rss2025/mujoco_playground/experimental/sim2sim/onnx/g1_policy.onnx"
SHA256 = "db2eb258494c1297c43d2b9ffa94cdbde97654c2a44cbab0b40fd4b990752a5b"
XML = "rss2025/mujoco_playground/_src/locomotion/g1/xmls/"
FLAT = "scene_mjx_feetonly_flat_terrain.xml"
ROBOT = "g1_mjx_feetonly.xml"

# The reference model has two solid hands in place of articulated fingers.
EXTRAS = {
    "mujoco_playground": (PLAYGROUND, {
        "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
        POLICY: SHA256,
        XML + FLAT: "a05233736c914984859fc0c94161036363a8972760699a59471fdd2aecb0bf2e",
        XML + ROBOT: "fae73d06ae6957ab38e59c67cac5b3665db6de27cd741602dd93951e3f82b72c",
        XML + "sensor.xml": "9f290a8614700c4fe51323208bf91594d960bcf5622806aeda6f9722d754e56a",
    }),
    "mujoco_menagerie": (bodies.REVISION, {
        "unitree_g1/assets/left_rubber_hand.STL":
            "cff2221a690fa69303f61fce68f2d155c1517b52efb6ca9262dd56e0bc6e70fe",
        "unitree_g1/assets/right_rubber_hand.STL":
            "99533b778bca6246144fa511bb9d4e555e075c641f2a0251e04372869cd99d67",
    }),
}

# Add a floor and sensor channels. Keep the root free and all 43 actuators live.
SCENE = """
<mujoco>
  <include file="g1_with_hands.xml"/>
  <visual>
    <headlight ambient=".46 .49 .53" diffuse=".64 .65 .7" specular=".18 .18 .18"/>
    <quality shadowsize="2048"/>
  </visual>
  <asset>
    <texture type="skybox" builtin="gradient" rgb1=".05 .10 .18" rgb2=".47 .57 .69"
             width="256" height="1536"/>
    <texture name="grid" type="2d" builtin="checker" rgb1=".15 .21 .27"
             rgb2=".19 .26 .33" mark="edge" markrgb=".36 .45 .53" width="256" height="256"/>
    <material name="mat" texture="grid" texuniform="true" texrepeat="1 1" reflectance=".04"/>
  </asset>
  <worldbody>
    <light pos="3 -2 5" dir="-.2 .28 -1" cutoff="52" exponent="1" attenuation="1 0 0" diffuse=".56 .51 .44"/>
    <light pos="-1 0 3" dir=".3 -.3 -1" directional="true" castshadow="false" diffuse=".28 .45 .54"/>
    <geom name="floor" size="0 0 0.01" type="plane" material="mat"/>
  </worldbody>
  <sensor>
    <velocimeter site="imu_in_pelvis" name="local_linvel_pelvis"/>
    <gyro site="imu_in_pelvis" name="gyro_pelvis"/>
  </sensor>
</mujoco>
"""


def load(cache: Path, fetch: bool, policy: Path | None = None):
    """Return both compiled models and verified ONNX bytes, offline by default."""
    def read(item):
        repo, rev, path, digest = item
        url = f"https://raw.githubusercontent.com/google-deepmind/{repo}/{rev}/{path}"
        if path == POLICY and policy is not None:
            # A file obtained via the catalog must pass the same check. Never overwrite it.
            try:
                data = bodies._read_asset(policy, url, digest, False)
            except (FileNotFoundError, ValueError) as exc:
                raise ValueError(f"Missing or mismatched --policy. Expected SHA-256 {digest}") from exc
        else:
            data = bodies._read_asset(cache / rev / path, url, digest, fetch)
        return Path(path).name, data

    jobs = [(repo, rev, path, digest) for repo, (rev, files) in EXTRAS.items()
            for path, digest in files.items()]
    with ThreadPoolExecutor(max_workers=4) as pool:
        extra = dict(pool.map(read, jobs))
    body = bodies.load_assets("g1", cache=cache, fetch=fetch)
    target = mj.MjModel.from_xml_string(SCENE, assets=body)
    weights = extra.pop(Path(POLICY).name)
    del extra["LICENSE"]
    scene = extra.pop(FLAT).decode()
    # Redirect upstream relative mesh paths to the verified in-memory filesystem.
    extra[ROBOT] = extra[ROBOT].replace(b"../../../../../mujoco_menagerie/unitree_g1/assets/", b"")
    extra.update({Path(k).name: v for k, v in body.items() if k.endswith(".STL")})
    reference = mj.MjModel.from_xml_string(scene, assets=extra)
    return reference, target, weights
