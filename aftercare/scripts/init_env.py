"""Create local secrets once; refuse to replace an existing environment."""

import base64
import os
import secrets

from client import ROOT


def main() -> None:
    destination = ROOT / ".env"
    template = (ROOT / ".env.example").read_text()
    lines = []
    for line in template.splitlines():
        if "=GENERATE_LOCALLY" in line:
            key = line.split("=", 1)[0]
            value = (
                base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
                if key == "ENCRYPTION_KEY_SECRET"
                else "Ac9!" + secrets.token_hex(24)
            )
            line = key + "=" + value
        lines.append(line)
    with destination.open(
        "x", opener=lambda path, flags: os.open(path, flags, 0o600)
    ) as handle:
        handle.write("\n".join(lines) + "\n")
    print("Created private .env; no existing file was replaced.")


if __name__ == "__main__":
    main()
