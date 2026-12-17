hmz-graph(1)

# NAME

hmz-graph - record research visits and publish verified work

# SYNOPSIS

*hmz graph init* _GRAPH_ _REPO_

*hmz graph configure* _GRAPH_ [*--cuda* _DIR_] [*--gpu* _DEVICE_]
\[*--vram* _MIB_] [*--cpu* _COUNT_] [*--ram* _MIB_] [*--python* _DIR_]

*hmz graph show* _GRAPH_

*hmz graph history* _GRAPH_

*hmz graph observe* _GRAPH_ _AGENT_ _MESSAGE_ [*--chat* _CHAT_] [*--watch*]

*hmz graph run* _GRAPH_ _AGENT_ _MESSAGE_ *--steps* _N_ [*--chat* _CHAT_]

*hmz graph feedback* _GRAPH_ _POLICY_ [*--conductor* _AGENT_]

*hmz graph questions* _GRAPH_

*hmz graph answer* _GRAPH_ _QUESTION_ _REPLY_

*hmz graph resolve* _GRAPH_ _QUESTION_

*hmz graph recover* _GRAPH_ _JOB_

*hmz graph direct* _GRAPH_ _AGENT_ _MESSAGE_ [*--chat* _CHAT_] [*--allow* _OP_]

*hmz graph visit* _GRAPH_ _NODE_ _GOAL_ [*--via* _EDGE_] [*--after* _VISITS_]

*hmz graph edge* _GRAPH_ _SOURCE_ _TARGET_ _REASON_ _DECISION_

*hmz graph work* _GRAPH_ _VISIT_ _AGENT_ _TASK_ [*--lock* _RESOURCE_]

*hmz graph verify* _GRAPH_ _VISIT_ _AGENT_ _TASK_

*hmz graph publish* _GRAPH_ _VISIT_

*hmz graph pause* _GRAPH_

*hmz graph resume* _GRAPH_

# DESCRIPTION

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

visit creates a detached worktree from the graph tip, returning its path
and a V-number. Repeating NODE creates a new visit. edge records a path
from a visit or an edge to a node with its reason and decision (selected,
deferred or rejected), returning an E-number. Only selected edges to
NODE may be traversed.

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

# OPTIONS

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

The graph branch holds shared code, docs/ and tools/. Detached worktrees
are kept in .hmz-graph-GRAPH beside REPO. History is kept under the
daemon's state directory.

# EXAMPLES

	hmz graph init demo /tmp/example-research
	hmz graph visit demo baseline "Document the baseline"
	hmz graph work demo V1 claude/sonnet "Write docs/baseline.md"
	hmz graph verify demo V1 claude/sonnet "Check baseline accuracy"
	hmz graph publish demo V1
