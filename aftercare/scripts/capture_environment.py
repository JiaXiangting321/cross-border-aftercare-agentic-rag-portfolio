"""Read host resources and project ports without listing unrelated processes."""

import platform
import shutil
import socket
import subprocess
from pathlib import Path

from client import ROOT, save_json


def main() -> None:
    gpu = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=index,uuid,name,memory.total,driver_version",
            "--format=csv",
        ],
        text=True,
    )
    (ROOT / "artifacts/environment/gpu-inventory.csv").write_text(gpu)
    disk = shutil.disk_usage(ROOT)
    ports = {}
    for port in [13820, 11445]:
        with socket.socket() as connection:
            connection.settimeout(2)
            ports[str(port)] = connection.connect_ex(("127.0.0.1", port)) == 0
    save_json(
        ROOT / "artifacts/environment/host.json",
        {
            "platform": platform.platform(),
            "os_release": Path("/etc/os-release").read_text(),
            "memory": Path("/proc/meminfo").read_text().splitlines()[:3],
            "disk_bytes": {"total": disk.total, "used": disk.used, "free": disk.free},
            "gpu_visible_count": len(gpu.strip().splitlines()) - 1,
            "gpu_used_count": 1,
            "project_ports_open_on_loopback": ports,
            "docker_version": subprocess.check_output(
                ["docker", "--version"], text=True
            ).strip(),
            "network_evidence": "Official Git clone, pinned image/model downloads and Hugging Face model execution logs are retained separately.",
        },
    )
    print("Host resource record saved without unrelated process details.")


if __name__ == "__main__":
    main()
