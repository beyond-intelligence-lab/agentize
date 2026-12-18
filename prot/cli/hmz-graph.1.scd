hmz-graph(1)

# NAME

hmz-graph - record research visits and publish verified work

# SYNOPSIS

*hmz graph init* _GRAPH_ _REPO_

*hmz graph configure* _GRAPH_ [*--cuda* _DIR_] [*--gpu* _DEVICE_]
\[*--vram* _MIB_] [*--cpu* _COUNT_] [*--ram* _MIB_] [*--python* _DIR_]

*hmz graph show* _GRAPH_

*hmz graph explore* _GRAPH_ _AGENT_ _MESSAGE_ *--steps* _N_

*hmz graph status* _GRAPH_

*hmz graph console* _GRAPH_ [*--agent* _AGENT_]

*hmz graph steer* _GRAPH_ _MESSAGE_

*hmz graph decide* _GRAPH_ _EDGE_ _DECISION_ _REASON_

*hmz graph history* _GRAPH_

*hmz graph observe* _GRAPH_ _AGENT_ _MESSAGE_ [*--chat* _CHAT_] [*--watch*]

*hmz graph run* _GRAPH_ _AGENT_ _MESSAGE_ *--steps* _N_ [*--chat* _CHAT_]

*hmz graph feedback* _GRAPH_ _POLICY_ [*--conductor* _AGENT_]

*hmz graph questions* _GRAPH_

*hmz graph answer* _GRAPH_ _QUESTION_ _REPLY_

*hmz graph resolve* _GRAPH_ _QUESTION_

*hmz graph recover* _GRAPH_ _JOB_

*hmz graph direct* _GRAPH_ _AGENT_ _MESSAGE_ [*--chat* _CHAT_] [*--allow* _OP_]

*hmz graph visit* _GRAPH_ _NODE_ _GOAL_ [*--via* _EDGE_] [*--after* _VISITS_] [*--from-job* _JOB_]

*hmz graph edge* _GRAPH_ _SOURCE_ _TARGET_ _REASON_ _DECISION_

*hmz graph work* _GRAPH_ _VISIT_ _AGENT_ _TASK_ [*--lock* _RESOURCE_]

*hmz graph verify* _GRAPH_ _VISIT_ _AGENT_ _TASK_

*hmz graph publish* _GRAPH_ _VISIT_

*hmz graph archive* _GRAPH_ _VISIT_

*hmz graph restore* _GRAPH_ _VISIT_

*hmz graph pause* _GRAPH_ [*--visit* _VISIT_]

*hmz graph resume* _GRAPH_ [*--visit* _VISIT_]

# DESCRIPTION

console is a local line-oriented session with A. Natural language reads
graph state and can propose explore, steer, edge, decide, pause, resume,
answer, resolve, archive, restore and publish. Only a separate yes confirms a displayed
write plan. Plans run in order and stop on error without rollback.
Background reports are read-only: after five seconds idle, human decisions
precede failures and blocked decisions, then progress, FIFO within a class.
Console input takes precedence. Exit with /quit or EOF. /usage reports
native cumulative counters by session and totals across console, exploration
plans, decisions and jobs. Context occupancy is separate. Missing provider
data is not zero; A fallback estimates (UTF-8 bytes divided by three,
rounded up per message) are separate from native usage and billing.
Copilot and Codex retain separate foreground and background chats per
graph and agent. Auto-compaction follows the harness settings regardless
of metering. /compact uses the native command (requires advertisement for ACP).
Other agents use local excerpts at 8192 estimated retained tokens or /compact.
Copilot and Codex exploration reuse the planning chat for this graph and agent;
work, independent verification and decision chats remain isolated.
With --json emit one object per output with a text field.
Interactive terminals may preview the foreground reply incrementally,
render Markdown and show activity, tool summaries and graph status.
Previews never authorize or execute actions. Only the complete response
can present a confirmation. Redirected and JSON output omit live frames.

