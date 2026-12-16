#!/usr/bin/env python3
"""Routing index and curated third-party plugin list: validation and Doctor rows.

`routing/index.json` maps a kind of task to the skills and roles to load. Each
source publishes its own index; Crew's names only Crew and the packs folded into
its release. `routing/third-party.json` is a manifest of plugins Crew curates
(source, pinned version, harnesses, install locations, routing entries). Crew
never vendors a third-party plugin: this module only reads files. It installs
nothing and starts no process.

A name resolves only when a harness would load it under that name: a skill's
SKILL.md frontmatter must parse and carry the same `name` and a description, and
a role must render to `agents/<role>.md` with that `name` and to
`pi-agents/<role>.md` registering as `crew.<role>` (pi-subagents' package
identity). A third-party route applies on a harness only when the harness's
install location can hold everything the route loads; an agent route therefore
applies only where `locations.<harness>.agents` is declared.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import textwrap
from typing import Any

try:
    from .frontmatter import ScalarParseError, frontmatter_block, parse_simple_mapping
    from .role_contract import PI_PACKAGE_NAME, pi_role_identity
except ImportError:  # Direct script execution.
    from frontmatter import ScalarParseError, frontmatter_block, parse_simple_mapping
    from role_contract import PI_PACKAGE_NAME, pi_role_identity

INDEX_PATH = "routing/index.json"
THIRD_PARTY_PATH = "routing/third-party.json"
INDEX_SCHEMA = "crew-routing-index/1"
THIRD_PARTY_SCHEMA = "crew-third-party/1"
OWN_SOURCE = "crew"
KINDS = ("skill", "role", "agent")
HARNESSES = ("claude", "codex", "pi")
# Each rendered tree, and the package a harness prefixes to the role's name there.
ROLE_RENDERS = {"agents": None, "pi-agents": PI_PACKAGE_NAME}
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
# The parser hands back a block mapping as its source text, which a quoted or
# folded scalar can imitate; only this line form, at top level, opens a mapping.
METADATA_BLOCK = re.compile(r"^metadata:[ \t]*(?:#.*)?$", re.MULTILINE)
VERSION_SLOT = "{version}"


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _load(path: pathlib.Path) -> tuple[Any, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except FileNotFoundError:
        return None, f"{path.name} is missing"
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        return None, f"{path.name} is unreadable: {error}"


def read_document(path: pathlib.Path) -> tuple[dict[str, Any] | None, str, str | None]:
    """One read of a Markdown file: its frontmatter fields and source block, or why it has none."""
    if not path.is_file():
        return None, "", f"{path.name} is missing"
    try:
        block, error = frontmatter_block(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        return None, "", f"unreadable: {error}"
    if error:
        return None, "", error
    try:
        return parse_simple_mapping(block), block, None
    except ScalarParseError as error:
        return None, "", f"invalid YAML frontmatter: {error}"


def name_problem(fields: dict[str, Any], name: str, *, registers_as: str | None = None) -> str | None:
    """Why parsed frontmatter would not load as `name`, or None. `registers_as` checks pi's package identity instead."""
    if registers_as is not None:
        identity = pi_role_identity(fields)
        if identity != registers_as:
            return f"registers on pi as {identity!r}, not {registers_as!r}"
    elif fields.get("name") != name:
        return f"frontmatter name is {fields.get('name')!r}, not {name!r}"
    if not _text(fields.get("description")):
        return "frontmatter has no description"
    return None


def identity_problem(path: pathlib.Path, name: str, *, registers_as: str | None = None) -> str | None:
    """Why `path` would not load as `name`, or None when its frontmatter says it would."""
    fields, _, error = read_document(path)
    return error or name_problem(fields, name, registers_as=registers_as)


def _subdirectories(base: pathlib.Path, problems: list[str]) -> list[pathlib.Path]:
    try:
        return sorted(d for d in base.iterdir() if d.is_dir())
    except OSError as error:
        problems.append(f"{base} cannot be listed: {error}")
        return []


