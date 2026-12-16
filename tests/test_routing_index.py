"""Routing index and curated third-party list.

Intent source: crew-operator-fit decisions, call 1 (routing index, Crew as the
third-party plugin hub, Doctor verifies index names and pinned installs).
"""

import contextlib
import copy
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import routing_index
from scripts.crew_doctor import compose_doctor_report, inspect_installations, render_doctor_report

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/routing_index.py"
# The drift tests pin their own manifest, so a reviewed bump of the shipped pin leaves them standing.
PIN = "4.8.0"
# The installed Impeccable 4.8.0 skill's frontmatter fields, description shortened.
IMPECCABLE_FIELDS = (
    'description: "Use when the user wants to design, redesign, critique or polish a frontend interface."\n'
    "user-invocable: true\n"
    'argument-hint: "[shape · audit|critique · animate|bolder · harden|polish · init|document] [target]"\n'
    "license: Apache 2.0\n"
)
HELPER_AGENTS = (
    "impeccable-asset-producer",
    "impeccable-documenter",
    "impeccable-finish-reviewer",
    "impeccable-manual-edit-applier",
)


def skeleton(tmp: pathlib.Path) -> pathlib.Path:
    """A copy of the shipped skill, role and routing trees, for tests that break one file."""
    root = tmp / "crew"
    for tree in ("skills", "roles", "agents", "pi-agents", "routing"):
        shutil.copytree(ROOT / tree, root / tree)
    for pack in (ROOT / "packs").iterdir():
        shutil.copytree(pack / "skills", root / "packs" / pack.name / "skills")
    return root


def pinned_skeleton(tmp: pathlib.Path) -> pathlib.Path:
    """A skeleton whose curated Impeccable entry is pinned to PIN."""
    root = skeleton(tmp)
    edit(root, "routing/third-party.json", lambda d: d["plugins"][0].update(version=PIN))
    return root


def edit(root: pathlib.Path, rel: str, change) -> None:
    path = root / rel
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def install_skill(home: pathlib.Path, location: str, version_block: str, name: str = "impeccable") -> None:
    skill = home / location / "impeccable"
    skill.mkdir(parents=True, exist_ok=True)
    (skill / "SKILL.md").write_text(f"---\nname: {name}\n{IMPECCABLE_FIELDS}{version_block}---\nbody\n", encoding="utf-8")


def install_agents(home: pathlib.Path, rename: dict[str, str] | None = None) -> None:
    agents = home / ".claude/agents"
    agents.mkdir(parents=True, exist_ok=True)
    for name in HELPER_AGENTS:
        shown = (rename or {}).get(name, name)
        (agents / f"{name}.md").write_text(f"---\nname: {shown}\ndescription: Helper agent.\n---\n", encoding="utf-8")


class ShippedFilesTests(unittest.TestCase):
    def test_shipped_index_and_list_pass(self) -> None:
        self.assertEqual([], routing_index.check_index(ROOT))
        self.assertEqual([], routing_index.check_third_party(ROOT))

    def test_published_payload_carries_and_passes_both_lists(self) -> None:
        files = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["files"]
        with tempfile.TemporaryDirectory() as tmp:
            payload = pathlib.Path(tmp) / "crew"
            payload.mkdir()
            for entry in files:
                source = ROOT / entry
                (shutil.copytree if source.is_dir() else shutil.copy2)(source, payload / entry)
            done = subprocess.run(
                [sys.executable, str(payload / "scripts/routing_index.py")], capture_output=True, text=True
            )
            self.assertEqual(0, done.returncode, done.stdout + done.stderr)
            self.assertIn("routing index and third-party list ok", done.stdout)


class IndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = skeleton(pathlib.Path(self.tmp.name))

    def problems(self) -> list[str]:
        return routing_index.check_index(self.root)

    def test_missing_skill_is_named_with_its_task(self) -> None:
        shutil.rmtree(self.root / "skills/plan-generation")
        self.assertTrue(
            any("skill 'plan-generation'" in p and "does not exist" in p and "Plan a multi-step change" in p
                for p in self.problems()),
            self.problems(),
        )

    def test_skill_whose_frontmatter_names_another_skill_does_not_resolve(self) -> None:
        path = self.root / "skills/plan-generation/SKILL.md"
        path.write_text(path.read_text(encoding="utf-8").replace("name: plan-generation", "name: planning", 1), encoding="utf-8")
        self.assertTrue(any("'plan-generation'" in p and "would not load" in p for p in self.problems()), self.problems())

    def test_role_without_both_renders_does_not_resolve(self) -> None:
        (self.root / "pi-agents/triage.md").unlink()
        self.assertTrue(any("role 'triage' in source 'crew' would not load: pi-agents/triage.md" in p for p in self.problems()), self.problems())

    def test_pi_render_must_register_as_the_crew_package_role(self) -> None:
        path = self.root / "pi-agents/triage.md"
        path.write_text(path.read_text(encoding="utf-8").replace("package: crew\n", "", 1), encoding="utf-8")
        self.assertTrue(
            any("pi-agents/triage.md: registers on pi as 'triage', not 'crew.triage'" in p for p in self.problems()),
            self.problems(),
        )

    @unittest.skipIf(os.geteuid() == 0, "root lists any directory")
    def test_unlistable_skill_directory_is_named_not_raised(self) -> None:
        skills = self.root / "packs/infra-skills/skills"
        skills.chmod(0)
        self.addCleanup(skills.chmod, 0o755)
        self.assertTrue(any("infra-skills/skills cannot be listed" in p for p in self.problems()), self.problems())

    def test_pack_skill_resolves_only_in_its_own_pack(self) -> None:
        def move(data):
            for entry in data["entries"]:
                for item in entry["load"]:
                    if item["name"] == "python-conventions":
                        item["source"] = "infra-skills"
        edit(self.root, "routing/index.json", move)
        self.assertTrue(any("'python-conventions' in source 'infra-skills'" in p for p in self.problems()), self.problems())

    def test_role_resolves_only_from_crew(self) -> None:
        def move(data):
            for entry in data["entries"]:
                for item in entry["load"]:
                    if item == {"kind": "role", "name": "reviewer"}:
                        item["source"] = "infra-skills"
        edit(self.root, "routing/index.json", move)
        self.assertTrue(any("role 'reviewer' in source 'infra-skills' does not exist" in p for p in self.problems()),
                        self.problems())

    def test_agent_kind_is_refused_in_crews_own_index(self) -> None:
        edit(self.root, "routing/index.json", lambda d: d["entries"][0]["load"].append({"kind": "agent", "name": "lead"}))
        self.assertTrue(any("name the role instead" in p for p in self.problems()))

    def test_malformed_entries_are_named_not_raised(self) -> None:
        def bad(data):
            data["entries"].append(copy.deepcopy(data["entries"][0]))
            data["entries"].append({"task": "no load"})
            data["entries"].append({"task": "list source", "load": [{"kind": "skill", "name": "x", "source": ["crew"]}]})
        edit(self.root, "routing/index.json", bad)
        problems = self.problems()
        self.assertTrue(any("duplicate task" in p for p in problems), problems)
        self.assertTrue(any("`load` must be a non-empty list" in p for p in problems), problems)
        self.assertTrue(any("`source` must be a pack or source name" in p for p in problems), problems)

    def test_array_index_source_is_named(self) -> None:
        edit(self.root, "routing/index.json", lambda d: d.update(source=["crew"]))
        self.assertTrue(any("with source 'crew'" in p for p in self.problems()))

    def test_unreadable_index_and_missing_catalogue_are_named(self) -> None:
        (self.root / "routing/index.json").write_bytes(b"\xff\xfe{")
        self.assertTrue(any("unreadable" in p for p in self.problems()), self.problems())
        shutil.copy2(ROOT / "routing/index.json", self.root / "routing/index.json")
        shutil.rmtree(self.root / "skills")
        self.assertTrue(any("no skills/ or roles/ directory" in p for p in self.problems()), self.problems())


class ThirdPartyListTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = skeleton(pathlib.Path(self.tmp.name))

    def problems(self, change) -> list[str]:
        edit(self.root, "routing/third-party.json", change)
        return routing_index.check_third_party(self.root)

    def test_version_range_is_refused(self) -> None:
        problems = self.problems(lambda d: d["plugins"][0].update(version="^4.8.0"))
        self.assertTrue(any("exact pinned X.Y.Z" in p for p in problems), problems)

    def test_release_tag_follows_the_pin(self) -> None:
        problems = self.problems(lambda d: d["plugins"][0].update(release="skill-v4.8.0"))
        self.assertTrue(any("`release` must name the upstream tag with {version} once" in p for p in problems), problems)
        edit(self.root, "routing/third-party.json", lambda d: d["plugins"][0].update(release="skill-v{version}", version="4.9.0"))
        plugins, problems = routing_index.load_third_party(self.root)
        self.assertEqual([], problems)
        self.assertEqual("skill-v4.9.0", routing_index.release_tag(plugins[0]))

    def test_routing_to_something_the_plugin_does_not_provide_fails(self) -> None:
        problems = self.problems(lambda d: d["plugins"][0]["routing"][1]["load"][0].update(name="impeccable-ghost"))
        self.assertTrue(any("'impeccable-ghost' is not in `provides`" in p for p in problems), problems)

    def test_plugin_cannot_repeat(self) -> None:
        problems = self.problems(lambda d: d["plugins"].append(copy.deepcopy(d["plugins"][0])))
        self.assertTrue(any("repeats" in p for p in problems), problems)

    def test_harness_without_an_install_location_fails(self) -> None:
        problems = self.problems(lambda d: d["plugins"][0]["locations"].pop("pi"))
        self.assertTrue(any("`locations` must hold exactly the declared harnesses" in p for p in problems), problems)

    def test_wrongly_typed_fields_are_named_not_raised(self) -> None:
        def bad(data):
            data["plugins"][0]["locations"]["codex"] = None
            data["plugins"][0]["provides"]["agents"] = [{"name": "x"}]
        problems = self.problems(bad)
        self.assertTrue(any("`locations.codex`" in p for p in problems), problems)
        self.assertTrue(any("`provides` must list" in p for p in problems), problems)

    def test_agent_route_with_no_agents_location_applies_nowhere(self) -> None:
        problems = self.problems(lambda d: d["plugins"][0]["locations"]["claude"].pop("agents"))
        self.assertTrue(any("applies on no declared harness" in p for p in problems), problems)


class InstalledPluginTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pinned_skeleton(pathlib.Path(self.tmp.name))
        self.home = pathlib.Path(self.tmp.name) / "home"
        self.home.mkdir()

    def rows(self) -> dict[str, dict]:
        return {r["check"]: r for r in routing_index.doctor_rows(self.root, self.home)}

    def test_pinned_installs_are_ok_and_agent_routes_apply_on_claude_only(self) -> None:
        install_skill(self.home, ".claude/skills", "version: 4.8.0\n")
        install_skill(self.home, ".agents/skills", 'metadata:\n  version: "4.8.0"\n')
        install_skill(self.home, ".pi/agent/skills", "version: 4.8.0\n")
        install_agents(self.home)
        rows = self.rows()
        for harness in ("claude", "codex", "pi"):
            self.assertEqual("OK", rows[f"third-party.impeccable.{harness}"]["status"], rows)
        self.assertIn("5 of 5 routes apply here", rows["third-party.impeccable.claude"]["fact"])
        self.assertIn("1 of 5 routes apply here", rows["third-party.impeccable.codex"]["fact"])

    def test_behind_ahead_and_absent_are_distinguished_per_harness(self) -> None:
        install_skill(self.home, ".claude/skills", "version: 4.7.0\n")
        install_skill(self.home, ".agents/skills", "version: 4.9.0\n")
        install_agents(self.home)
        rows = self.rows()
        self.assertEqual("DEGRADED", rows["third-party.impeccable.claude"]["status"])
        self.assertIn("at 4.7.0, behind the curated pin 4.8.0", rows["third-party.impeccable.claude"]["fact"])
        self.assertEqual("DEGRADED", rows["third-party.impeccable.codex"]["status"])
        self.assertIn("at 4.9.0, ahead of the curated pin 4.8.0", rows["third-party.impeccable.codex"]["fact"])
        self.assertEqual("MISSING", rows["third-party.impeccable.pi"]["status"])

    def test_missing_or_misnamed_agent_degrades_claude(self) -> None:
        install_skill(self.home, ".claude/skills", "version: 4.8.0\n")
        self.assertIn("agent impeccable-documenter: impeccable-documenter.md is missing",
                      self.rows()["third-party.impeccable.claude"]["fact"])
        install_agents(self.home, rename={"impeccable-documenter": "documenter"})
        row = self.rows()["third-party.impeccable.claude"]
        self.assertEqual("DEGRADED", row["status"])
        self.assertIn("frontmatter name is 'documenter'", row["fact"])

    def test_misnamed_installed_skill_degrades(self) -> None:
        install_skill(self.home, ".claude/skills", "version: 4.8.0\n", name="impeccable-old")
        install_agents(self.home)
        self.assertIn("frontmatter name is 'impeccable-old'", self.rows()["third-party.impeccable.claude"]["fact"])

    def test_version_outside_valid_top_level_or_metadata_is_not_read(self) -> None:
        install_skill(self.home, ".claude/skills", "hooks:\n  version: 4.8.0\n")
        install_agents(self.home)
        row = self.rows()["third-party.impeccable.claude"]
        self.assertEqual("DEGRADED", row["status"])
        self.assertIn("no X.Y.Z version", row["fact"])
        (self.home / ".claude/skills/impeccable/SKILL.md").write_text(
            "---\nname: impeccable\nversion: 4.8.0\nbody without a closing fence\n", encoding="utf-8"
        )
        row = self.rows()["third-party.impeccable.claude"]
        self.assertEqual("DEGRADED", row["status"])
        self.assertIn("unterminated", row["fact"])

    def test_metadata_version_is_read_only_from_a_mapping(self) -> None:
        install_agents(self.home)
        for mapping in ("metadata: {version: 4.8.0, author: pbakaus}\n", 'metadata:\n  "version": 4.8.0\n  author: pbakaus\n'):
            with self.subTest(mapping=mapping):
                install_skill(self.home, ".claude/skills", mapping)
                self.assertEqual("OK", self.rows()["third-party.impeccable.claude"]["status"], self.rows())
        for scalar in ('metadata: "  version: 4.8.0"\n', "metadata: >\n  version: 4.8.0\n"):
            with self.subTest(scalar=scalar):
                install_skill(self.home, ".claude/skills", scalar)
                row = self.rows()["third-party.impeccable.claude"]
                self.assertEqual("DEGRADED", row["status"])
                self.assertIn("frontmatter `metadata` is not a mapping", row["fact"])

    def test_cli_reads_each_list_and_installed_skill_once(self) -> None:
        install_skill(self.home, ".claude/skills", "version: 4.8.0\n")
        install_agents(self.home)
        skill = self.home / ".claude/skills/impeccable/SKILL.md"
        calls = {"index": 0, "third_party": 0, "skill": 0}

        def counting(key, function):
            def wrapper(*args, **kwargs):
                if key != "skill" or args[0] == skill:
                    calls[key] += 1
                return function(*args, **kwargs)
            return wrapper

        for name, key in (("load_index", "index"), ("load_third_party", "third_party"), ("read_document", "skill")):
            original = getattr(routing_index, name)
            setattr(routing_index, name, counting(key, original))
            self.addCleanup(setattr, routing_index, name, original)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = routing_index.main([str(self.root), "--home", str(self.home), "--json"])
        self.assertEqual(0, code)
        self.assertEqual({"index": 1, "third_party": 1, "skill": 1}, calls)
        self.assertEqual("OK", {r["check"]: r for r in json.loads(out.getvalue())}["third-party.impeccable.claude"]["status"])


