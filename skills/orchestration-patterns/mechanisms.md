# Orchestration mechanisms

Notes for the three ways a dispatch can run. The contract and the judgment in [SKILL.md](SKILL.md) are the same under each; only how a worker starts, is isolated, is steered and is recorded changes.

## Harness subagents (standalone default)

Every harness Crew supports converges on parent-spawns-typed-children with isolated context and structured results. Peer-to-peer messaging between agents is either absent or scoped to one runtime, so designs that assume a swarm will not port. Look these up before relying on them; the table is a point-in-time snapshot and the harnesses move.

| Need | Claude Code | pi.dev | Codex |
|---|---|---|---|
| Dispatch a worker | subagent dispatch; `workflows/` for scripted fan-out | `workflowScript` — `runs.run(key, {agent, task})` | `spawn_agent(role)` from `.codex/agents/*.toml` |
| Fan out and await | `pipeline()` / parallel dispatch | `runs.all([...])` — every child settles, ordered outcomes | parallel `spawn_agent` + `wait_agent` |
| Isolate a writer | `isolation: worktree` (**base defaults to the repo default branch, not parent HEAD**) | `worktree: true` | per-role `sandbox_mode` |
| Correct mid-run | `SendMessage` (auto-resumes, full history retained) | `steer` / `follow_up` | `followup_task` |
| Stop | `TaskStop` (by spawned name) | — | `interrupt_agent` |
| Inspect what's running | sibling roster (**snapshot at spawn time**, later agents are invisible) | `subagent_wait` `details.completions` | `list_agents`, `/agent` |
| Gate on a check | acceptance criteria in the dispatch | `gate: "<command>"` | acceptance criteria in the dispatch |
| Carry state across dispatches | the plan store | mission `state.get/set` | the plan store |

**Where a harness gives you a primitive, use it:** a scripted fan-out that awaits its children is more reliable than prose telling an agent to remember to wait. Where it does not, the judgment in SKILL.md still applies.

**Worktree isolation is a subagent detail.** On Claude Code, `isolation: worktree` branches from the repo's *default branch*, not the parent's HEAD (`worktree.baseRef: "fresh"`). Dispatching mid-plan therefore silently loses the plan's in-progress work unless you set `baseRef: "head"`. On pi use `worktree: true` on the run; on Codex set `sandbox_mode` per role.

## A host's team of agents

A supervising host (a fleet tool that runs each worker as its own process, possibly in its own copy of the repository) is the mechanism when your task contract names one. What changes:

- **Dispatch:** request a worker by role through the host's dispatch seam, passing the dispatch packet. Do not start harness subagents beside it.
- **Isolation, steering and stopping:** the host owns them. Do not create worktrees or branches the host did not assign.
- **Records:** when the host keeps records, plans, decisions and results live there; otherwise they stay in the project's plan store, and each dispatch packet carries the plan's reference there. The host's reporting contract governs either way.
- **Review:** when the host's delivery pipeline reviews each change, that is the review; add none. When the host dispatches but reviews nothing, request a Reviewer through its seam before anything ships; its packet, like every dispatch, carries the ask and the plan's reference.
- **Role as persona:** a host's worker may be told to act as a Crew role. It then does the work itself and starts helpers only when the requester's own words in the task ask for them. A host's instructions can forbid helpers, but they cannot by themselves permit one (see "Acting as a worker" in each role).

## Inline

With no dispatch available, the session applies each role's discipline in turn: plan, implement, then review as a separate pass with the ask in front of it. Lead edits nothing, inline included: it plans, takes the read-only roles (research, diagnosis, and review once the change exists), and hands the implementation back to the operator as a plan. Say that the work ran inline, keep the same acceptance criteria, and escalate the same deltas.