Console read-only views can be requested in natural language or entered
directly without a model call. /help lists commands. /graph shows visits,
edge fan-out and traversal, including deferred and rejected paths.
/pending lists unresolved questions by owner, held visits and outstanding
assignments. /compare V1 V2 compares two distinct existing visits, their
bases, candidates and recorded job outcomes, not inferred performance.
Invalid view arguments are reported locally. Direct views leave a pending
write confirmation intact; they never execute or confirm a plan.
/research shows per-visit job reports, evidence, proposed paths, archive
state and deduplicated patch storage. Metrics are claims, not verification.
/research and /compare show code provenance separately from edges.
Verification may append a final HMZ_MEASURE: JSON line conforming to
graph-measurement.schema.json. Invalid measurements fail the job.
Only current verified candidates with matching protocol and known matching
environment fingerprints are compared on common metric keys. Values are
verification-session reports, not proof of reproduction or improvement.

GRAPH is a daemon-local name of 1-64 ASCII letters, digits, underscores or
hyphens. init uses the committed HEAD of an existing local repository root
or initializes an absent or empty absolute directory on the daemon machine.
The graph owns branch hmz/GRAPH. Do not check out that branch.

configure replaces the profile before the first job only. Returns profile
(string fields including fingerprint). show includes profile, empty when
not configured. Each work or verify on a configured graph reserves CPU
and RAM capacity and, if requested, an exclusive GPU UUID across configured
jobs on this daemon. Insufficient resources, changed tools or hardware,
and conflicting leases are refused before starting a chat. These are
admission limits, not OS isolation. Profiles without a GPU hide CUDA devices.
The baseline commit of each visit supplies optional UTF-8 files
prompts/work.md or prompts/verify.md and docs/memory.md (8192 bytes each),
and up to 64 tracked tool names under tools/. Changes become available on
new visits after publication. Job history includes the resolved prompt,
profile fingerprint and baseline. Unconfigured graphs retain legacy behavior.

visit creates a detached worktree from the graph tip by default, returning its path
and a V-number. Repeating NODE creates a new visit. edge records a path
from a visit or an edge to a node with its reason and decision (selected,
deferred or rejected), returning an E-number. Only selected edges to
NODE may be traversed.

Workers may reply HMZ_RESULT: followed by a JSON object conforming to
research-result.schema.json. Reports are unverified and attached to their
job. Invalid reports fail the job. Up to four proposals per job become
deferred edges, deduplicated by source visit and normalized target. Neither
an exploration conductor nor a worker may approve proposals; use decide
to select a path. Autonomous exploration edges are deferred. Traversing
an edge chain containing proposals requires their human selection.

archive stores a compressed Git binary diff against the visit base and
removes only the detached visit worktree after a verified round trip.
Only idle, completed visits outside active exploration are eligible.
Ignored files, submodules, local commits, divergent staged snapshots
and non-reproducible files are
refused. Git file contents and executable bits are preserved, not staging
state, empty directories or timestamps. restore recreates the worktree.
Both return visit, digest, bytes and storage. Patches are content addressed
and retained across restores. The per-graph limit is 64 MiB of distinct
compressed patches, not Git objects, active worktrees or event history.

work starts a new chat in the visit worktree and waits for its first answer.
Concurrent workers share that directory; use disjoint files. verify takes a
snapshot of tracked and nonignored work after workers finish, then starts
a fresh read-only chat in another checkout. Only a reply whose first line
is PASS followed by a space and the exact commit id accepts the snapshot.
Other replies reject it. Inspect status even on exit 0. publish advances the
graph branch only to that verified commit, rejecting stale bases. A rejected
visit can be worked on and verified again. Nothing is pushed.

pause blocks new visits, work, verification and publication without stopping
open turns. resume lifts it. show returns the compact visit, job and edge
overview. history returns all events in sequence. Answers are JSON objects.

observe and direct give a read-only observer or conductor chat a fresh
summary of visits, edges and jobs, and return chat, answer and result
(an empty object unless a command was executed). Only direct with --allow
can issue a graph action. It accepts one JSON reply with op and params
as for graph.OP without graph or idem. The CLI supplies GRAPH. A missing
or mismatched action is refused. The action is run after the turn.

