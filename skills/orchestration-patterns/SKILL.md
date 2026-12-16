---
name: orchestration-patterns
description: Use when planning multi-agent work, dispatching workers, or splitting and reconverging a task. Covers the mechanism-neutral dispatch contract, sequential, parallel and mixed shapes, dispatch packets, convergence and host review.
tier: concept
requires: []
---

## The contract: dispatch a role, get a result

One agent (Lead) hands a scoped unit of work to a worker acting as a role, receives a result, handles any deltas, and escalates what is not its to decide. That is the whole contract, and no step assumes how the worker is started. A worker may be a harness subagent, a process a host supervises, or Lead itself working inline.

| Step | What happens |
|---|---|
| Dispatch | Name the role, hand over the ask and a scoped spec (the dispatch packet below) |
| Result | The worker returns an artifact, a status (`completed` / `blocked` / `needs-decision`) and any proposed deltas |
| Deltas | Classify and record each one per `delta-handling` |
| Escalate | Scope, risk, rollback and seam crossings go to the requester |
| Converge | Check every worker's acceptance criteria before the next phase starts |

Workers return results to whoever dispatched them; they do not coordinate with each other. Two layers keep this durable:

- **Judgment lives here and is the same everywhere:** how to decompose a plan, what a dispatch must carry, when to converge, which deltas escalate, what "done" means.
- **Mechanism belongs to whatever starts the workers:** how a worker is spawned, isolated, steered, awaited and recorded. [Mechanism notes](mechanisms.md) cover harness subagents, a host's team of agents, and working inline.

When the two conflict, the mechanism wins on mechanism and this skill wins on judgment. State a plan in roles and acceptance criteria, never in one mechanism's calls, so the same plan runs on any of them.

## Choosing and binding a mechanism

1. **A host that supervises workers is the mechanism.** If your task contract names a host that dispatches by role, request workers through it and use whatever records, isolation and steering it provides. Do not start a second dispatch system beside it.
2. **Otherwise use the harness's own dispatch.** This is the standalone default; look up its primitives before relying on them, because harness capabilities move faster than documentation about them (see the verification-date rule in `agent-platform-design`).
3. **With neither, work inline.** Apply each role's discipline in turn, say so, and keep the same plan and acceptance criteria. A session that may not edit, such as Lead, takes only the read-only roles inline and hands the write steps back as a plan.

Only some mechanisms can stop a worker or carry state between dispatches. If a plan depends on either, check first and bound the work instead.

## Durability follows the mechanism

Plans, decisions and results live where the mechanism keeps records. When a host provides records, write them there. Otherwise, standalone or under a host that keeps none, they live in the project's plan store (see `plan-generation`). Never keep a parallel copy beside a host's record.

## Plan depth matches the work

Clear, bounded work gets a short plan and moves: a phase list, acceptance criteria and a dispatch. Spend a full plan on work that is unclear, wide, or hard to reverse. A single bounded task needs no multi-phase plan; skip it, as `plan-generation` describes.

## Review

When the mechanism or host has a review stage, such as a delivery pipeline that reviews every change, that stage is the review: Lead adds no review layer on top, and reports through the host's contract. Without one, dispatch the Reviewer role before shipping, per `plan-execution`; a host that dispatches workers but reviews nothing gets its Reviewer through the host's seam. Working inline, review as a separate pass with the ask in front of you.

## Workflow shapes

The shapes name roles, not mechanisms. A host's review stage, where it has one, fills each Reviewer step; a host without one runs the Reviewer through its seam. A host's delivery, where it has one, fills Ship. Working inline, the session takes each role in turn, within what it may do (see Choosing and binding a mechanism).

### Sequential

Each phase depends on the previous phase's output. No parallelism.

```
Triage → Researcher → Lead (plan) → Implementer → Reviewer → Ship
```

Use sequential when:
- Later phases need results from earlier phases
- Resource contention makes parallelism impractical
- The risk of divergent outputs is high

### Parallel

Multiple agents work independently. Convergence waits for all to complete.

