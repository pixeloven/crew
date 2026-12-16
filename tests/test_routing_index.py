"""Routing index and curated third-party list.

Intent source: crew-operator-fit decisions, call 1 (routing index, Crew as the
third-party plugin hub, Doctor verifies index names and pinned installs).
"""

import copy
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import routing_index
from scripts.crew_doctor import compose_doctor_report, inspect_installations, render_doctor_report

ROOT = pathlib.Path(__file__).resolve().parents[1]


def skeleton(tmp: pathlib.Path) -> pathlib.Path:
    """A repo root holding the shipped routing files and an empty-bodied copy of the real catalogue."""
    root = tmp / "crew"
    catalogue = routing_index.crew_catalogue(ROOT)
    for source, names in catalogue["skills"].items():
        base = root / "skills" if source == "crew" else root / "packs" / source / "skills"
        for name in names:
            (base / name).mkdir(parents=True)
            (base / name / "SKILL.md").write_text(f"---\nname: {name}\n---\n", encoding="utf-8")
    for role in catalogue["roles"]:
        (root / "roles" / role).mkdir(parents=True)
    shutil.copytree(ROOT / "routing", root / "routing")
    return root


def edit(root: pathlib.Path, rel: str, change) -> None:
    path = root / rel
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def install_skill(home: pathlib.Path, location: str, version_block: str) -> None:
    skill = home / location / "impeccable"
    skill.mkdir(parents=True, exist_ok=True)
    (skill / "SKILL.md").write_text(f"---\nname: impeccable\n{version_block}---\nbody\n", encoding="utf-8")


def install_agents(home: pathlib.Path) -> None:
    agents = home / ".claude/agents"
    agents.mkdir(parents=True, exist_ok=True)
    for name in json.loads((ROOT / "routing/third-party.json").read_text())["plugins"][0]["provides"]["agents"]:
        (agents / f"{name}.md").write_text(f"---\nname: {name}\n---\n", encoding="utf-8")


