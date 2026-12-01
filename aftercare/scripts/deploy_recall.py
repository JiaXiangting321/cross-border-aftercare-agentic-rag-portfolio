"""Deploy only the selected profile after the paired holdout has completed."""

import json
import re
import subprocess

from client import ROOT, save_json


def replace_environment(text: str, key: str, value: str) -> str:
    pattern = rf"(?m)^(\s+- {key}=).*$"
    if not re.search(pattern, text):
        raise ValueError(f"Missing environment declaration: {key}")
    return re.sub(pattern, lambda match: match.group(1) + value, text)


def main() -> None:
    selection = json.loads((ROOT / "config/recall-selection.json").read_text())
    summaries = {}
    for run in ["recall-holdout-v2-off-test", "recall-holdout-v2-final-test"]:
        summary = json.loads(
            (ROOT / f"artifacts/evaluation/{run}/summary.json").read_text()
        )
        summaries[run] = summary
        if summary["sample_count"] != 60:
            raise ValueError("Paired holdout has not completed")
    baseline = summaries["recall-holdout-v2-off-test"]
    final = summaries["recall-holdout-v2-final-test"]
    checks = {
        "recall_target": final["recall_at_5"] >= 0.8,
        "correctness": final["correctness_mean_0_to_2"]
        >= baseline["correctness_mean_0_to_2"] - 0.10,
        "citation_support": final["citation_support_rate"]
        >= baseline["citation_support_rate"] - 0.05,
        "insufficient_handling": final["insufficient_handling_accuracy"]
        >= baseline["insufficient_handling_accuracy"],
        "request_failures": final["request_failure_rate"]
        <= baseline["request_failure_rate"],
    }
    enable_default = all(checks.values())
    save_json(
        ROOT / "artifacts/verification/recall-release-decision.json",
        {
            "checks": checks,
            "enable_default": enable_default,
            "selected_profile": selection["profile"],
            "selected_agent_id": selection["agent_id"],
            "basis": "Fixed paired-holdout acceptance gate; no ranking changes",
        },
    )
    agents = json.loads((ROOT / "config/recall-agents.json").read_text())
    region_ids = {agents["region"]["id"]}
    policy_ids = {agents["policy"]["id"]}
    if enable_default and selection["profile"] == "region":
        region_ids.update({0, 2})
    elif enable_default and selection["profile"] == "policy":
        policy_ids.update({0, 2})

    def ids(values: set[int]) -> str:
        return ",".join(str(value) for value in sorted(values))

    path = ROOT / "compose.product.yml"
    text = path.read_text().replace(
        "aftercare-backend:v5.1.3-final2", "aftercare-backend:v5.1.3-recall1"
    )
    text = replace_environment(
        text,
        "AFTERCARE_REQUIRE_SEARCH_PERSONA_IDS",
        ids({0, 2, *(agent["id"] for agent in agents.values())}),
    )
    text = replace_environment(
        text, "AFTERCARE_REGION_RANK_PERSONA_IDS", ids(region_ids)
    )
    text = replace_environment(
        text, "AFTERCARE_POLICY_RANK_PERSONA_IDS", ids(policy_ids)
    )
    path.write_text(text)
    for filename in ["build.sh", "finalize_deployment.sh"]:
        script = ROOT / "scripts" / filename
        script.write_text(
            script.read_text().replace(
                "aftercare-backend:v5.1.3-final2", "aftercare-backend:v5.1.3-recall1"
            )
        )
    compose = ["bash", str(ROOT / "scripts/compose.sh")]
    subprocess.run(
        [*compose, "up", "-d", "--no-deps", "api_server", "background", "mcp_server"],
        check=True,
    )
    subprocess.run([*compose, "restart", "nginx"], check=True)
    subprocess.run(
        [*compose, "up", "-d", "--wait", "--wait-timeout", "900"], check=True
    )
    subprocess.run(["python3", str(ROOT / "scripts/capture_runtime.py")], check=True)
    print("Selected profile", selection["profile"], "default enabled:", enable_default)


if __name__ == "__main__":
    main()