def crew_catalogue(root: pathlib.Path) -> tuple[dict[str, Any], list[str]]:
    """Every skill and role directory under `root`, each mapped to why it would not load (None when it would)."""
    if not (root / "skills").is_dir() or not (root / "roles").is_dir():
        return {"skills": {}, "roles": {}}, [f"{root} has no skills/ or roles/ directory"]
    problems: list[str] = []
    bases = {OWN_SOURCE: root / "skills"}
    if (root / "packs").is_dir():
        bases.update((pack.name, pack / "skills") for pack in _subdirectories(root / "packs", problems)
                     if (pack / "skills").is_dir())
    skills = {
        source: {d.name: identity_problem(d / "SKILL.md", d.name) for d in _subdirectories(base, problems)}
        for source, base in bases.items()
    }
    roles: dict[str, str | None] = {}
    for role in _subdirectories(root / "roles", problems):
        if role.name.startswith("_"):
            continue
        found = [
            f"{tree}/{role.name}.md: {problem}"
            for tree, package in ROLE_RENDERS.items()
            if (problem := identity_problem(root / tree / f"{role.name}.md", role.name,
                                            registers_as=f"{package}.{role.name}" if package else None))
        ]
        roles[role.name] = "; ".join(found) or None
    return {"skills": skills, "roles": roles}, problems


def _entry_shape(entries: Any, label: str) -> list[str]:
    if not isinstance(entries, list) or not entries:
        return [f"{label}: entries must be a non-empty list"]
    errors: list[str] = []
    seen: set[str] = set()
    for number, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or not _text(entry.get("task")):
            errors.append(f"{label} entry {number}: needs a `task` sentence")
            continue
        where = f"{label} ({entry['task']!r})"
        if entry["task"] in seen:
            errors.append(f"{where}: duplicate task")
        seen.add(entry["task"])
        load = entry.get("load")
        if not isinstance(load, list) or not load:
            errors.append(f"{where}: `load` must be a non-empty list")
            continue
        for item in load:
            if not isinstance(item, dict) or item.get("kind") not in KINDS or not _text(item.get("name")):
                errors.append(f"{where}: each load item needs a `kind` of {'/'.join(KINDS)} and a `name`")
            elif "source" in item and not _text(item["source"]):
                errors.append(f"{where}: a load item's `source` must be a pack or source name")
    return errors


def load_index(root: pathlib.Path) -> tuple[list[dict[str, Any]] | None, list[str]]:
    """Crew's index entries when every named skill and role loads; otherwise None and the problems."""
    data, error = _load(root / INDEX_PATH)
    if error:
        return None, [error]
    if not isinstance(data, dict) or data.get("schema") != INDEX_SCHEMA or data.get("source") != OWN_SOURCE:
        return None, [f"{INDEX_PATH}: schema must be {INDEX_SCHEMA} with source {OWN_SOURCE!r}"]
    entries = data.get("entries")
    errors = _entry_shape(entries, INDEX_PATH)
    if errors:
        return None, errors
    catalogue, errors = crew_catalogue(root)
    if errors:
        return None, errors
    for entry in entries:
        where = f"{INDEX_PATH} ({entry['task']!r})"
        for item in entry["load"]:
            kind, name = item["kind"], item["name"]
            if kind == "agent":
                errors.append(f"{where}: agent {name!r}: Crew's own agents are its roles; name the role instead")
                continue
            if kind == "role":
                known, label = catalogue["roles"], f"role {name!r}"
            else:
                source = item.get("source", OWN_SOURCE)
                known, label = catalogue["skills"].get(source, {}), f"skill {name!r} in source {source!r}"
            if name not in known:
                errors.append(f"{where}: {label} does not exist")
            elif known[name]:
                errors.append(f"{where}: {label} would not load: {known[name]}")
    return (None, errors) if errors else (entries, [])


def check_index(root: pathlib.Path) -> list[str]:
    return load_index(root)[1]