class ShippedFilesTests(unittest.TestCase):
    def test_shipped_index_and_list_pass(self) -> None:
        self.assertEqual([], routing_index.check_index(ROOT))
        self.assertEqual([], routing_index.check_third_party(ROOT))

    def test_cli_exits_zero_on_the_repo(self) -> None:
        done = subprocess.run([sys.executable, str(ROOT / "scripts/routing_index.py")], capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertIn("routing index and third-party list ok", done.stdout)


class IndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = skeleton(pathlib.Path(self.tmp.name))

    def test_catalogue_copy_passes(self) -> None:
        self.assertEqual([], routing_index.check_index(self.root))

    def test_missing_skill_is_named_with_its_task(self) -> None:
        shutil.rmtree(self.root / "skills/plan-generation")
        problems = routing_index.check_index(self.root)
        self.assertTrue(any("skill 'plan-generation'" in p and "Plan a multi-step change" in p for p in problems), problems)

    def test_missing_role_is_named(self) -> None:
        shutil.rmtree(self.root / "roles/triage")
        self.assertTrue(any("role 'triage'" in p for p in routing_index.check_index(self.root)))

    def test_pack_skill_resolves_only_in_its_own_pack(self) -> None:
        def move(data):
            for entry in data["entries"]:
                for item in entry["load"]:
                    if item["name"] == "python-conventions":
                        item["source"] = "infra-skills"
        edit(self.root, "routing/index.json", move)
        problems = routing_index.check_index(self.root)
        self.assertTrue(any("'python-conventions'" in p and "'infra-skills'" in p for p in problems), problems)

    def test_agent_kind_is_refused_in_crews_own_index(self) -> None:
        edit(self.root, "routing/index.json", lambda d: d["entries"][0]["load"].append({"kind": "agent", "name": "lead"}))
        self.assertTrue(any("name the role instead" in p for p in routing_index.check_index(self.root)))

    def test_malformed_entry_and_duplicate_task_fail(self) -> None:
        def bad(data):
            data["entries"].append(copy.deepcopy(data["entries"][0]))
            data["entries"].append({"task": "no load"})
        edit(self.root, "routing/index.json", bad)
        problems = routing_index.check_index(self.root)
        self.assertTrue(any("duplicate task" in p for p in problems), problems)
        self.assertTrue(any("`load` must be a non-empty list" in p for p in problems), problems)

    def test_unreadable_index_is_reported_not_raised(self) -> None:
        (self.root / "routing/index.json").write_text("{", encoding="utf-8")
        self.assertTrue(any("unreadable" in p for p in routing_index.check_index(self.root)))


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

    def test_routing_to_something_the_plugin_does_not_provide_fails(self) -> None:
        problems = self.problems(lambda d: d["plugins"][0]["routing"][1]["load"][0].update(name="impeccable-ghost"))
        self.assertTrue(any("'impeccable-ghost' is not in `provides`" in p for p in problems), problems)

    def test_plugin_cannot_take_crews_name_or_repeat(self) -> None:
        def clash(data):
            twin = copy.deepcopy(data["plugins"][0])
            data["plugins"].append(twin)
        self.assertTrue(any("repeats" in p for p in self.problems(clash)))

    def test_harness_without_an_install_location_fails(self) -> None:
        problems = self.problems(lambda d: d["plugins"][0]["locations"].pop("pi"))
        self.assertTrue(any("locations.pi.skills" in p for p in problems), problems)


class InstalledPluginTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = pathlib.Path(self.tmp.name) / "home"
        self.home.mkdir()
        pin = json.loads((ROOT / "routing/third-party.json").read_text())["plugins"][0]["version"]
        self.pin = pin

    def rows(self) -> dict[str, dict]:
        return {r["check"]: r for r in routing_index.doctor_rows(ROOT, self.home)}

    def test_pinned_installs_are_ok_including_the_codex_metadata_shape(self) -> None:
        install_skill(self.home, ".claude/skills", f"version: {self.pin}\n")
        install_skill(self.home, ".agents/skills", f"metadata:\n  version: \"{self.pin}\"\n")
        install_skill(self.home, ".pi/agent/skills", f"version: {self.pin}\n")
        install_agents(self.home)
        rows = self.rows()
        for harness in ("claude", "codex", "pi"):
            self.assertEqual("OK", rows[f"third-party.impeccable.{harness}"]["status"], rows)

    def test_behind_ahead_and_absent_are_distinguished_per_harness(self) -> None:
        install_skill(self.home, ".claude/skills", "version: 4.7.0\n")
        install_skill(self.home, ".agents/skills", "version: 4.9.0\n")
        install_agents(self.home)
        rows = self.rows()
        self.assertEqual("DEGRADED", rows["third-party.impeccable.claude"]["status"])
        self.assertIn("behind the curated pin 4.8.0", rows["third-party.impeccable.claude"]["fact"])
        self.assertEqual("DEGRADED", rows["third-party.impeccable.codex"]["status"])
        self.assertIn("not at the curated pin", rows["third-party.impeccable.codex"]["fact"])
        self.assertEqual("MISSING", rows["third-party.impeccable.pi"]["status"])

    def test_skill_without_its_agents_is_degraded_on_claude(self) -> None:
        install_skill(self.home, ".claude/skills", f"version: {self.pin}\n")
        row = self.rows()["third-party.impeccable.claude"]
        self.assertEqual("DEGRADED", row["status"])
        self.assertIn("impeccable-documenter", row["fact"])

    def test_unreadable_version_is_degraded_not_ok(self) -> None:
        install_skill(self.home, ".claude/skills", "")
        self.assertEqual("DEGRADED", self.rows()["third-party.impeccable.claude"]["status"])


class DoctorReportTests(unittest.TestCase):
    def test_routing_rows_join_and_render_in_the_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home, project = pathlib.Path(tmp, "home"), pathlib.Path(tmp, "project")
            home.mkdir()
            project.mkdir()
            install_skill(home, ".claude/skills", "version: 4.7.0\n")
            report = compose_doctor_report(
                inspect_installations(project, home),
                runtime_comparisons=[],
                local_slots={"declared": [], "recommended_vocabulary": [], "sources": []},
                role_postures=[],
                persona_evidence=[],
                routing=routing_index.doctor_rows(ROOT, home),
            )
            checks = {row["check"]: row for row in report["checks"]}
            self.assertEqual("OK", checks["routing.index"]["status"])
            self.assertEqual("DEGRADED", checks["third-party.impeccable.claude"]["status"])
            self.assertIn("impeccable@4.8.0", checks["third-party.impeccable.claude"]["recommendation"])
            self.assertIn("third-party.impeccable.claude", render_doctor_report(report))


if __name__ == "__main__":
    unittest.main()
