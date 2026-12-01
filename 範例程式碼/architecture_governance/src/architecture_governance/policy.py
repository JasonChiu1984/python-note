from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
from typing import Any


class GovernanceError(ValueError):
    """Raised when architecture governance rules are violated."""


@dataclass(frozen=True)
class DeprecationEntry:
    component: str
    replacement: str
    sunset_date: str


@dataclass(frozen=True)
class GovernancePolicy:
    module_ownership: dict[str, str]
    import_rules: dict[str, list[str]]
    module_dependencies: dict[str, list[str]]
    deprecations: list[DeprecationEntry]


# Teaching sample: a virtual module graph (module -> modules it imports).
# A real project would build this graph by scanning the source tree.
DEFAULT_MODULE_DEPENDENCIES = {
    "domain": [],
    "application": ["domain"],
    "adapters": ["application", "domain"],
    "interfaces": ["application", "domain"],
    "legacy_gateway": ["application"],
}

ADR_REQUIRED_FIELDS = ("context", "decision", "tradeoff", "replacement_trigger")


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise GovernanceError(f"Missing governance file: {path.name}") from exc
    except json.JSONDecodeError as exc:
        raise GovernanceError(f"Invalid JSON in {path.name}: line {exc.lineno}") from exc


def _parse_adr_blocks(path: Path) -> list[dict[str, str]]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise GovernanceError(f"Missing governance file: {path.name}") from exc
    blocks: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("## ADR-"):
            if current:
                blocks.append(current)
            current = {"title": line[3:].strip()}
        elif current and line.startswith("- ") and ":" in line:
            key, value = line[2:].split(":", 1)
            current[key.strip()] = value.strip()
    if current:
        blocks.append(current)
    return blocks


def _load_deprecations(path: Path) -> list[DeprecationEntry]:
    raw = _load_json(path)
    if not isinstance(raw, list):
        raise GovernanceError(f"{path.name} must be a JSON list")
    entries: list[DeprecationEntry] = []
    for item in raw:
        if not isinstance(item, dict):
            raise GovernanceError(f"{path.name} entries must be JSON objects")
        entries.append(
            DeprecationEntry(
                component=str(item.get("component", "")),
                replacement=str(item.get("replacement", "")),
                sunset_date=str(item.get("sunset_date", "")),
            )
        )
    return entries


def load_policy(base_dir: Path) -> GovernancePolicy:
    return GovernancePolicy(
        module_ownership=_load_json(base_dir / "module_ownership.json"),
        import_rules=_load_json(base_dir / "import_rules.json"),
        module_dependencies=DEFAULT_MODULE_DEPENDENCIES,
        deprecations=_load_deprecations(base_dir / "deprecations.json"),
    )


def _validate_adr(blocks: list[dict[str, str]]) -> list[str]:
    if not blocks:
        return ["No ADR blocks found in architecture_decisions.md"]
    issues: list[str] = []
    for block in blocks:
        # A field written as "- tradeoff:" with nothing after it is still missing.
        missing = [name for name in ADR_REQUIRED_FIELDS if not block.get(name)]
        if missing:
            issues.append(f"{block['title']} missing fields: {', '.join(missing)}")
    return issues


def _validate_ownership(policy: GovernancePolicy) -> list[str]:
    issues: list[str] = []
    for module in policy.module_dependencies:
        owner = policy.module_ownership.get(module)
        if not isinstance(owner, str) or not owner.strip():
            issues.append(f"Ownership missing for module: {module}")
    for module in sorted(set(policy.module_ownership) - set(policy.module_dependencies)):
        issues.append(f"Ownership lists unknown module: {module}")
    return issues


