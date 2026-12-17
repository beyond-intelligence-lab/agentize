beyond(1)

# NAME

beyond - open a local research workspace with agent A

# SYNOPSIS

*beyond* [*--repo* _DIR_] [*--workspace* _DIR_] [_TASK_]

*beyond* *--resume* [_GRAPH_]

# DESCRIPTION

Open the local hmz graph console. A new workspace initializes a graph
using graph init on a committed Git root or empty directory. An existing
workspace reopens its bound graph; an explicit conflicting repo is refused.
TASK is one initial console input. Console commands and confirmation rules
are those of hmz-graph(1). Exit with /quit or EOF.

# OPTIONS

*--repo* _DIR_
	Repository for a new workspace; defaults to the current directory.

*--workspace* _DIR_
	Directory containing .beyond.json, created if needed. Defaults to
	a separate local state directory per canonical repository path.

*--resume* [_GRAPH_]
	Open an existing local graph by name or the last graph opened by
	beyond. Never create a graph, unpause it or replay tasks. Exclusive
	with repo, workspace and task.

*-h*, *--help*
	Show help and exit.

# EXIT STATUS

0 on normal exit or help, 1 on startup failure, 2 on usage error,
130 on keyboard interrupt.

# ENVIRONMENT

Uses the local HMZ environment and XDG state directory as in hmz(1).

# FILES

The workspace binding .beyond.json and hmz/beyond/last.json under
local state follow beyond.schema.json. Default workspace directories
live under hmz/beyond/. Graph data and sessions remain in HMZ.

# EXAMPLES

	beyond --repo ./repo --workspace ./experiment
	beyond --resume
	beyond --resume strassen-rsi