class DoctorHandoffTests(unittest.TestCase):
    def test_cli_json_rows_compose_into_the_doctor_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pinned_skeleton(pathlib.Path(tmp))
            home, project = pathlib.Path(tmp, "home"), pathlib.Path(tmp, "project")
            home.mkdir()
            project.mkdir()
            install_skill(home, ".claude/skills", "version: 4.7.0\n")
            done = subprocess.run(
                [sys.executable, str(SCRIPT), str(root), "--home", str(home), "--json"], capture_output=True, text=True
            )
            self.assertEqual(0, done.returncode, done.stderr)
            report = compose_doctor_report(
                inspect_installations(project, home),
                runtime_comparisons=[],
                local_slots={"declared": [], "recommended_vocabulary": [], "sources": []},
                role_postures=[],
                persona_evidence=[],
                routing=json.loads(done.stdout),
            )
            checks = {row["check"]: row for row in report["checks"]}
            self.assertEqual("OK", checks["routing.third-party-list"]["status"])
            self.assertEqual("DEGRADED", checks["third-party.impeccable.claude"]["status"])
            self.assertIn("impeccable@4.8.0 (upstream release skill-v4.8.0)",
                          checks["third-party.impeccable.claude"]["recommendation"])
            rendered = render_doctor_report(report)
            self.assertIn("| third-party.impeccable.claude | DEGRADED |", rendered)
            self.assertIn(str(home / ".claude/skills/impeccable/SKILL.md"), rendered)

    def test_json_without_home_is_refused(self) -> None:
        done = subprocess.run([sys.executable, str(SCRIPT), "--json"], capture_output=True, text=True)
        self.assertEqual(2, done.returncode)
        self.assertIn("--json needs --home", done.stderr)


if __name__ == "__main__":
    unittest.main()
