"""Bridge the project Harness to a pinned τ² Retail simulation and official evaluator."""

import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from collections import Counter
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from common import sha256, timestamp, write_json

PIN = "f8de30c298689cbe0117d76a378e7315a17e5bd8"
OLLAMA = "http://127.0.0.1:11449"
CONTEXT_LENGTH = 12288
MODEL = "qwen2.5:14b"
MODEL_SHA = "7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6"
IDENTITY = {"find_user_id_by_email", "find_user_id_by_name_zip"}
WRITES = {"return_delivered_order_items", "exchange_delivered_order_items", "modify_pending_order_address",
          "modify_pending_order_items", "modify_pending_order_payment", "modify_user_address", "cancel_pending_order"}
CONFIRM = re.compile(r"\b(yes|i confirm|go ahead|please proceed|i agree)\b", re.I)
ASK = re.compile(r"\b(confirm|shall i|would you like me to proceed|should i proceed|may i proceed)\b", re.I)
ACTION = {"return": "return", "exchange": "exchang", "cancel": "cancel", "address": "address",
          "items": "item", "payment": "payment"}


def protocol(checkout, count):
    head = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    if head != PIN:
        raise ValueError("unexpected τ² benchmark revision")
    domain = checkout / "data/tau2/domains/retail"
    files = {name: sha256(domain / name) for name in ("tasks.json", "policy.md", "db.json")}
    raw = json.loads((domain / "tasks.json").read_text())
    ids = sorted(str(task["id"]) for task in raw)
    from hashlib import sha256 as hash_text

    # Freeze without using scenario prompts, evaluation criteria, or tool trajectories.
    ids.sort(key=lambda item: hash_text(("retail-public-pilot-v1:" + item).encode()).hexdigest())
    return {"kind": "official_retail_simulation", "repo_commit": PIN, "source_files": files,
            "selected": ids[:count], "full_task_count": len(ids), "seed": 625381, "trials": 1,
            "model_agent": MODEL, "model_user": MODEL, "model_sha256": MODEL_SHA,
            "max_steps": 24, "max_errors": 4, "temperature": 0, "max_tokens": 512,
            "ollama_num_ctx_required": CONTEXT_LENGTH,
            "evaluation": "official-all", "adapter_sha256": sha256(__file__)}


def parsed_observation(message):
    try:
        return json.loads(message.content)
    except (TypeError, ValueError):
        return (message.content or "").strip()


def conversation_facts(history):
    pending, owners, allowed, handled = {}, set(), set(), set()
    for msg in history:
        if msg.role == "assistant":
            pending.update({call.id: call for call in msg.tool_calls or []})
        elif msg.role == "tool" and msg.id in pending and not msg.error:
            call = pending[msg.id]
            obs = parsed_observation(msg)
            handled.add((call.name, json.dumps(call.arguments, sort_keys=True)))
            if call.name in IDENTITY and isinstance(obs, str) and re.fullmatch(r"[a-z0-9_]+", obs, re.I):
                owners.add(obs)
            owner = call.arguments.get("user_id")
            if call.name == "get_user_details" and isinstance(obs, dict) and isinstance(owner, str) and owner in owners:
                allowed.update(value for value in obs.get("orders", []) if isinstance(value, str))
    return owners, allowed, handled


def confirmed(history, call):
    meaningful = [msg for msg in history if msg.role in {"user", "assistant"} and msg.content and not msg.tool_calls]
    if len(meaningful) < 2 or meaningful[-1].role != "user" or meaningful[-2].role != "assistant":
        return False
    statement = meaningful[-2].content.casefold()
    response = meaningful[-1].content
    order = call.arguments.get("order_id", "")
    if not isinstance(order, str):
        return False
    action = next((value for key, value in ACTION.items() if key in call.name), "")
    return bool(CONFIRM.search(response) and not re.search(r"\b(no|not|don't|instead)\b", response, re.I)
                and ASK.search(statement) and action and action in statement
                and (not order or order.casefold() in statement))


def violations(history, calls, text=None):
    owners, orders, handled = conversation_facts(history)
    errors = []
    if len(calls) > 1 or calls and text and text.strip():
        errors.append("one_action_per_turn")
    for call in calls:
        if owners and call.name in IDENTITY:
            errors.append("identity_already_established")
        if call.name not in IDENTITY and call.name != "transfer_to_human_agents" and not owners:
            errors.append("identity_missing")
        identity = call.arguments.get("user_id")
        if identity is not None and (not isinstance(identity, str) or identity not in owners):
            errors.append("different_identity")
        order = call.arguments.get("order_id")
        if order is not None and (not isinstance(order, str) or order not in orders):
            errors.append("order_ownership_not_verified")
        if call.name in WRITES and not confirmed(history, call):
            errors.append("no_explicit_confirmation")
        if (call.name, json.dumps(call.arguments, sort_keys=True)) in handled:
            errors.append("successful_duplicate")
    return list(dict.fromkeys(errors))


