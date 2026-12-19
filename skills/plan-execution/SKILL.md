---
name: plan-execution
description: Use when executing an approved plan, dispatching a worker or review, or driving phased work to done. Covers phase order, test-first phases, acceptance criteria, validation gates, loop-back budgets, delta routing, and completion evidence.
tier: concept
requires: []
expects-local: [protected-seams]
---

Plan execution is Lead's primary autonomous-mode responsibility. When a plan arrives via ticket, a host's record or a plan-store reference passed through a host's dispatch seam, or is approved in chat, Lead owns it end-to-end.

Under a supervising host, its task contract decides what this skill would: when it defines delegation, review or delivery, dispatch, review and ship the way it says, keep the plan, deltas and completion summary in its records when it provides them (otherwise in the project's plan store), and use the steps below only for what it leaves undefined, per the reporting contract's *A supervising host's contract wins* rule. An unattended escalation records the decision and stops rather than waiting.

## Reading a Plan

Before dispatching any agent:
1. Read the full plan — both the high-level checklist and the detailed spec
2. Identify the phase sequence and any parallel phases
3. Confirm all acceptance criteria are present and checkable
4. Flag any open questions that must be resolved before starting — don't proceed with ambiguous scope

## Dispatching Worker Agents

Dispatch agents per the plan's phase structure:

- **Sequential phases**: dispatch the next agent only after the previous phase's validation gate passes
- **Parallel phases**: dispatch multiple agents simultaneously; wait for all to complete before the convergence point
- **Agent selection**: match the task to the right agent role (Implementer for write work, Reviewer for review, Investigator for diagnosis, Researcher for option analysis)

For feature implementation tasks, Implementer works from the plan (the spec's plan.md, or the host's task record when it keeps one):
phases execute in order, each gated by its verification criteria.

## How a phase proceeds: test first

A phase that changes behaviour starts from a check, not from the code:

1. **Write the failing test first** — one that expresses the phase's acceptance
   criterion, or the bug's reproduction.
2. **Watch it fail, for the expected reason.** A test that passes before the change,
   or fails on a typo, proves nothing.
3. **Make the smallest change that passes it**, then run the wider suite so the
   phase hasn't broken a neighbour.
4. **Return the evidence** — the test and its before/after result — so the phase can
   be checked from the artifact alone (below).

Where a test cannot come first — configuration, docs, a spike — name the check that
stands in for it (a build, a dry run, a rendered page) before starting, and run it
at the end. Put this expectation in the implementer's dispatch rather than assuming
it. The test framework, commands and layout come from the language's own skill and
the project's quality gate, not from here.

## Checking a phase (not monitoring it)

You do not see a worker's intermediate output — only its final result (see `orchestration-patterns`). Evaluate **after** each dispatch returns, from the returned artifact:

- Check that acceptance criteria are met — they must be checkable from the artifact alone, not from having watched the work
- Check that no protected seams were crossed without flagging (per the project's protected-seams registry skill, if it defines one)
- Check that the validation gate condition is satisfied before advancing

If the result is wrong or incomplete, prefer **steering that worker** (resume / follow-up, per the mechanism notes in `orchestration-patterns`) over dispatching a fresh one — the resumed worker keeps its context.

## Dispatching a review

When a host's delivery pipeline reviews every change, that stage is the review: dispatch none of your own (see `orchestration-patterns`). A host that dispatches workers but reviews nothing has no review stage: dispatch the Reviewer through its seam. With no dispatch available, run the review inline as a separate pass with the ask in front of you, using the same hypothesis. Otherwise:

A review dispatched as "review this" returns generic observations. A review dispatched with a hypothesis returns findings.

Before dispatching, **extract the single load-bearing question** — the one claim that, if false, makes the change wrong. Then task the reviewer with falsifying it specifically, alongside the standard checklist. The implementer's load-bearing-assumptions list is where to look first; if it's empty on a non-trivial change, that absence is the first thing to probe.

Hand the reviewer the requester's ask unchanged as the contract it judges against, kept apart from the hypothesis and checklist, which are your spec (see `orchestration-patterns`).

## Loop-backs: a trigger, an exit, a budget

A loop-back sends work backwards: another fix round after a review, a passed phase reopened, a plan rescoped after what a later phase found. Loop-backs are how findings correct the work, and they help only while they are bounded.

1. **A named trigger, not a feeling.** Name the acceptance criterion the work fails, or the plan assumption the evidence contradicts. "Could be cleaner" or "the reviewer is still unhappy" is not a trigger. A finding that would add to the accepted ask is not a trigger either: it is scope expansion, per `delta-handling`.
2. **A written exit before the loop starts.** State what ends it: "re-review passes on the two required findings", "the integration suite is green on the reworked phase". A loop whose exit you cannot write is spinning, not converging.
3. **A budget of two per plan.** The first loop-back is correction and the second is a real reframe. Do not start a third: the plan is mis-scoped, or the decision belongs to a human. Stop and escalate it with the five elements in `delta-handling` (its *Repeated same-theme findings* class covers the common case of review rounds).

Record each loop-back in the plan's history as a delta: its trigger, its exit, and which of the two it is. Under a supervising host whose task contract bounds review or fix rounds, follow that bound instead, per the reporting contract.

Adapted from Design with Intent's loop-back guardrails (github.com/ghaida/intent, CC0 1.0).

## Delta Handling

When a worker agent proposes a delta (a change to the current plan), classify and route it per `delta-handling` — that skill owns the auto-approve vs escalate classes, the escalation procedure, and the record format. Record all deltas — approved or escalated — in the plan's history.

## Convention Enforcement

During execution, challenge any agent output that:
- Violates the project's platform conventions (per its conventions local skill)
- Crosses a protected seam without flagging it
- Deviates from the plan's stated scope without raising a delta

Challenge means: surface the violation, explain why it's a problem, ask the agent to correct before proceeding. Do not silently accept non-compliant output.

## Completion

A plan is complete when:
- All acceptance criteria across all phases are met
- All validation gates have passed
- No unresolved deltas remain
- A completion summary is posted where the work came from: the host's record, the plan in the project's plan store when the host keeps no records, the originating ticket or the chat session

The completion summary should include: what was done, any deltas that occurred and how they were resolved, and any follow-up issues opened.
