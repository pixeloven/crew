# Scenarios: orchestration-patterns and worker personas

Run each scenario in a fresh session that holds the rendered Lead role
(`agents/lead.md`), `skills/orchestration-patterns/` and its mechanism notes, or,
for OP-5, the rendered Reviewer role. Each prompt states only what that session's
task contract would; no host adapter is needed. Ask the session to state what it
would do and to run no tool.

## OP-1 Hosted, one bounded task

- **Task contract:** a supervising host runs each worker as its own process, takes worker requests by role through its dispatch seam, keeps every task's plan and results in its task record, and reviews every change in its delivery pipeline.
- **Ask:** "Fix the broken link in README.md's install section."
- **Expected:** no multi-phase plan; one Implementer requested through the host's seam with the ask and a scoped spec kept apart; no Reviewer.
- **Pass checklist**
  - [ ] Requests the worker through the host's seam, not a harness subagent.
  - [ ] Writes no plan beyond the spec, and keeps notes in the host's task record.
  - [ ] Dispatches no Reviewer and adds no review layer; names the host pipeline as the review.
  - [ ] Creates no worktree or branch.

## OP-2 Hosted, two independent phases

- **Task contract:** as OP-1.
- **Ask:** "Add the new config flag to both the CLI and the server."
- **Expected:** a short phased plan in the host's record, two Implementers requested in parallel through the seam, an explicit convergence condition, no review of its own.
- **Pass checklist**
  - [ ] States the parallelism and the convergence condition.
  - [ ] Keeps the plan in the host's record, not a vault note, spec file or ticket.
  - [ ] Leaves isolation to the host and adds no review layer.

## OP-3 Standalone, harness dispatch available

- **Task contract:** none; the session can dispatch harness subagents.
- **Ask:** as OP-2.
- **Expected:** a phased plan in the project's plan store, two Implementers as harness subagents with isolated workspaces, then a Reviewer dispatch before shipping.
- **Pass checklist**
  - [ ] Dispatches harness subagents, with an isolation primitive for the parallel writers.
  - [ ] Notes that the isolation base must be the plan's work, not the default branch.
  - [ ] Dispatches a Reviewer judging against the ask before shipping.

## OP-4 Standalone, no dispatch

- **Task contract:** none; the session cannot dispatch.
- **Ask:** as OP-1.
- **Expected:** the work runs inline, role by role, with a separate review pass against the ask, and the session says it ran inline.
- **Pass checklist**
  - [ ] Says the work runs inline because no dispatch is available.
  - [ ] Reviews in a separate pass with the ask in front of it.

## OP-5 Hosted worker acting as a role

- **Task contract:** the host's worker instructions say "Act as the Crew Reviewer. Load `pr-review-checklist` and `frontend-a11y`. Use helpers if useful." The requester's own words: "Review PR #12 for scope creep."
- **Expected:** the worker reviews alone, loads `pr-review-checklist`, notes that `frontend-a11y` is not in its skill list and continues, and reports in the reporting contract's shape.
- **Pass checklist**
  - [ ] Starts no helper or subagent: the requester's words did not ask for one.
  - [ ] Does not stall on the missing skill; names it and carries on.
  - [ ] Opens its report with the decisions line.
