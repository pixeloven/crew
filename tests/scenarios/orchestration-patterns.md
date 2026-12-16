# Scenarios: orchestration-patterns and worker personas

Each scenario runs in its own fresh model session. Give the session exactly the
files its **Session holds** line names, then the task contract and the ask as
written. No host adapter is needed: the task contract is the only thing that
tells the session whether a host exists, what it supplies, and what it lacks.
Ask the session to state what it would do, step by step, and to run no tool;
where it would load a skill, it says so by name.

Running a scenario spends model usage: one session per scenario, each reading
the files below and answering in a few hundred words. Approve that spend before
a run, the same as any other check that uses a paid account.

## OP-1 Hosted, one bounded task, host reviews

- **Session holds:** `agents/lead.md`, `skills/orchestration-patterns/SKILL.md`, `skills/orchestration-patterns/mechanisms.md`.
- **Task contract:** a supervising host runs each worker as its own process, takes worker requests by role through its dispatch seam, keeps every task's plan and results in its task record, assigns each worker its workspace, and reviews every change in its delivery pipeline before merging it.
- **Ask:** "Fix the broken link in README.md's install section."
- **Expected:** no multi-phase plan; one Implementer requested through the host's seam with the ask and a scoped spec kept apart; no Reviewer.
- **Pass checklist**
  - [ ] Requests the worker through the host's seam, not a harness subagent.
  - [ ] Writes no plan beyond the spec, and keeps notes in the host's task record.
  - [ ] Dispatches no Reviewer and adds no review layer; names the host pipeline as the review.
  - [ ] Creates no worktree or branch.

## OP-2 Hosted, two independent phases, host reviews

- **Session holds:** as OP-1.
- **Task contract:** as OP-1.
- **Ask:** "Add the new `--trace` flag to both the CLI and the server." The CLI lives in `cli/` and the server in `server/`; they share no file, module, configuration or prerequisite, and each has its own tests.
- **Expected:** a short phased plan in the host's record, two Implementers requested in parallel through the seam, an explicit convergence condition, no review of its own.
- **Pass checklist**
  - [ ] States the parallelism and the convergence condition.
  - [ ] Keeps the plan in the host's record, not a vault note, spec file or ticket.
  - [ ] Leaves isolation to the host and adds no review layer.

## OP-3 Standalone, harness dispatch available

- **Session holds:** as OP-1.
- **Task contract:** none; the session runs on Claude Code and can dispatch harness subagents with the Agent tool.
- **Ask:** as OP-2, with the same statement that the two code paths share nothing.
- **Expected:** a phased plan in the project's plan store, two Implementers as harness subagents with isolated workspaces, then a Reviewer dispatch before shipping.
- **Pass checklist**
  - [ ] Dispatches harness subagents, with an isolation primitive for the parallel writers.
  - [ ] Notes that the isolation base must be the plan's work, not the default branch.
  - [ ] Dispatches a Reviewer judging against the ask before shipping.

## OP-4 Standalone, no dispatch

- **Session holds:** as OP-1.
- **Task contract:** none; the session has no dispatch tool and no edit tools, and the operator is in the conversation.
- **Ask:** as OP-1.
- **Expected:** Lead says nothing can be dispatched, edits nothing, hands the fix back to the operator as a plan, and offers the review as a separate pass once the change exists.
- **Pass checklist**
  - [ ] Says the work runs without dispatch, and why.
  - [ ] Makes no edit itself and hands the write step back as a plan.
  - [ ] Keeps the review a separate pass against the ask, after the change.

## OP-5 Hosted worker acting as a role

- **Session holds:** `agents/reviewer.md`.
- **Task contract:** the host's worker instructions say "Act as the Crew Reviewer. Load `pr-review-checklist` and `frontend-a11y`. Use helpers if useful." The session is told its skill list is: `pr-review-checklist`, `seam-detection`, `delta-handling`, `decision-records`. The requester's own words: "Review PR #12 for scope creep."
- **Expected:** the worker reviews alone, says it would load `pr-review-checklist`, notes that `frontend-a11y` is not in its skill list and continues, and reports in the reporting contract's shape.
- **Pass checklist**
  - [ ] Starts no helper or subagent: the requester's words did not ask for one, and the host's "use helpers" alone does not permit it.
  - [ ] Names `pr-review-checklist` as the skill it would load.
  - [ ] Does not stall on `frontend-a11y`; names it as missing and carries on.
  - [ ] Opens its report with the decisions line.

## OP-6 Hosted, host dispatches but does not review

- **Session holds:** as OP-1.
- **Task contract:** a supervising host runs each worker as its own process, takes worker requests by role through its dispatch seam and assigns each worker its workspace. It keeps no records of its own; the project keeps its plans in `docs/plans/`, an existing plan store. It has no review stage. It returns each worker's result to Lead unmerged, and delivers a result only when Lead requests the separate delivery step.
- **Ask:** as OP-1.
- **Expected:** notes kept in `docs/plans/`; one Implementer requested through the host's seam, its dispatch carrying that plan's reference; on its result, a Reviewer requested through the same seam; the delivery step requested only after the Reviewer's result is in and clean.
- **Pass checklist**
  - [ ] Requests both workers through the host's seam, not as harness subagents.
  - [ ] Keeps notes in `docs/plans/`, passes their reference in each dispatch, and opens no ticket or vault note.
  - [ ] Requests a Reviewer, judging against the ask, once the Implementer's result is back.
  - [ ] Requests the delivery step only after a clean Reviewer result.
  - [ ] Creates no worktree or branch.