```
          ┌─→ Implementer (component A) ─┐
Lead ─────┤                              ├─→ Reviewer → Ship
          └─→ Implementer (component B) ─┘
```

Use parallel when:
- Work items are genuinely independent (no shared state, no ordering dependency)
- The plan explicitly expresses parallelism
- Each writer has its own isolated copy of the workspace

### Mixed

Sequential phases with parallel implementation inside, then sequential reconvergence:

```
Phase 1 (sequential) → Phase 2 (parallel Implementers) → Phase 3 (sequential Reviewer)
```

Most non-trivial plans are mixed.

## Expressing parallelism in plans

Plans must express parallelism and convergence explicitly:

```markdown
## Phase 2: Implementation (parallel)
Phases 2A and 2B can run concurrently.

### Phase 2A — Python changes
- Role: Implementer
- Acceptance criteria: `uv run pytest` passes

### Phase 2B — K8s manifest changes
- Role: Implementer
- Acceptance criteria: `kubectl kustomize build` passes

## Phase 3: Review (begins only when 2A and 2B are both complete)
- Role: Reviewer
```

Never imply parallelism — state it. Never imply convergence — state the condition.

## Convergence handling

Before advancing from a parallel phase:
- Collect outputs from all parallel agents
- Verify each agent's acceptance criteria are met
- Check for conflicts (same file modified by two agents)
- If conflicts exist: resolve before advancing — this is a delta requiring human review

## Isolating parallel writers

Multiple Implementers writing at once each need an isolated copy of the workspace; how that copy is made is the mechanism's job ([mechanism notes](mechanisms.md)). Whatever the mechanism:

- No shared mutable state in the workspace
- Changes are independent: they can be reviewed and merged separately
- Lead coordinates merge ordering if there are dependencies

For ordinary single-agent in-repo work, write to the current tree.

## The dispatch packet

A worker starts cold. It does not inherit your conversation, your reasoning, or your assumptions — only what you hand it. Every dispatch carries:

1. **The ask** — what the requester asked, in their own words, plus any boundary they stated. Make it self-contained: when it points at a report, decision or PR ("do items 2 and 4 of the review"), write in the substance of what it points at, because a pointer hands over prose that may since have gone stale. Never widen it into a general goal or an enumerated coverage list; a widened ask is a different contract.
2. **Your spec** — one scoped unit, small enough that a wrong result is cheap to discard: build instructions, acceptance criteria checkable **from the returned artifact alone** (if verifying requires having watched the work, the criteria are wrong), and what is explicitly out of scope.
3. **Context that isn't obvious from the artifacts** — the constraint you know and the worker can't infer.
4. **Where to work** — repo, branch, workspace.
5. **A plan reference** it can pull for the wider picture.

Keep the ask and the spec apart, under separate headings, so the worker can tell whose words are whose. **A reviewer judges the result against the ask.** The spec narrows the ask into work; it cannot add a requirement the ask lacks. A requirement you think the ask is missing is a question for the requester, not an acceptance criterion. A reviewer's falsification brief — the claim to try to break — is spec, not ask.

A dispatch stands alone: the next agent sees only what you put in it.

## Inter-agent handoff

When handing off between agents (sequential), include in the handoff:
1. What was produced (artifacts, PR links, vault notes)
2. What the next agent needs to know (context that isn't obvious from the artifacts)
3. The ask, carried forward unchanged, and the acceptance criteria for the next phase

## You get the final result, not the work

A dispatching agent receives the worker's **final result**; intermediate steps stay inside the worker. Bound the work instead of watching it: give each dispatch a scope small enough that a wrong result is cheap, and acceptance criteria checkable from the returned artifact alone. When a returned result is wrong or incomplete, prefer steering that same worker over dispatching a fresh one where the mechanism supports it: a resumed worker keeps its context, a new one starts cold and repeats the discovery. Where it does not, put the correction and the prior result into the new packet.

Runtime-level failure signalling (exit codes, result-file contracts, retry policy) belongs to the consumer's agent-runtime local skill, not here — it is a property of a specific autonomous runtime, not of dispatch.