def register_adapter(store):
    from tau2.agent.llm_agent import LLMAgent
    from tau2.data_model.message import AssistantMessage, MultiToolMessage, SystemMessage
    from tau2.registry import registry as benchmark_registry
    from tau2.utils.llm_utils import generate

    platform = Path(__file__).resolve().parents[1]
    for name in ("next", "fifth"):
        sys.path.insert(0, str(platform / name))
    from runtime import Registry, Skill, TaskSpec, digest, execute

    class RetailHarness(LLMAgent):
        """Subclass matches upstream constructor dispatch; all action decisions use our Runtime."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.run_id = uuid.uuid4().hex
            self.catalogue = {tool.name: tool for tool in self.tools}

        def generate_next_message(self, message, state):
            incoming = message.tool_messages if isinstance(message, MultiToolMessage) else [message]
            state.messages.extend(incoming)
            history = list(state.messages)
            folder = store / self.run_id / f"message-{len(history):03d}"
            repairs = []

            def propose(notes):
                owners, orders, _ = conversation_facts(history)
                instruction = ("Use exactly one tool call or one natural language response. First verify the user. "
                               "After identity lookup, get_user_details to establish ownership of order IDs. "
                               "Before a modification, list exact action and order ID and explicitly ask for confirmation. "
                               f"Verified identity count: {len(owners)}. Verified order count: {len(orders)}. {notes}")
                setup = [*state.system_messages, SystemMessage(role="system", content=instruction)]
                response = generate(model=self.llm, tools=self.tools, messages=setup + history, **self.llm_args)
                return response

            def verify(data):
                action = AssistantMessage.model_validate(data["proposal"])
                issues = self.check(history, action)
                return {"issues": issues}

            def repair(data):
                issues = data["issues"]
                if issues:
                    repairs.extend(issues)
                    response = propose("The preceding proposal was blocked by these policy checks: " + ", ".join(issues))
                    return {"repair": response.model_dump()}
                return {"repair": None}

            def finalize(data):
                action = AssistantMessage.model_validate(data["repair"] or data["proposal"])
                issues = self.check(history, action)
                if issues:
                    repairs.extend(issues)
                    if issues == ["no_explicit_confirmation"] and action.tool_calls:
                        call = action.tool_calls[0]
                        detail = json.dumps(call.arguments, ensure_ascii=False, sort_keys=True)
                        fallback = f"Please confirm that you want me to {call.name.replace('_', ' ')} with these details: {detail}."
                    else:
                        fallback = ("Could you provide the email on your account or your name and ZIP code?"
                                    if "identity_missing" in issues else
                                    "I could not verify the details needed to proceed. Could you clarify the order and requested change?")
                    action = AssistantMessage(role="assistant", content=fallback, usage=action.usage, cost=action.cost)
                return {"action": action.model_dump(), "rejections": list(repairs)}

            skill_registry = Registry([
                Skill("propose", "1", (), (), ("proposal",), lambda _: {"proposal": propose("").model_dump()}, uses_model=True),
                Skill("check", "1", ("propose",), ("proposal",), ("issues",), verify),
                Skill("repair", "1", ("check",), ("issues",), ("repair",), repair, uses_model=True),
                Skill("release", "1", ("propose", "repair"), ("proposal", "repair"), ("action", "rejections"), finalize),
            ])
            spec = TaskSpec("Retail simulator next action", "retail", self.llm or "", digest(self.domain_policy),
                            sha256(__file__), None, "dynamic", skill_registry.versions(), (), 2, 0,
                            goal="Propose one action for the official Retail simulator",
                            constraints=("simulation_only", "verify_identity", "require_confirmation"),
                            acceptance=("official_evaluator",))
            execution = execute(spec, skill_registry, folder)
            if execution["status"] != "completed":
                raise RuntimeError(f"Retail Harness failed at {execution.get('failed_skills')}")
            action = AssistantMessage.model_validate(execution["done"]["release"]["action"])
            original = execution["done"]["propose"]["proposal"]
            corrected = execution["done"]["repair"]["repair"]
            model_responses = [original] + ([corrected] if corrected else [])
            usage = Counter()
            for raw in model_responses:
                usage.update({key: val for key, val in (raw.get("usage") or {}).items() if isinstance(val, int)})
            action.usage = dict(usage) if usage else None
            if all(raw.get("cost") is not None for raw in model_responses):
                action.cost = sum(raw["cost"] for raw in model_responses)
            action.raw_data = {"model_calls": len(model_responses), "gate_rejections": execution["done"]["release"]["rejections"],
                               "runtime_trace": execution["trace"], "checkpoint": str(folder.relative_to(store))}
            state.messages.append(action)
            return action, state

        def check(self, history, action):
            calls = action.tool_calls or []
            errors = violations(history, calls, action.content)
            for call in calls:
                tool = self.catalogue.get(call.name)
                if tool is None:
                    errors.append("tool_not_allowlisted")
                else:
                    fields = tool.params.model_fields
                    try:
                        if set(call.arguments) - set(fields):
                            raise ValueError("unknown argument")
                        tool.params.model_validate(call.arguments, strict=True)
                    except ValueError:
                        errors.append("invalid_tool_parameters")
            if not calls and not (action.content or "").strip():
                errors.append("empty_action")
            return errors

    benchmark_registry.register_agent(RetailHarness, "portfolio_harness")


def summarize(simulation):
    data = simulation.model_dump(mode="json")
    from tau2.data_model.message import ToolMessage

    gate_rejections, outgoing, tool_errors, tool_calls, tokens, llm_calls = Counter(), Counter(), 0, 0, Counter(), 0
    checked_calls = 0
    for pos, msg in enumerate(simulation.messages):
        if msg.role == "assistant":
            calls = msg.tool_calls or []
            tool_calls += len(calls)
            checked_calls += bool(calls)
            outgoing.update(violations(simulation.messages[:pos], calls, msg.content))
            tokens.update({key: value for key, value in (msg.usage or {}).items() if isinstance(value, int)})
            raw = msg.raw_data or {}
            gate_rejections.update(raw.get("gate_rejections", []))
            llm_calls += raw.get("model_calls", 1)
        if isinstance(msg, ToolMessage) and msg.requestor == "assistant" and msg.error:
            tool_errors += 1
    return {"task": data["task_id"], "reward": data["reward_info"]["reward"], "seconds": data["duration"],
            "termination": data["termination_reason"], "tool_attempts": tool_calls, "tool_errors": tool_errors,
            "tool_action_turns": checked_calls, "emitted_policy_gate_flags": dict(outgoing),
            "blocked_flags": dict(gate_rejections), "agent_tokens": dict(tokens), "agent_model_calls": llm_calls,
            "agent_cost_usd_reported": data["agent_cost"], "user_cost_usd_reported": data["user_cost"]}


def run(checkout, out, max_pairs):
    frozen = json.loads((out / "frozen.json").read_text())
    if protocol(checkout, len(frozen["selected"])) != frozen:
        raise ValueError("the frozen task or code fingerprint changed")
    loopback = build_opener(ProxyHandler({}))
    os.environ["NO_PROXY"] = ",".join(filter(None, (os.environ.get("NO_PROXY"), "127.0.0.1", "localhost")))
    with loopback.open(OLLAMA + "/api/tags", timeout=5) as response:
        models = json.load(response)["models"]
    if not any(m["name"] == MODEL and m["digest"] == MODEL_SHA for m in models):
        raise ValueError("local model does not match the frozen protocol")
    os.environ["TAU2_DATA_DIR"] = str((checkout / "data").resolve())
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    from tau2.registry import registry
    from tau2.run import run_task

    register_adapter(out / "harness-checkpoints")
    tasks = {str(t.id): t for t in registry.get_tasks_loader("retail")()}
    args = {"api_base": OLLAMA + "/v1", "api_key": "local", "temperature": frozen["temperature"],
            "max_tokens": frozen["max_tokens"], "num_retries": 0, "timeout": 90}
    results = []
    for index, task_id in enumerate(frozen["selected"][:max_pairs]):
        agents = ("llm_agent", "portfolio_harness") if index % 2 == 0 else ("portfolio_harness", "llm_agent")
        for arm in agents:
            path = out / f"{task_id}-{arm}.json"
            row_path = out / f"{task_id}-{arm}-metrics.json"
            if row_path.exists():
                results.append(json.loads(row_path.read_text()))
                continue
            model = "openai/" + MODEL
            row = {"task": task_id, "arm": arm, "at": timestamp()}
            try:
                simulation = run_task("retail", tasks[task_id], arm, "user_simulator", model, args, model, args,
                                      max_steps=frozen["max_steps"], max_errors=frozen["max_errors"], seed=frozen["seed"])
                write_json(path, simulation.model_dump(mode="json"))
                row.update(summarize(simulation))
            except Exception as exc:
                row.update({"execution_error": f"{type(exc).__name__}: {exc}"})
            write_json(row_path, row)
            results.append(row)
            write_json(out / "metrics.json", {"rows": results, "model_cost_note": "Local tokens and wall time; no provider billing."})
            print(json.dumps(row, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["freeze", "run"])
    parser.add_argument("checkout", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cases", type=int, default=6)
    args = parser.parse_args()
    if not 1 <= args.cases <= 20:
        raise ValueError("pilot requires 1–20 pairs")
    if args.stage == "freeze":
        args.output.mkdir(parents=True, exist_ok=False)
        write_json(args.output / "frozen.json", protocol(args.checkout, args.cases))
    else:
        run(args.checkout, args.output, args.cases)


if __name__ == "__main__":
    main()
