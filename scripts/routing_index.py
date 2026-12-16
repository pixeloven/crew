#!/usr/bin/env python3
"""Routing index and curated third-party plugin list: validation and Doctor rows.

`routing/index.json` maps a kind of task to the skills and roles to load. Each
source publishes its own index; Crew's names only Crew and the packs folded into
its release. `routing/third-party.json` is a manifest of plugins Crew curates
(source, pinned version, harnesses, install locations, routing entries). Crew
never vendors a third-party plugin: this module only reads a list and, for
Doctor, reads what is installed. It never installs anything.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
from typing import Any

INDEX_PATH = "routing/index.json"
THIRD_PARTY_PATH = "routing/third-party.json"
INDEX_SCHEMA = "crew-routing-index/1"
THIRD_PARTY_SCHEMA = "crew-third-party/1"
OWN_SOURCE = "crew"
KINDS = ("skill", "role", "agent")
HARNESSES = ("claude", "codex", "pi")
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
VERSION_LINE = re.compile(r"^\s*version:\s*[\"']?([^\"'\s]+)[\"']?\s*$")


def _load(path: pathlib.Path) -> tuple[Any, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except FileNotFoundError:
        return None, f"{path.name} is missing"
    except (OSError, json.JSONDecodeError) as error:
        return None, f"{path.name} is unreadable: {error}"


def _folded_packs(root: pathlib.Path) -> dict[str, set[str]]:
    packs: dict[str, set[str]] = {}
    for pack in sorted((root / "packs").glob("*/skills")):
        packs[pack.parent.name] = {d.name for d in pack.iterdir() if (d / "SKILL.md").is_file()}
    return packs


def crew_catalogue(root: pathlib.Path) -> dict[str, Any]:
    """Names a Crew index entry may load: Crew skills, each folded pack's skills, and roles."""
    skills = {OWN_SOURCE: {d.name for d in (root / "skills").iterdir() if (d / "SKILL.md").is_file()}}
    skills.update(_folded_packs(root))
    roles = {d.name for d in (root / "roles").iterdir() if d.is_dir() and not d.name.startswith("_")}
    return {"skills": skills, "roles": roles}


def _entry_shape(entries: Any, label: str) -> list[str]:
    if not isinstance(entries, list) or not entries:
        return [f"{label}: entries must be a non-empty list"]
    errors: list[str] = []
    seen: set[str] = set()
    for number, entry in enumerate(entries, 1):
        where = f"{label} entry {number}"
        if not isinstance(entry, dict) or not isinstance(entry.get("task"), str) or not entry["task"].strip():
            errors.append(f"{where}: needs a `task` sentence")
            continue
        where = f"{label} entry {number} ({entry['task']!r})"
        if entry["task"] in seen:
            errors.append(f"{where}: duplicate task")
        seen.add(entry["task"])
        load = entry.get("load")
        if not isinstance(load, list) or not load:
            errors.append(f"{where}: `load` must be a non-empty list")
            continue
        for item in load:
            if (
                not isinstance(item, dict)
                or item.get("kind") not in KINDS
                or not isinstance(item.get("name"), str)
                or not item["name"]
            ):
                errors.append(f"{where}: each load item needs a `kind` of {'/'.join(KINDS)} and a `name`")
    return errors


def check_index(root: pathlib.Path) -> list[str]:
    """Problems with Crew's own index: shape, and every named skill or role exists."""
    data, error = _load(root / INDEX_PATH)
    if error:
        return [error]
    if not isinstance(data, dict) or data.get("schema") != INDEX_SCHEMA or data.get("source") != OWN_SOURCE:
        return [f"{INDEX_PATH}: schema must be {INDEX_SCHEMA} with source {OWN_SOURCE}"]
    entries = data.get("entries")
    errors = _entry_shape(entries, INDEX_PATH)
    if errors:
        return errors
    catalogue = crew_catalogue(root)
    for entry in entries:
        for item in entry["load"]:
            kind, name = item["kind"], item["name"]
            if kind == "role" and name not in catalogue["roles"]:
                errors.append(f"{INDEX_PATH} ({entry['task']!r}): role {name!r} does not exist under roles/")
            elif kind == "skill":
                source = item.get("source", OWN_SOURCE)
                if name not in catalogue["skills"].get(source, set()):
                    errors.append(
                        f"{INDEX_PATH} ({entry['task']!r}): skill {name!r} does not exist in source {source!r}"
                    )
            elif kind == "agent":
                errors.append(
                    f"{INDEX_PATH} ({entry['task']!r}): agent {name!r}: Crew's own agents are its roles; "
                    "name the role instead"
                )
    return errors