def route_harnesses(plugin: dict[str, Any], entry: dict[str, Any]) -> list[str]:
    """The harnesses a validated plugin's route applies on: those whose install location holds every kind it loads."""
    return [
        harness
        for harness in plugin["harnesses"]
        if all(item["kind"] == "skill" or "agents" in plugin["locations"][harness] for item in entry["load"])
    ]


def _names(value: Any) -> bool:
    return isinstance(value, list) and all(_text(name) for name in value) and len(set(value)) == len(value)


def _location(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and _text(value.get("skills"))
        and ("agents" not in value or _text(value["agents"]))
        and set(value) <= {"skills", "agents"}
    )


def _plugin_problems(plugin: Any, number: int) -> list[str]:
    if not isinstance(plugin, dict) or not _text(plugin.get("name")):
        return [f"{THIRD_PARTY_PATH} plugin {number}: needs a `name`"]
    where = f"{THIRD_PARTY_PATH} plugin {plugin['name']!r}"
    errors: list[str] = []
    if not isinstance(plugin.get("source"), str) or not plugin["source"].startswith("https://"):
        errors.append(f"{where}: `source` must be an https URL")
    if not isinstance(plugin.get("version"), str) or not SEMVER.match(plugin["version"]):
        errors.append(f"{where}: `version` must be an exact pinned X.Y.Z, never a range or `latest`")
    if "release" in plugin and (not isinstance(plugin["release"], str) or plugin["release"].count(VERSION_SLOT) != 1):
        errors.append(f"{where}: `release` must name the upstream tag with {VERSION_SLOT} once, so it follows the pin")
    if not isinstance(plugin.get("install"), dict) or not _text(plugin["install"].get("method")):
        errors.append(f"{where}: `install.method` must say how the machine's provisioning installs it")
    harnesses = plugin.get("harnesses")
    if not _names(harnesses) or not harnesses or any(h not in HARNESSES for h in harnesses):
        return errors + [f"{where}: `harnesses` must list some of {', '.join(HARNESSES)}, once each"]
    locations = plugin.get("locations")
    if not isinstance(locations, dict) or set(locations) != set(harnesses):
        errors.append(f"{where}: `locations` must hold exactly the declared harnesses")
    else:
        errors += [
            f"{where}: `locations.{h}` must name a `skills` directory and, optionally, an `agents` directory"
            for h in harnesses
            if not _location(locations[h])
        ]
    provides = plugin.get("provides")
    if (
        not isinstance(provides, dict)
        or not _names(provides.get("skills"))
        or not provides["skills"]
        or not _names(provides.get("agents", []))
    ):
        errors.append(f"{where}: `provides` must list skill names and, optionally, agent names")
    return errors


def load_third_party(root: pathlib.Path) -> tuple[list[dict[str, Any]] | None, list[str]]:
    """The curated plugins when the list is valid; otherwise None and the problems."""
    data, error = _load(root / THIRD_PARTY_PATH)
    if error:
        return None, [error]
    if not isinstance(data, dict) or data.get("schema") != THIRD_PARTY_SCHEMA:
        return None, [f"{THIRD_PARTY_PATH}: schema must be {THIRD_PARTY_SCHEMA}"]
    plugins = data.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        return None, [f"{THIRD_PARTY_PATH}: `plugins` must be a non-empty list"]
    errors: list[str] = []
    names: set[str] = set()
    for number, plugin in enumerate(plugins, 1):
        problems = _plugin_problems(plugin, number)
        errors += problems
        if problems:
            continue
        where = f"{THIRD_PARTY_PATH} plugin {plugin['name']!r}"
        if plugin["name"] in names or plugin["name"] == OWN_SOURCE:
            errors.append(f"{where}: name repeats or collides with Crew")
        names.add(plugin["name"])
        if plugin["provides"].get("agents") and not any("agents" in plugin["locations"][h] for h in plugin["harnesses"]):
            errors.append(f"{where}: provides agents but no harness location names an `agents` directory")
        label = f"{where} routing"
        problems = _entry_shape(plugin.get("routing"), label)
        errors += problems
        if problems:
            continue
        provided = {"skill": set(plugin["provides"]["skills"]), "agent": set(plugin["provides"].get("agents", []))}
        for entry in plugin["routing"]:
            for item in entry["load"]:
                if item["name"] not in provided.get(item["kind"], set()) or "source" in item:
                    errors.append(f"{label} ({entry['task']!r}): {item['kind']} {item['name']!r} is not in `provides`")
            if not route_harnesses(plugin, entry):
                errors.append(f"{label} ({entry['task']!r}): applies on no declared harness")
    return (None, errors) if errors else (plugins, [])


