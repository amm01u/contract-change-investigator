"""Restore the exact frozen selection file without overwriting an existing cohort."""
import gzip
import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def restore():
    path = ROOT / "config/nasa_fy2025_v1.json"
    packed = path.with_suffix(".json.gz")
    expected = json.loads((ROOT / "samples/real/manifest.json").read_text())["parent_cohort_sha256"]
    raw = gzip.decompress(packed.read_bytes())
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Compressed cohort failed verification")
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("Existing cohort differs. No files were changed.")
    else:
        with path.open("xb") as file:
            file.write(raw)
    print("Verified the original 200-contract cohort", expected)


if __name__ == "__main__":
    restore()