run authorizes up to N sequential conductor actions (visit, edge, work,
verify, publish or pause), checking the graph between turns. Stops at
pause, done, a pending decision or the limit. Returns chat, answer,
result and steps. Restart with the chat ID to continue. No automatic
retry of failed external actions. Worker and verifier jobs can end their
turn with `HMZ_ASK: question` instead of an answer. This records a waiting
job and frees its resources. feedback chooses the route for new questions:
user waits for answer; b-first asks a fresh read-only conductor session,
falling back to user on failure or abstention; b-only (default) never
escalates. Only a reply beginning `HMZ_ANSWER: ` resolves a B question.
Use questions to inspect pending decisions, resolve to retry B, answer
only for user questions. After a decision the next work or verify of
that visit receives the answer. A verifier decision requires verify next
on the same candidate, not a new snapshot. run can schedule that continuation.
recover marks an orphaned running job failed only after its chat is known
to have stopped; never retries it. show includes feedback and questions.

explore returns a run ID and status immediately. One exploration per graph
runs in the local daemon for at most N conductor turns. Each turn can
propose an edge, decide an unclaimed edge, create a visit, queue work or
verification using the same agent specification, wait for change or finish.
The first visit may be a root; subsequent autonomous visits require a
selected edge. Publication remains manual. Independent assignments may
overlap; pending decisions block only their visit. Outstanding assignments
drain before termination. Paused or blocked queued work waits for release.
An interrupted daemon does not replay assignments. Inspect before restarting.

status returns revision, paused, run, nodes, visits, edges, jobs, questions
and queue. Nodes group visits by name. steer records human guidance for
the active run and invalidates an outstanding plan. decide records selected,
deferred or rejected with a reason, overriding B for future traversal
without undoing existing visits. Both wake a waiting conductor.

# OPTIONS

*--agent* _AGENT_
	Console agent and default conductor (copilot-rsi/gpt-6.1-sol).

*--visit* _VISIT_
	Restrict pause or resume to this visit and branches reached via its
	edges. Nested pauses remain independent. Does not abort running turns.

*--steps* _N_
	Positive conductor turn limit, at most 100.

*--watch*
	Keep observing until interrupted; emit JSON lines on graph changes,
	reusing the chat, checking the revision every two seconds. After
	the initial summary only changed graph records go to the model.

*--after* _VISITS_
	Comma-separated required published visits, checked before checkout.

*--conductor* _AGENT_
	Decision agent. Defaults to the initiating conductor for run or direct,
	otherwise the job's agent.

*--cuda* _DIR_
	Absolute CUDA toolkit root with bin/nvcc and lib64/libcublas.so.
	Requires --gpu. Sets CUDA_HOME, prepends bin and lib64 and disables TF32.

*--gpu* _DEVICE_
	Local NVIDIA index or UUID, pinned as CUDA_VISIBLE_DEVICES by UUID.

*--vram* _MIB_
	Minimum free MiB on the GPU (default 0). Requires --gpu.

*--cpu* _COUNT_, *--ram* _MIB_
	Positive decimal CPU and RAM reservations per job (defaults 1 and 512).

*--python* _DIR_
	Absolute Python environment root with bin/python. Prepends bin to PATH.

*--chat* _CHAT_
	Continue the role's chat instead of creating one. Its agent is retained.

*--allow* _OP_
	Authorize one visit, edge, work, verify, publish, pause or resume.

*--from-job* _JOB_
	With --via, fork the immutable candidate of a verified or rejected
	verify job in this graph. Record from_job, base and shared (tip at
	creation). Neither verdict nor metrics transfer. Publication requires
	new verification, unchanged shared tip and fast-forward ancestry.

*--via* _EDGE_
	Record a traversal.

*--lock* _RESOURCE_
	Refuse concurrent work holding the same graph-wide resource.

*--json*, *--daemon* _NAME_, *--no-color*
	As in *hmz*(1).

# EXIT STATUS

As in *hmz*(1).

# ENVIRONMENT

As in *hmz*(1).

# FILES

Console memory, estimated totals, cursor and pending reports persist in
the local state directory under hmz/console/GRAPH.json (console.schema.json).

The graph branch holds shared code, docs/ and tools/. Detached worktrees
are kept in .hmz-graph-GRAPH beside REPO. History is kept under the
daemon's state directory.

# EXAMPLES

	hmz graph init demo /tmp/example-research
	hmz graph visit demo baseline "Document the baseline"
	hmz graph work demo V1 claude/sonnet "Write docs/baseline.md"
	hmz graph verify demo V1 claude/sonnet "Check baseline accuracy"
	hmz graph publish demo V1
