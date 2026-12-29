# Inspect demonstration data and policies

The [learning collection](../../catalog/collections/learning.json) contains
revision-pinned references and [probe results](report.json). The external
datasets and model weights stay upstream. Run the examples from a trusted
checkout. Review the card, source and license before downloading.

## A small control table

```sh
python -m pip install -e ".[trajectories]"
python -m catalog show demos-pusht
python -m examples.learning demos-pusht --sample
```

The last command downloads a **674,393-byte** Parquet table into memory.
It verifies the byte count and SHA-256 before reading the state, action,
episode and frame columns. PushT yielded 25,650 rows across 206 episodes.
Both state and action have two components. The probe checks finite vectors
and counts gaps between successive frame numbers inside an episode.

For scripted bimanual assembly data, try
`python -m examples.learning demos-aloha-sim-transfer-cube-scripted --sample`.
This table is 2,622,109 bytes. It has 20,000 rows across 50 episodes and
14-component action vectors. A separate source with human demonstrations
has three shards. The [report](report.json) covers just its first 9,200 rows.

The sample command requests only the first control file listed on a
`loaded` card, with a 5 MiB cap and one permitted redirect to a Hugging
Face CDN. It skips the video files. Use `--file path/to/file.parquet` for
a previously saved copy of the pinned shard. For numerical work, pass
`probe.sample(item)` to `pyarrow.BufferReader`, where `item` is the card's
first `external_artifacts` entry.

## Follow the data to a checkpoint

```sh
python -m catalog plan demos-pusht policy-diffusion-pusht
python -m catalog plan lerobot-diffusion policy-diffusion-pusht
python -m examples.learning policy-diffusion-pusht --header
```

The first plan follows the dataset named by the
[model card](https://huggingface.co/lerobot/diffusion_pusht/blob/046fc281b07dcb97b191aaf3d48b457347f3dabe/README.md).
The second finds the policy family. A model card can omit the exact data
revision used in training. A policy family can change its loader between
releases. These links are leads for testing compatibility.

The header command requests **256 KiB** via HTTP Range and refuses a
full-file response. It verifies the JSON header digest and checks the
last tensor offset against the upstream file size. For Diffusion PushT
the header describes 213 tensors. No policy is instantiated here.
Whole-file hashes for large checkpoints come from upstream LFS metadata.
These cards retain `source` status.

## Run a complete lightweight model

```sh
python -m pip install -e ".[bridge]"
python -m catalog fetch playground-go1-policy --remote --out runs/learning
python -m examples.learning playground-go1-policy --file runs/learning/go1_policy.onnx
```

The Go1 file is 772,916 bytes. ONNX Runtime runs on CPU after validation.
The two inputs are zeros and a linear ramp from −0.1 to 0.1. The report
contains the output norm at zero and the norm of the output change.
Check the linked upstream adapter for observation order and command scaling.

| Model | Input width | Output width |
| --- | ---: | ---: |
| Apollo | 112 | 32 |
| Berkeley Humanoid | 52 | 12 |
| Unitree Go1 | 48 | 12 |
| LEAP Hand | 57 | 16 |
| Booster T1 | 85 | 23 |

All five returned finite outputs that changed with the input. This test
measures model I/O. No robot moved. See the separate [G1 bridge](../bridge/)
for an example with simulated motion.

## Coverage and contributions

Of 96 dataset cards in the initial collection, 43 had their first control
shard decoded. The rest link to sources with inspected metadata. LIBERO
and LIBERO-10 share a byte-identical first shard of 843 rows. Counting
each distinct file once gives 1,075,834 rows across 42 files. Episodes
may overlap across releases. Split by episode and check for duplicates
before comparing policies. Data includes simulated and real demonstrations.

The 26 LeRobot checkpoint references use a pinned config, card and header.
Nine cite one of eight datasets in this collection. Individual cards link
to their license declarations. Check the original collection terms before
reusing converted data. The Playground [license statement](https://github.com/google-deepmind/mujoco_playground/blob/f295d3dd9d63c4f32fa79abc0a7e11e0da05c0a4/rss2025/README.md#license-and-disclaimer)
covers the five ONNX files.

To add an entry, copy a row with the same format and record the pinned
revision, exact artifact URL, byte count and digest. For LeRobot inspect
`README.md` and `meta/info.json` or `config.json` at that revision. Do not
infer control units from vector width. The report uses SHA-256 of raw
file bytes for cards and schemas, and of the exact length-prefixed JSON
body, excluding the eight length bytes, for Safetensors headers.
Keep unverifiable training links out of compatibility profiles.
Use `python -m catalog check` and `python -m pytest -q tests/test_learning.py`
before submitting. The tests run offline.
