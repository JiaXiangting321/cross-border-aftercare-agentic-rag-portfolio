"""Record image IDs and file hashes without exporting secret environment values."""

import hashlib
import json
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

from client import ROOT, save_json


def main() -> None:
    docker = ["docker", "--host", f"unix://{ROOT}/runtime/run/docker.sock"]
    output = subprocess.check_output(
        ["bash", str(ROOT / "scripts/compose.sh"), "ps", "--format", "json"], text=True
    )
    containers = [
        json.loads(line) for line in output.splitlines() if line.startswith("{")
    ]
    images = []
    for container in containers:
        name = container["Image"]
        info = json.loads(
            subprocess.check_output([*docker, "image", "inspect", name], text=True)
        )[0]
        images.append(
            {
                "service": container["Service"],
                "image": name,
                "image_id": info["Id"],
                "repo_digests": info["RepoDigests"],
            }
        )
    api = json.loads(
        subprocess.check_output(
            [*docker, "inspect", "aftercare-api_server-1"], text=True
        )
    )[0]
    strategy_environment = {
        key: value
        for entry in api["Config"]["Env"]
        for key, value in [entry.split("=", 1)]
        if key
        in {
            "AFTERCARE_REQUIRE_SEARCH_PERSONA_IDS",
            "AFTERCARE_REGION_RANK_PERSONA_IDS",
            "AFTERCARE_POLICY_RANK_PERSONA_IDS",
        }
    }
    files = [
        ROOT / "compose.local.yml",
        ROOT / "compose.product.yml",
        ROOT / "Dockerfile.backend",
        ROOT / "Dockerfile.model",
        ROOT / "scripts/configure_scenario.py",
    ]
    save_json(
        ROOT / "config/runtime-lock.json",
        {
            "captured_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
            "upstream_commit": "3835aa4294198de48d318536081ea09fbde7aea6",
            "images": images,
            "file_sha256": {
                str(path.relative_to(ROOT)): hashlib.sha256(
                    path.read_bytes()
                ).hexdigest()
                for path in files
            },
            "search_strategy_environment": strategy_environment,
            "gpu_count_used": 1,
            "gpu_uuid": "GPU-2be20cb2-e766-f1f6-f2ca-cfdbe8e32df6",
        },
    )
    print(f"Recorded {len(images)} service image IDs.")


if __name__ == "__main__":
    main()
