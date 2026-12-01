"""Configure the native default chat through its existing admin endpoint."""

from client import ROOT, OnyxClient, save_json
from configure_scenario import STRICT_PROMPT


def main() -> None:
    client = OnyxClient()
    response = client.request(
        "PATCH",
        "/admin/default-assistant",
        {"tool_ids": [1], "system_prompt": STRICT_PROMPT},
    )
    save_json(ROOT / "artifacts/configuration/default-agent.json", response)
    print("Default chat configured with internal search and the evidence prompt.")


if __name__ == "__main__":
    main()