def check_third_party(root: pathlib.Path) -> list[str]:
    return load_third_party(root)[1]


def release_tag(plugin: dict[str, Any]) -> str | None:
    """The upstream release a validated plugin's pin selects, when the list names one."""
    return plugin["release"].replace(VERSION_SLOT, plugin["version"]) if "release" in plugin else None


def installed_version(fields: dict[str, Any], block: str) -> tuple[str | None, str | None]:
    """The X.Y.Z in parsed frontmatter, at top level or in a `metadata` mapping, or why it has none.

    `block` is the frontmatter's source, which tells a block mapping from a scalar that reads like one.
    """
    version = fields.get("version")
    if version is None and "metadata" in fields:
        nested = fields["metadata"]
        if isinstance(nested, str) and METADATA_BLOCK.search(block):
            try:
                nested = parse_simple_mapping(textwrap.dedent(nested))
            except ScalarParseError as error:
                return None, f"invalid metadata block: {error}"
        if not isinstance(nested, dict):
            return None, "frontmatter `metadata` is not a mapping"
        version = nested.get("version")
    if not isinstance(version, str) or not SEMVER.match(version):
        return None, "frontmatter carries no X.Y.Z version"
    return version, None


def _expand(path: str, home: pathlib.Path) -> pathlib.Path:
    return home / path[2:] if path.startswith("~/") else pathlib.Path(path)


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def _row(check: str, status: str, fact: str, inference: str, recommendation: str, sources: list[str]) -> dict[str, Any]:
    return {
        "check": check,
        "status": status,
        "fact": fact,
        "inference": inference,
        "recommendation": recommendation,
        "untested": "",
        "evidence": [{"claim": fact, "source": source} for source in sources],
    }


def _install_row(plugin: dict[str, Any], harness: str, home: pathlib.Path) -> dict[str, Any]:
    name, pin = plugin["name"], plugin["version"]
    release = f" (upstream release {tag})" if (tag := release_tag(plugin)) else ""
    where = plugin["locations"][harness]
    check = f"third-party.{name}.{harness}"
    skills_dir = _expand(where["skills"], home)
    skill_files = [skills_dir / skill / "SKILL.md" for skill in plugin["provides"]["skills"]]
    sources = [str(path) for path in skill_files]
    missing = [path.parent.name for path in skill_files if not path.is_file()]
    if missing:
        return _row(check, "MISSING", f"{name} skill {', '.join(missing)} is not installed for {harness}",
                    "workers on this harness cannot load it",
                    f"Install {name}@{pin}{release} for {harness} through the machine's provisioning", sources)
    problems: list[str] = []
    for path in skill_files:
        fields, block, error = read_document(path)
        if not error:
            error = name_problem(fields, path.parent.name)
        if not error:
            version, error = installed_version(fields, block)
        if error:
            problems.append(f"skill {path.parent.name}: {error}")
        elif version != pin:
            direction = "behind" if _version_key(version) < _version_key(pin) else "ahead of"
            problems.append(f"skill {path.parent.name} is at {version}, {direction} the curated pin {pin}")
    routes = [entry for entry in plugin["routing"] if harness in route_harnesses(plugin, entry)]
    agents = sorted({item["name"] for entry in routes for item in entry["load"] if item["kind"] == "agent"})
    if agents:
        agents_dir = _expand(where["agents"], home)
        sources.append(str(agents_dir))
        for agent in agents:
            if problem := identity_problem(agents_dir / f"{agent}.md", agent):
                problems.append(f"agent {agent}: {problem}")
    if problems:
        return _row(check, "DEGRADED", f"{name} on {harness}: " + "; ".join(problems),
                    "routes on this harness may load something other than the reviewed release",
                    f"Reinstall {name}@{pin}{release} for {harness} through the machine's provisioning, "
                    "or bump the pin in a reviewed Crew release", sources)
    applies = f"{len(routes)} of {len(plugin['routing'])} routes apply here"
    if len(routes) < len(plugin["routing"]):
        applies += " (agent routes need an agents location this harness does not declare)"
    return _row(check, "OK", f"{name}@{pin} is installed for {harness} at the pinned version; {applies}, "
                "and every artifact they name resolves",
                "installation evidence only; it does not show that this session loaded the plugin", "", sources)