def _plugin_shape(plugin: Any, number: int) -> list[str]:
    where = f"{THIRD_PARTY_PATH} plugin {number}"
    if not isinstance(plugin, dict) or not isinstance(plugin.get("name"), str):
        return [f"{where}: needs a `name`"]
    where = f"{THIRD_PARTY_PATH} plugin {plugin['name']!r}"
    errors: list[str] = []
    if not isinstance(plugin.get("source"), str) or not plugin["source"].startswith("https://"):
        errors.append(f"{where}: `source` must be an https URL")
    if not isinstance(plugin.get("version"), str) or not SEMVER.match(plugin["version"]):
        errors.append(f"{where}: `version` must be an exact pinned X.Y.Z, never a range or `latest`")
    harnesses = plugin.get("harnesses")
    if not isinstance(harnesses, list) or not harnesses or any(h not in HARNESSES for h in harnesses):
        return errors + [f"{where}: `harnesses` must list some of {', '.join(HARNESSES)}"]
    locations = plugin.get("locations")
    for harness in harnesses:
        if not isinstance(locations, dict) or not isinstance(locations.get(harness, {}).get("skills"), str):
            errors.append(f"{where}: `locations.{harness}.skills` must name the install directory")
    provides = plugin.get("provides")
    if not isinstance(provides, dict) or not isinstance(provides.get("skills"), list) or not provides["skills"]:
        errors.append(f"{where}: `provides.skills` must list at least one skill")
    install = plugin.get("install")
    if not isinstance(install, dict) or not isinstance(install.get("method"), str):
        errors.append(f"{where}: `install.method` must say how the host installs it")
    return errors


def check_third_party(root: pathlib.Path) -> list[str]:
    """Problems with the curated list: shape, pinned versions, and routing names the plugin provides."""
    data, error = _load(root / THIRD_PARTY_PATH)
    if error:
        return [error]
    if not isinstance(data, dict) or data.get("schema") != THIRD_PARTY_SCHEMA:
        return [f"{THIRD_PARTY_PATH}: schema must be {THIRD_PARTY_SCHEMA}"]
    plugins = data.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        return [f"{THIRD_PARTY_PATH}: `plugins` must be a non-empty list"]
    errors: list[str] = []
    names: set[str] = set()
    for number, plugin in enumerate(plugins, 1):
        shape = _plugin_shape(plugin, number)
        errors += shape
        if not isinstance(plugin, dict) or not isinstance(plugin.get("name"), str):
            continue
        if plugin["name"] in names or plugin["name"] == OWN_SOURCE:
            errors.append(f"{THIRD_PARTY_PATH} plugin {plugin['name']!r}: name repeats or collides with Crew")
        names.add(plugin["name"])
        if shape:
            continue
        label = f"{THIRD_PARTY_PATH} plugin {plugin['name']!r} routing"
        entries = plugin.get("routing")
        problems = _entry_shape(entries, label)
        errors += problems
        if problems:
            continue
        provided = {
            "skill": set(plugin["provides"]["skills"]),
            "agent": set(plugin["provides"].get("agents", [])),
        }
        for entry in entries:
            for item in entry["load"]:
                if item["kind"] == "role" or item["name"] not in provided.get(item["kind"], set()):
                    errors.append(
                        f"{label} ({entry['task']!r}): {item['kind']} {item['name']!r} is not in `provides`"
                    )
    return errors


def _expand(path: str, home: pathlib.Path) -> pathlib.Path:
    return home / path[2:] if path.startswith("~/") else pathlib.Path(path)


def installed_version(skill_file: pathlib.Path) -> str | None:
    """The version in a skill's leading frontmatter, at top level or nested under `metadata:`."""
    try:
        lines = skill_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    if not lines or lines[0] != "---":
        return None
    for line in lines[1:]:
        if line == "---":
            break
        match = VERSION_LINE.match(line)
        if match:
            return match.group(1)
    return None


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