def _find_rule_cycle(rules: dict[str, list[str]]) -> list[str] | None:
    """Return one cycle allowed by the import rules, e.g. [a, b, a]."""
    state: dict[str, str] = {}

    def visit(module: str, path: list[str]) -> list[str] | None:
        state[module] = "visiting"
        for target in sorted(rules.get(module, [])):
            if target == module:
                continue
            if state.get(target) == "visiting":
                return path[path.index(target):] + [target]
            if target not in state:
                found = visit(target, path + [target])
                if found:
                    return found
        state[module] = "done"
        return None

    for module in sorted(rules):
        if module not in state:
            found = visit(module, [module])
            if found:
                return found
    return None


def _validate_import_rules(policy: GovernancePolicy) -> list[str]:
    issues: list[str] = []
    known = set(policy.module_dependencies)
    for module in sorted(set(policy.import_rules) - known):
        issues.append(f"Import rule for unknown module: {module}")
    for module, allowed_list in policy.import_rules.items():
        unknown_targets = sorted(set(allowed_list) - known)
        if unknown_targets:
            issues.append(f"Import rule {module} allows unknown modules: {', '.join(unknown_targets)}")
    for module, deps in policy.module_dependencies.items():
        if module not in policy.import_rules:
            # No rule is not the same as "may import nothing": make it explicit.
            issues.append(f"Import rule missing for module: {module}")
            continue
        allowed = set(policy.import_rules[module])
        disallowed = sorted(dep for dep in deps if dep not in allowed)
        if disallowed:
            issues.append(
                f"Module {module} imports disallowed dependencies: {', '.join(disallowed)}"
            )
    cycle = _find_rule_cycle(policy.import_rules)
    if cycle:
        issues.append(f"Import rules allow a cycle: {' -> '.join(cycle)}")
    return issues


def _validate_deprecations(policy: GovernancePolicy, as_of: date) -> tuple[list[str], list[dict[str, Any]]]:
    issues: list[str] = []
    rows: list[dict[str, Any]] = []
    for entry in policy.deprecations:
        if not entry.replacement:
            issues.append(f"Deprecation {entry.component} missing replacement")
        if not entry.sunset_date:
            issues.append(f"Deprecation {entry.component} missing sunset_date")
            continue
        try:
            sunset = date.fromisoformat(entry.sunset_date)
        except ValueError:
            issues.append(f"Deprecation {entry.component} has invalid sunset_date: {entry.sunset_date}")
            continue
        module = entry.component.split(".", 1)[0]
        still_present = module in policy.module_dependencies
        days_left = (sunset - as_of).days
        if days_left < 0 and still_present:
            # Past the sunset date but the module is still in the graph: the
            # retirement plan has silently slipped.
            issues.append(
                f"Deprecation {entry.component} is past sunset_date {entry.sunset_date} "
                f"by {-days_left} days and {module} is still present"
            )
        rows.append(
            {
                "component": entry.component,
                "replacement": entry.replacement,
                "sunset_date": entry.sunset_date,
                "days_left": days_left,
                "still_present": still_present,
            }
        )
    return issues, rows


def evaluate_governance(base_dir: Path, *, as_of: date | None = None) -> dict[str, Any]:
    as_of = as_of or date.today()
    policy = load_policy(base_dir)
    adr_blocks = _parse_adr_blocks(base_dir / "architecture_decisions.md")
    issues: list[str] = []
    issues.extend(_validate_adr(adr_blocks))
    issues.extend(_validate_ownership(policy))
    issues.extend(_validate_import_rules(policy))
    deprecation_issues, deprecation_rows = _validate_deprecations(policy, as_of)
    issues.extend(deprecation_issues)
    if issues:
        raise GovernanceError("; ".join(issues))
    return {
        "as_of": as_of.isoformat(),
        "ownership": policy.module_ownership,
        "import_rules": policy.import_rules,
        "deprecations": deprecation_rows,
        "evidence": {
            "adr_count": len(adr_blocks),
            "governance_passed": True,
            "smoke_command": "PYTHONPATH=src python3 scripts/run_architecture_governance_smoke.py",
        },
    }


def render_report(base_dir: Path, output_path: Path, *, as_of: date | None = None) -> Path:
    report = evaluate_governance(base_dir, as_of=as_of)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return output_path
