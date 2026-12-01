"""Create private comparison Agents with identical answer/search configuration."""

from client import ROOT, OnyxClient, save_json
from configure_scenario import STRICT_PROMPT


def main() -> None:
    client = OnyxClient()
    agents = client.request("GET", "/persona")
    result = {}
    for profile in ["off", "region", "policy"]:
        name = f"售后检索对照-{profile}"
        existing = next((row for row in agents if row["name"] == name), None)
        payload = {
            "name": name,
            "description": "检索策略对照；与售后助手使用相同模型、Prompt和上下文配置。",
            "document_set_ids": [],
            "tool_ids": [1],
            "is_public": False,
            "system_prompt": STRICT_PROMPT,
            "replace_base_system_prompt": True,
            "task_prompt": "",
            "datetime_aware": False,
        }
        agent = client.request(
            "POST" if existing is None else "PATCH",
            "/persona" if existing is None else f"/persona/{existing['id']}",
            payload,
        )
        result[profile] = agent
    save_json(ROOT / "config/recall-agents.json", result)
    print({profile: agent["id"] for profile, agent in result.items()})


if __name__ == "__main__":
    main()