def doctor_rows(root: pathlib.Path, home: pathlib.Path) -> list[dict[str, Any]]:
    """Doctor rows for the index and each curated plugin on each harness it supports. Read-only, user scope."""
    rows: list[dict[str, Any]] = []
    index_source = str(root / INDEX_PATH)
    problems = check_index(root)
    if problems:
        rows.append(_row("routing.index", "DEGRADED", "; ".join(problems),
                         "workers routed by this index may be sent to a skill or role that does not load",
                         "Fix the routing index entries named in the fact", [index_source]))
    else:
        rows.append(_row("routing.index", "OK", "every entry in Crew's routing index names a skill or role that exists",
                         "the index and the installed catalogue agree", "", [index_source]))
    list_source = str(root / THIRD_PARTY_PATH)
    problems = check_third_party(root)
    if problems:
        rows.append(_row("routing.third-party-list", "DEGRADED", "; ".join(problems),
                         "the curated list cannot be trusted to install or route", "Fix the curated list entries named in the fact",
                         [list_source]))
        return rows
    rows.append(_row("routing.third-party-list", "OK", "the curated third-party list is well formed and its routing entries name what each plugin provides",
                     "", "", [list_source]))
    data, _ = _load(root / THIRD_PARTY_PATH)
    for plugin in data["plugins"]:
        pin = plugin["version"]
        for harness in plugin["harnesses"]:
            where = plugin["locations"][harness]
            skills_dir = _expand(where["skills"], home)
            check = f"third-party.{plugin['name']}.{harness}"
            versions = {n: installed_version(skills_dir / n / "SKILL.md") for n in plugin["provides"]["skills"]}
            sources = [str(skills_dir / n / "SKILL.md") for n in plugin["provides"]["skills"]]
            missing = [n for n, v in versions.items() if not (skills_dir / n / "SKILL.md").is_file()]
            if missing:
                rows.append(_row(check, "MISSING", f"{plugin['name']} skill {', '.join(missing)} is not installed for {harness}",
                                 "workers on this harness cannot load it", f"Install {plugin['name']}@{pin} for {harness} through the machine's provisioning",
                                 sources))
                continue
            behind = {n: v for n, v in versions.items() if v is None or not SEMVER.match(v) or v != pin}
            if behind:
                found = ", ".join(f"{n}@{v or 'unreadable'}" for n, v in behind.items())
                direction = "behind" if all(v and SEMVER.match(v) and _version_key(v) < _version_key(pin) for v in behind.values()) else "not at"
                rows.append(_row(check, "DEGRADED", f"{found} is {direction} the curated pin {pin} on {harness}",
                                 "the installed copy is not the reviewed release",
                                 f"Reinstall {plugin['name']}@{pin} for {harness} through the machine's provisioning, or bump the pin in a reviewed Crew release",
                                 sources))
                continue
            agents_dir = _expand(where["agents"], home) if "agents" in where else None
            absent = [a for a in plugin["provides"].get("agents", []) if agents_dir and not (agents_dir / f"{a}.md").is_file()]
            if absent:
                rows.append(_row(check, "DEGRADED", f"{plugin['name']}@{pin} skill is installed for {harness} but agents are missing: {', '.join(absent)}",
                                 "routing entries naming those agents would not resolve",
                                 f"Reinstall {plugin['name']}@{pin} for {harness}", [str(agents_dir)]))
                continue
            agent_note = ", and every provided agent file exists" if agents_dir else ""
            rows.append(_row(check, "OK", f"{plugin['name']}@{pin} is installed for {harness} at the pinned version{agent_note}",
                             "installation evidence only; this does not show the session loaded it", "", sources))
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check Crew's routing index and curated third-party list.")
    parser.add_argument("root", nargs="?", default=str(pathlib.Path(__file__).resolve().parents[1]))
    parser.add_argument("--home", help="also report what is installed under this home directory (read-only)")
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root).resolve()
    problems = check_index(root) + check_third_party(root)
    for problem in problems:
        print(f"FAIL {problem}")
    if args.home:
        for row in doctor_rows(root, pathlib.Path(args.home)):
            print(f"{row['status']:9} {row['check']}: {row['fact']}")
    if not problems:
        index, _ = _load(root / INDEX_PATH)
        print(f"routing index and third-party list ok ({len(index['entries'])} entries)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
