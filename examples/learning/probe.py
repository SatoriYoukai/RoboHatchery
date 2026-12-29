"""Read one bounded demonstration shard or run two synthetic ONNX inputs."""
from __future__ import annotations

import hashlib
import json
from http.client import HTTPSConnection
import re
from urllib.parse import urlsplit

import numpy as np

MAX_BYTES = 5 * 1024**2
CDN = {"us.aws.cdn.hf.co", "cas-bridge.xethub.hf.co", "cdn-lfs.huggingface.co"}


def verified(data, item):
    if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise ValueError("Unexpected artifact length or SHA-256")
    return data


def sample(item):
    """Explicit one-file download. No tokens, cookies, persistence or proxy credentials."""
    url = item["url"]
    if not re.fullmatch(
        r"https://huggingface\.co/datasets/lerobot/[\w-]+/resolve/[0-9a-f]{40}/"
        r"data/chunk-[0-9]+/(file-|episode_)[0-9]+\.parquet", url, re.ASCII
    ) or not 0 < item["bytes"] <= MAX_BYTES:
        raise ValueError("Expected one small, revision-pinned LeRobot Parquet file")
    return verified(_get(url, item["bytes"]), item)


def header(item, expected):
    """Inspect one bounded Safetensors header. Tensor payloads are never loaded."""
    url = item["url"]
    if not re.fullmatch(
        r"https://huggingface\.co/lerobot/[\w-]+/resolve/[0-9a-f]{40}/model\.safetensors",
        url, re.ASCII
    ):
        raise ValueError("Expected a revision-pinned LeRobot model")
    prefix = _get(url, item["bytes"], partial=True)
    size = int.from_bytes(prefix[:8], "little")
    body = prefix[8:8 + size]
    if len(body) != size or hashlib.sha256(body).hexdigest() != expected:
        raise ValueError("Unexpected Safetensors header")
    metadata = json.loads(body)
    metadata.pop("__metadata__", None)
    last = max(t["data_offsets"][1] for t in metadata.values())
    if 8 + size + last != item["bytes"]:
        raise ValueError("Unexpected tensor offsets")
    return dict(header_sha256=expected, tensors=len(metadata), prefix_bytes=len(prefix))


def _get(url, size, partial=False):
    limit = 262144 if partial else size
    headers = {"Range": f"bytes=0-{limit-1}"} if partial else {}
    for hop in range(2):
        target = urlsplit(url)
        if hop and (target.scheme != "https" or target.netloc not in CDN):
            raise ValueError("Unexpected download host")
        conn = HTTPSConnection(target.netloc, timeout=30)
        try:
            conn.request("GET", target.path + ("?" + target.query if target.query else ""),
                         headers=headers)
            response = conn.getresponse()
            if hop == 0 and response.status in (302, 307):
                url = response.getheader("Location", "")
                continue
            if partial:
                expected = f"bytes 0-{limit-1}/{size}"
                if response.status != 206 or response.getheader("Content-Range") != expected:
                    raise ValueError("Server did not honor the bounded byte range")
            elif response.status != 200:
                raise ValueError(f"Could not retrieve shard (HTTP {response.status})")
            data = response.read(limit + 1)
            if len(data) != limit:
                raise ValueError("Unexpected response size")
            return data
        finally:
            conn.close()
    raise ValueError("Unexpected redirect")


def trajectory(data):
    """Decode only the control columns, including partial episodes at shard boundaries."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    file = pq.ParquetFile(pa.BufferReader(data))
    if not 0 < file.metadata.num_rows <= 100_000:
        raise ValueError("Unsupported shard size")
    columns = ["observation.state", "action", "episode_index", "frame_index"]
    table = file.read(columns=columns, use_threads=False)
    sizes = {}
    for name in columns[:2]:
        rows = np.asarray(table[name].to_pylist(), dtype=float)
        if (rows.ndim != 2 or not 0 < rows.shape[1] <= 1024
                or not np.isfinite(rows).all()):
            raise ValueError(f"Expected finite vectors for {name}")
        sizes[name] = rows.shape[1]
    episode, frame = (table[name].to_numpy() for name in columns[2:])
    if any(a.dtype.kind not in "iu" or (a < 0).any() for a in (episode, frame)):
        raise ValueError("Invalid episode or frame indices")
    within = episode[1:] == episode[:-1]
    return dict(pyarrow=pa.__version__, rows=len(table), widths=sizes,
                distinct_episodes=len(np.unique(episode)),
                nonconsecutive_frames=int(np.sum(within & (np.diff(frame) != 1))))


def inference(data):
    """Measure the native graph interface without starting a robot or simulator."""
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    session = ort.InferenceSession(data, options, providers=["CPUExecutionProvider"])
    inp, = session.get_inputs()
    out, = session.get_outputs()
    if (inp.name != "obs" or out.name != "continuous_actions"
            or inp.type != "tensor(float)" or out.type != "tensor(float)"
            or len(inp.shape) != 2 or inp.shape[0] != 1 or not 0 < inp.shape[1] <= 1024):
        raise ValueError("Unsupported graph interface")
    x = np.zeros(inp.shape, dtype=np.float32)
    y0, = session.run(None, {inp.name: x})
    x[0] = np.linspace(-.1, .1, x.shape[1])
    y1, = session.run(None, {inp.name: x})
    if any(list(y.shape) != out.shape or not np.isfinite(y).all() for y in (y0, y1)):
        raise ValueError("Unexpected output")
    return dict(onnxruntime=ort.__version__, obs=inp.shape, continuous_actions=out.shape,
                zero_norm=float(np.linalg.norm(y0)), change_norm=float(np.linalg.norm(y1 - y0)))