def load_lists(root: pathlib.Path) -> dict[str, tuple[Any, list[str]]]:
    """One validated read of both files, so the exit status and every row describe the same documents."""
    return {"index": load_index(root), "third_party": load_third_party(root)}


def doctor_rows(
    root: pathlib.Path, home: pathlib.Path, lists: dict[str, tuple[Any, list[str]]] | None = None
) -> list[dict[str, Any]]:
    """Doctor rows for the index and each curated plugin on each harness it supports. Read-only, user scope.

    Pass `lists` from `load_lists` to report on documents already read.
    """
    lists = lists or load_lists(root)
    rows: list[dict[str, Any]] = []
    _, problems = lists["index"]
    rows.append(
        _row("routing.index", "DEGRADED", "; ".join(problems),
             "workers routed by this index may be sent to a skill or role that does not load",
             "Fix the routing index entries named in the fact", [str(root / INDEX_PATH)])
        if problems
        else _row("routing.index", "OK", "every entry in Crew's routing index names a skill or role that loads",
                  "the index and this package's catalogue agree", "", [str(root / INDEX_PATH)])
    )
    plugins, problems = lists["third_party"]
    if problems:
        rows.append(_row("routing.third-party-list", "DEGRADED", "; ".join(problems),
                         "the curated list cannot be trusted to install or route",
                         "Fix the curated list entries named in the fact", [str(root / THIRD_PARTY_PATH)]))
        return rows
    rows.append(_row("routing.third-party-list", "OK",
                     "the curated third-party list is well formed and every route names what its plugin provides",
                     "the list can drive installs and routing", "", [str(root / THIRD_PARTY_PATH)]))
    rows += [_install_row(plugin, harness, home) for plugin in plugins for harness in plugin["harnesses"]]
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check Crew's routing index and curated third-party list (read-only). "
        "Exit 1 when either file is invalid."
    )
    parser.add_argument("root", nargs="?", default=str(pathlib.Path(__file__).resolve().parents[1]),
                        help="Crew package root (default: the one holding this script)")
    parser.add_argument("--home", help="also check what each curated plugin has installed under this home")
    parser.add_argument("--json", action="store_true",
                        help="with --home, print Doctor's full rows as JSON for compose_doctor_report(routing=...)")
    args = parser.parse_args(argv)
    if args.json and not args.home:
        parser.error("--json needs --home")
    root = pathlib.Path(args.root).resolve()
    lists = load_lists(root)
    entries, index_problems = lists["index"]
    problems = index_problems + lists["third_party"][1]
    if args.json:
        print(json.dumps(doctor_rows(root, pathlib.Path(args.home), lists), indent=2))
        return 1 if problems else 0
    for problem in problems:
        print(f"FAIL {problem}")
    if args.home:
        for row in doctor_rows(root, pathlib.Path(args.home), lists):
            print(f"{row['status']:9} {row['check']}: {row['fact']}")
    if not problems:
        print(f"routing index and third-party list ok ({len(entries)} entries)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
