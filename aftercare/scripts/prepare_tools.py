"""Install project-local pinned tools, with verified release archive hashes."""

import hashlib
import tarfile
import urllib.request

from client import ROOT

TOOLS = [
    (
        "https://github.com/docker/compose/releases/download/v5.8.0/docker-compose-linux-x86_64",
        "b8840f5008c447f41fce0a57ae3adeab42c89b1eb6e6012524bcabbfb4ffbaf6",
        "bin/docker-compose",
    ),
    (
        "https://github.com/ollama/ollama/releases/download/v0.6.8/ollama-linux-amd64.tgz",
        "9f9ff52b8297d6e40904f22bac09eac587a05111762bf278359621fbdb53dbb9",
        "ollama-linux-amd64.tgz",
    ),
]


def main() -> None:
    runtime = ROOT / "runtime"
    for url, expected, relative in TOOLS:
        destination = runtime / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            urllib.request.urlretrieve(url, destination)  # noqa: S310 - fixed official HTTPS URLs.
        digest = hashlib.file_digest(destination.open("rb"), "sha256").hexdigest()
        if digest != expected:
            raise ValueError(f"Tool checksum mismatch: {relative}")
        if destination.suffix == ".tgz":
            target = runtime / "ollama"
            target.mkdir(exist_ok=True)
            if not (target / "bin/ollama").exists():
                with tarfile.open(destination) as archive:
                    archive.extractall(target, filter="data")
        else:
            destination.chmod(0o755)
        print(relative, "verified")


if __name__ == "__main__":
    main()
