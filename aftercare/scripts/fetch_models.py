"""Download only frozen Ollama manifests and verify every content digest."""

import argparse
import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

from client import ROOT


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--judge", action="store_true")
    args = parser.parse_args()
    model_dir = ROOT / "runtime/models"
    for item in json.loads((ROOT / "config/model-lock.json").read_text()):
        if item["purpose"] != "answer" and not (
            args.judge and item["purpose"] == "judge"
        ):
            continue
        if item["registry"] != "https://registry.ollama.ai":
            raise ValueError("Only the official HTTPS model registry is allowed")
        source = ROOT / item["manifest_file"]
        if sha256(source) != item["manifest_sha256"]:
            raise ValueError("Frozen manifest hash mismatch")
        manifest = json.loads(source.read_text())
        name, tag = item["model"].split(":")
        for layer in [manifest["config"], *manifest["layers"]]:
            digest = layer["digest"]
            destination = model_dir / "blobs" / digest.replace(":", "-")
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                if sha256(destination) != digest.split(":")[1]:
                    raise ValueError(f"Existing blob is corrupt: {destination}")
                continue
            temporary = destination.with_suffix(".download")
            request = urllib.request.Request(  # noqa: S310 - registry fixed above.
                item["registry"] + f"/v2/library/{name}/blobs/{digest}"
            )
            with (
                urllib.request.urlopen(request, timeout=600) as response,  # noqa: S310
                temporary.open("wb") as target,
            ):
                shutil.copyfileobj(response, target, length=8 * 1024 * 1024)
            if sha256(temporary) != digest.split(":")[1]:
                raise ValueError(f"Downloaded digest mismatch: {digest}")
            temporary.rename(destination)
            print(name, digest, "verified", flush=True)
        target = model_dir / "manifests/registry.ollama.ai/library" / name / tag
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() != source.read_bytes():
            raise ValueError("Refusing to replace a different installed manifest")
        target.write_bytes(source.read_bytes())
        print(item["model"], "pinned manifest installed", flush=True)


if __name__ == "__main__":
    main()
