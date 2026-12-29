"""Probe a checked catalog entry, with optional access to a single Parquet shard."""
import argparse
import json
from pathlib import Path

from catalog.registry import load

from .probe import MAX_BYTES, header, inference, sample, trajectory, verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resource")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, help="Local ONNX or Parquet file from this card")
    source.add_argument("--sample", action="store_true",
                        help="Fetch the pinned first Parquet shard into memory (up to 5 MiB)")
    source.add_argument("--header", action="store_true",
                        help="Read the first 256 KiB of a pinned Safetensors file")
    args = parser.parse_args()
    card = load().get(args.resource)
    if not card or card.get("collection") != "learning":
        parser.error("Select an entry from the learning collection")
    if args.header:
        path = Path(__file__).with_name("report.json")
        record = json.loads(path.read_text(encoding="utf-8"))["records"][args.resource]
        if "header_sha256" not in record:
            parser.error("Select a model with a Safetensors header record")
        result = header(card["external_artifacts"][0], record["header_sha256"])
        print(json.dumps(dict(id=args.resource, **result)))
        return
    if card["verification"] != "loaded":
        parser.error("Select a loaded entry in the learning collection")
    is_data = card["kind"] == "dataset"
    item, = card["external_artifacts" if is_data else "artifacts"]
    if item["bytes"] > MAX_BYTES:
        parser.error("Expected a single file up to 5 MiB")
    if args.sample:
        if not is_data:
            parser.error("Only Parquet supports --sample. Use catalog fetch for ONNX.")
        data = sample(item)
    else:
        with args.file.open("rb") as f:
            data = verified(f.read(item["bytes"] + 1), item)
    result = trajectory(data) if is_data else inference(data)
    print(json.dumps(dict(id=args.resource, bytes=item["bytes"], sha256=item["sha256"], **result)))


if __name__ == "__main__":
    main()
