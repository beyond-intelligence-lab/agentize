# Humanize _(hmz)_

![Humanize](https://socialify.git.ci/humanfia/humanize/image?description=1&font=Raleway&forks=1&issues=1&logo=https%3A%2F%2Fraw.githubusercontent.com%2Fhumanfia%2Fhumanize%2Frefs%2Fheads%2Fmain%2Fdocs%2Fpublic%2Flogo.svg&name=1&owner=1&pattern=Circuit+Board&pulls=1&stargazers=1&theme=Auto)

The agent flow system for token maxxing.

Humanize is infrastructure, not a flow. A flow is a Python program that says what to ask and of
whom; Humanize is what it runs on. It schedules the many different nous a flow asks for -- a
nous is a harness, an account, a model and an effort -- gives each agent an environment to work
in, on this machine, over SSH, in a container or on a cluster, holds the whole run to one
budget, and keeps the record it can be resumed and traced from.

## Background

Where Humanize is going, which is not a measurement of where it is: one flow driving a million
agents in a million environments for a month, on one task. A task of that size is not
done by one model in one session, so what Humanize is built around is the scheduling: many
different nous, with retries and fallback from one to the next, on as many machines as the work
needs. It ships no flow of its own.

## Install

### Humanize Desktop

Humanize Desktop is the page of `hmz web` in a window of its own. Download it from the
[latest release](https://github.com/humanfia/humanize/releases/latest):
`humanize-<version>-macos-universal.dmg` on macOS, where you install Humanize CLI as below
too, or `humanize-<version>-windows-x64-setup.exe` on Windows, where the app installs `hmz`
itself, in WSL 2 (`wsl --install`).
[Install and update](https://humanfia.ai/humanize/user/install) says how to open it the
first time.

### Humanize CLI

Humanize CLI needs Python 3.13 or newer, [uv](https://docs.astral.sh/uv/), and a coding agent
CLI you are signed in to, such as Claude Code or Codex.

```sh
uv tool install --python '>=3.13' hmz
```

Three backends need a package of their own: `[dsh]` for DeepSeek Harness, `[kimi]` for Kimi
Code, `[litellm]` for litellm, `[all]` for all three.

```sh
uv tool install --python '>=3.13' 'hmz[all]'
```

`hmz update` moves it to the newest release, keeping the extras it was installed with.

Or run it without installing, from a copy uv caches -- `@latest` asks for the newest release:

```sh
uvx --python '>=3.13' hmz@latest
uvx --python '>=3.13' --from 'hmz[all]' hmz web
```

## Usage

Open the terminal interface in a repository, on a chat with your coding agent; `$<flow>` or
`/flow <flow> <task>` starts a flow from there, and `/chat` comes back to the chat:

```sh
hmz
```

Or open every epic on this machine in a browser:

```sh
hmz web
```

Or say one thing to an agent from your shell:

```sh
hmz chat start -a claude/claude-opus-5:high "What does this repository do?"
```

Humanize ships no flow: install one from the official
[flowverse](https://github.com/humanfia/flowverse) in `/flow`, under **Flowverses**, or write
your own in `.hmz/flows/` with Python and an `hmz.toml` manifest. Use `@local/<id>` for
a project flow. To run the installed `ralph_loop` from your shell with a budget:

```sh
hmz exec -f ralph_loop -a agent=claude/claude-opus-5:high -p budget.cost=5 "Make the tests pass"
```

Or name a version by its repository and tag, with nothing installed:

```sh
hmz exec -f git+https://github.com/humanfia/flows@ralph_loop-v0.2.0#ralph_loop \
    -a agent=claude/claude-opus-5:high -p budget.cost=5 "Make the tests pass"
```

A flow's environments can be put on another machine with `-e`: an ssh host, a docker container,
a Slurm job, or any [env driver](https://humanfia.ai/humanize/builder/env-drivers) installed
with `hmz env-drivers install`.

Or teach your coding agents the `hmz` command line, as a skill in each one's own folder:

```sh
hmz skill add
```

Agents run with approvals bypassed, so start in a scratch repository. The
[documentation](https://humanfia.ai/humanize/) starts with a
[first task in the terminal](https://humanfia.ai/humanize/tutorials/first-task-terminal).

### Local research graphs

Run `beyond` at a committed Git root or in an empty directory to talk to A.
Use `beyond "your first task"` to start with a message, or
`beyond --repo ./project --workspace ./experiment` to choose a workspace.
The default is one workspace per repository under HMZ local state. An
explicit workspace stores only `.beyond.json`; graph history and sessions
stay in HMZ. Reopen with `beyond --workspace ./experiment`, `beyond --resume`
(last opened), or `beyond --resume GRAPH` (including existing HMZ graphs).
Reopening does not unpause research or replay tasks. Use `/quit` to leave.

In an interactive terminal A previews streamed text when available, then
renders the final reply as Markdown. The prompt shows B's state, running
jobs and context usage when reported. Press **Ctrl+T** at the prompt to
toggle the last eight tool titles without submitting your input. Proposed
writes always stay visible and require `yes`. Piped and JSON output omit
the temporary frames.

Run `beyond doctor` to check the local daemon and launch a read-only sandbox
without invoking a model or opening a workspace. On Linux, new controllers
prefer a compatible `bwrap` (bubblewrap 0.5+) in the Python environment's
`bin` directory. Otherwise they use system discovery. If the probe reports
an old version, install a compatible bubblewrap and let existing controllers
exit when idle before retrying. This probe does not test Copilot sign-in.

Open `hmz graph console GRAPH` for an existing local graph (default agent
`copilot-rsi/gpt-6.1-sol`, override with `--agent`). Ask A about the graph
or tell it to guide B. The console shows proposed actions in order with
their scope, arguments and planning limits. Type `yes` to execute or `no`
to cancel. For machine-readable output use `hmz graph console GRAPH --json`.
Ask A to show the graph, list pending decisions or compare visits. For
the same views without a model call, enter `/graph`, `/pending` or
`/compare V1 V2`. `/help` lists the controls. You can inspect these views
while a write plan awaits confirmation.
In an interactive terminal, `/graph` shows B's step budget, pending reviews
and the research tree. Each visit separates code provenance and recent jobs
from outgoing paths. Failed assignments appear even if no job started.
Use `/pending` for decision details. Redirected output stays compact.
`/research` shows self-reported metrics, evidence, hypotheses and compressed
storage. A worker may return `HMZ_RESULT:` followed by JSON matching
`prot/daemon/schemas/research-result.schema.json`. At most four proposals
per job become deferred edges. Select them explicitly before traversal.
Use `hmz graph archive GRAPH VISIT` on an idle completed visit to verify
and save a binary patch before releasing its worktree; `hmz graph restore
GRAPH VISIT` restores Git file content, not staging or timestamps. Remove
ignored build products yourself first. The 64 MiB quota covers distinct
compressed patches only, not repository objects, checkouts or graph history.

To branch from an unpublished candidate, use e.g. `hmz graph visit demo
fusion "Fuse transforms" --via E2 --from-job J3`. The selected edge must
target `fusion`; the job must be a completed verification in this graph.
Even rejected candidates can seed experiments. Omitting `--from-job` uses
the shared tip. Children start unverified. Publishing requires a fresh
verification and a fast-forward from the unchanged shared tip.

A verification session that actually measured the candidate can append
`HMZ_MEASURE: {"protocol":"FP32 v1 median ms","evidence":"trace #7","metrics":{"median_ms":12.5}}`
as its last line after the verdict. `/research` shows the source job and
measurement; `/compare V2 V3` pairs common metrics only on matching protocols
and known matching environment fingerprints for current verified commits.
These remain session reports, not independent proof of the underlying data.
After five idle seconds the terminal reports human questions, failures,
then progress. `/usage` distinguishes native Copilot counters, context
occupancy and fallback estimates. Copilot and Codex keep separate A chats
and a planning chat per graph and agent. Their own harness settings govern
auto-compaction, even without counters. `/compact` requests native foreground
compaction. Other agents use local excerpts at 8192 estimated retained tokens.
`/quit` leaves B running. Local memory and pending notices survive exit.

Use `hmz graph` on a machine with Git and CogAnchor. Each visit has a detached
worktree. Work and verification use separate chats; verification reads a frozen
commit, not the worker's live directory. The graph branch shares code, `docs/`
and `tools/` across subsequent visits. Only committed input is used.

Before the first job, pin a local profile with e.g.
`hmz graph configure demo --cuda /usr/local/cuda-12.4 --gpu 0 --vram 8192 --cpu 4 --ram 8192`.
The daemon resolves the GPU to its UUID, disables TF32 for CUDA jobs,
checks the toolchain fingerprint and reserves capacity for both work and
verification. `--python /absolute/venv` selects a Python environment.
Reservations coordinate configured jobs on this daemon, not external processes.
Configured jobs receive the visit baseline's `prompts/work.md` or
`prompts/verify.md`, `docs/memory.md` (each at most 8192 bytes), and the
first 64 tracked tool names. Review and publish edits before new visits use them.

```sh
repo=$(mktemp -d)
graph=demo-$$
agent=claude/claude-haiku-4-5
hmz graph init "$graph" "$repo"
hmz graph visit "$graph" baseline "Add an addition example"
hmz graph work "$graph" V1 "$agent" "Write tools/add.py printing 2+3 and document it in docs/result.md"
hmz graph verify "$graph" V1 "$agent" "Independently check that the script prints 5 and the docs agree"
# Check for status verified before publishing.
hmz graph publish "$graph" V1
git -C "$repo" ls-tree -r "hmz/$graph"
hmz graph edge "$graph" V1 extend "Try a second example" selected
hmz graph visit "$graph" extend "Extend the verified example" --via E1
hmz graph show "$graph"
hmz graph history "$graph"
```

For Copilot, add `copilot --acp` as a [custom CLI](https://humanfia.ai/humanize/user/gateways#add-a-cli-that-speaks-acp)
named `copilot` and use `copilot/MODEL` with a model your CLI supports.
The ACP adapter excludes Copilot's untagged connector startup notice from
the reply. Verification still requires `PASS <commit>` on the first line.
`hmz graph observe "$graph" "$agent" "What is blocked?"` gives A the current
summary. `hmz graph direct "$graph" "$agent" "Verify V1 and check the result is 5" --allow verify`
lets B launch a separate verifier instead of calling `graph verify` yourself.
Without `--allow` the conductor only replies. Continue either conversation
with `--chat CHAT` to refresh the summary on each turn.
`hmz graph observe "$graph" "$agent" "Report changes" --watch` checks for
changes every two seconds and calls the observer only on a new revision.
`hmz graph run "$graph" "$agent" "Improve the baseline" --steps 6`
authorizes up to six conductor turns, including verified publication.
Require published prerequisites with `visit ... --after V1,V2`.

For asynchronous exploration use the local daemon instead of `run`:

```sh
hmz graph explore "$graph" "$agent" "Propose two paths from V1, then wait for my choice" --steps 12
hmz graph status "$graph" --json
hmz graph decide "$graph" E1 selected "Try this path first"
hmz graph steer "$graph" "Follow E1, measure the result, verify and finish"
```

Use actual edge IDs from `status`. `explore` returns immediately. Only the
conductor and observer are specialized; queued jobs use the same agent spec
in fresh sessions. The turn limit counts conductor calls, not job calls.
`pause GRAPH --visit V2` holds that branch without interrupting open turns;
`resume GRAPH --visit V2` releases it. `status` needs no model. A stopped
daemon leaves interrupted runs for inspection, not automatic replay.
Publication is manual: check `verified` and use `hmz graph publish GRAPH VISIT`.

Workers and verifiers can reply `HMZ_ASK: ...` to release resources and
request a decision. `hmz graph feedback "$graph" b-only --conductor "$agent"`
keeps decisions with B (default); `b-first` escalates abstentions to the user,
and `user` goes straight to the user. Use `hmz graph questions "$graph"`,
`hmz graph resolve "$graph" Q1` to retry B or `hmz graph answer "$graph" Q1 "Use FP32"`
for a user question. Decisions are included in subsequent jobs on that visit.
After a verifier asks, repeat `verify` to check the same frozen commit,
even if the original worktree has changed.
`hmz graph recover "$graph" J1` marks a stopped orphan failed without
replaying side effects. Copilot ACP can use `GITHUB_COPILOT_TOKEN` exported
in the daemon's startup environment when `COPILOT_GITHUB_TOKEN` is absent.
`hmz graph pause` blocks new work; use `hmz chat stop CHAT` for a running
turn. Concurrent workers in a visit must edit disjoint files or use the same
`--lock NAME` (busy requests are refused). Keep `hmz/GRAPH` unchecked out.
If another visit has published, start a fresh visit and reverify against
the new base. Worktrees and events are retained locally.

## Contributing

Pull requests are welcome: the organization's [contributing
guide](https://github.com/humanfia/.github/blob/main/CONTRIBUTING.md) says how to propose one,
and the [Maintainer Guide](https://humanfia.ai/humanize/maintainer/) how to set
up a checkout and run the checks. The code follows
[`prot/`](https://github.com/humanfia/humanize/tree/main/prot), which states every interface of
each part of Humanize in the standard spec of its kind, and what each part touches outside
itself in `effects.yaml`. Report a bug or request a feature through the [issue
forms](https://github.com/humanfia/humanize/issues/new/choose), and report a vulnerability
privately, as the organization's [security
policy](https://github.com/humanfia/.github/blob/main/SECURITY.md) says. Everyone taking part
follows the [Code of
Conduct](https://github.com/humanfia/.github/blob/main/CODE_OF_CONDUCT.md).

## License

Apache-2.0 &copy; Humanfia
