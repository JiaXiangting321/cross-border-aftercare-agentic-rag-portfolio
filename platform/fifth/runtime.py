"""Read-only V5 skill runtime with durable per-run checkpoints (Linux)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Callable
import fcntl
import json
import os

from windows_policy import label

ARMS = {"A": (False, False), "B": (False, True), "C": (True, False),
        "D": (True, True), "E": (True, True)}
ROLES = ("付款", "签收", "申请", "故障", "查询发起", "核对")


def digest(value: object) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()


def replace(path: Path, value: object) -> None:
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
        temp = Path(f.name)
    try:
        temp.replace(path)
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        temp.unlink(missing_ok=True)


@dataclass(frozen=True)
class TaskSpec:
    question: str
    arm: str
    model: str
    corpus: str
    runtime: str
    experience: str | None
    context: str
    skills: tuple[tuple[str, str], ...]
    tools: tuple[str, ...]
    model_budget: int
    search_budget: int
    facts: tuple[tuple[str, str], ...] = ()
    conflicting_fields: tuple[str, ...] = ()
    missing_fields: tuple[str, ...] = ()
    goal: str = "Explain applicable policies with verifiable evidence"
    constraints: tuple[str, ...] = ("read_only", "human_review")
    evidence: tuple[str, ...] = ("document", "start", "end", "sha256")
    acceptance: tuple[str, ...] = ("preserve_policy_scope", "cite_source_or_review")


@dataclass(frozen=True)
class Skill:
    name: str
    version: str
    needs: tuple[str, ...]
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    apply: Callable
    tools: tuple[str, ...] = ()
    uses_model: bool = False
    parallel_read: bool = False
    retries: int = 0
    fallback: str = "review"
    applicable: str = "dependencies_complete"
    acceptance: str = "exact_output_keys_and_json_values"


class Registry:
    def __init__(self, skills: list[Skill]):
        self.skills = {s.name: s for s in skills}
        if len(self.skills) != len(skills):
            raise ValueError("duplicate skill")
        for skill in skills:
            if (skill.name in skill.needs or set(skill.needs) - self.skills.keys()
                    or len(set(skill.outputs)) != len(skill.outputs)
                    or skill.retries not in (0, 1)
                    or skill.parallel_read and skill.uses_model):
                raise ValueError("invalid skill manifest")
        list(self.waves(set()))

    def waves(self, completed: set[str]):
        pending = self.skills.keys() - completed
        while pending:
            ready = sorted(n for n in pending if set(self.skills[n].needs) <= completed)
            if not ready:
                raise ValueError("skill graph cycle")
            yield ready
            completed = completed | set(ready)
            pending -= set(ready)

    def versions(self):
        return tuple(sorted((s.name, s.version) for s in self.skills.values()))

    def bindings(self):
        return [{k: v for k, v in asdict(s).items() if k != "apply"}
                for s in self.skills.values()]


def spec_for(question, arm, model, docs, registry, experience=None, context="dynamic"):
    if (not isinstance(question, str) or not question.strip() or len(question) > 1500
            or arm not in ARMS or context not in ("dynamic", "full")):
        raise ValueError("invalid task")
    if bool(experience) != (arm == "E"):
        raise ValueError("E requires an approved experience version")
    facts, conflicts = validated_facts(question)
    execution_sources = (Path(__file__), Path(__file__).with_name("reader.py"))
    runtime_digest = digest({p.name: sha256(p.read_bytes()).hexdigest() for p in execution_sources})
    return TaskSpec(question, arm, model, digest(docs), runtime_digest, experience, context,
                    registry.versions(), ("search", "dates"), 1 + int(ARMS[arm][0]),
                    1 + int(ARMS[arm][0]), tuple(sorted(facts.items())), tuple(conflicts))


def validated_facts(question):
    values, conflicts = {}, []
    for role in ROLES:
        try:
            value = label(question, role)
        except ValueError:
            conflicts.append(role)
            continue
        if isinstance(value, date):
            values[role] = value.isoformat()
    return values, conflicts


def execute(spec, registry, folder):
    """Only completed skill outputs resume. Each dispatched model step spends a reservation."""
    folder.mkdir(parents=True, exist_ok=True)
    config = asdict(spec)
    key = digest(config)
    cp = folder / "checkpoint.json"
    with (folder / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = json.loads(cp.read_text()) if cp.exists() else {
            "spec": key, "done": {}, "trace": [], "model_reserved": 0,
            "search_reserved": 0, "status": "running",
        }
        if (state["spec"] != key or set(state["done"]) - registry.skills.keys()
                or registry.versions() != spec.skills):
            raise ValueError("checkpoint version mismatch")
        if not (folder / "task-spec.json").exists():
            replace(folder / "task-spec.json", config)
        if state["status"] in {"cancelled", "failed", "completed"}:
            return state
        for wave in registry.waves(set(state["done"])):
            for name in wave:
                if not set(registry.skills[name].tools) <= set(spec.tools):
                    raise ValueError("skill tool exceeds task permissions")
            if (folder / "cancel").exists():
                state["status"] = "cancelled"
                replace(cp, state)
                return state
            parallel = [name for name in wave if registry.skills[name].parallel_read]
            serial = [name for name in wave if name not in parallel]
            for batch in ([parallel] if parallel else []) + [[name] for name in serial]:
                reservations = (
                    sum(registry.skills[name].uses_model for name in batch),
                    sum("search" in registry.skills[name].tools for name in batch),
                )
                for field, amount, limit in zip(("model_reserved", "search_reserved"),
                                                reservations,
                                                (spec.model_budget, spec.search_budget)):
                    if state[field] + amount > limit:
                        state["status"] = "failed"
                        state["error"] = "execution_budget_exhausted"
                        replace(cp, state)
                        return state
                    state[field] += amount
                replace(cp, state)

                def dispatch(name):
                    sk = registry.skills[name]
                    context = {k: v for dep in sk.needs for k, v in state["done"][dep].items()}
                    if set(sk.inputs) - context.keys():
                        raise ValueError("missing skill input")
                    for attempt in range(sk.retries + 1):
                        try:
                            output = sk.apply({k: context[k] for k in sk.inputs})
                            if not isinstance(output, dict) or set(output) != set(sk.outputs):
                                raise ValueError("skill output contract")
                            digest(output)
                            return output, attempt + 1
                        except (TimeoutError, ConnectionError):
                            if attempt >= sk.retries:
                                raise

                try:
                    if len(batch) == 1:
                        results = [dispatch(batch[0])]
                    else:
                        with ThreadPoolExecutor(max_workers=min(4, len(batch))) as pool:
                            results = list(pool.map(dispatch, batch))
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    state.update(status="failed", error=type(exc).__name__, failed_skills=batch)
                    replace(cp, state)
                    return state
                if (folder / "cancel").exists():
                    state["status"] = "cancelled"
                    replace(cp, state)
                    return state
                for name, (output, attempts) in zip(batch, results):
                    state["done"][name] = output
                    state["trace"].append({"skill": name, "version": registry.skills[name].version,
                                           "attempts": attempts, "output": digest(output)})
                replace(cp, state)
        state["status"] = "completed"
        replace(cp, state)
        return state
