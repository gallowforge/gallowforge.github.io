# An agent's notes go stale. Make every fact prove itself.

*A coding agent's notes are written once and trusted from then on, while the project they describe keeps changing, so I built a memory in which each fact is stored with the check that proves it and is proved again before the agent gets it back.*

## A note that was true when it was written

Holdfast ships with a demo: a pretend project called atlas, the machine it runs on, and a memory of thirteen facts about it. Beside the memory sits an ordinary notes file, and one of its lines reads "The API listens on port 8080." I stopped the API with the demo's own switch, told nobody, and asked the question an agent would ask at the start of its next session. The ledger is a web page, so here it is through the page's local API, which wants a header that a page on another site cannot send. `holdfast` is the binary built from the public repository.

```console
$ holdfast serve --demo &
The ledger is open at http://127.0.0.1:7878  (Ctrl+C to close it)
$ ask() { curl -s -H 'X-Holdfast: 1' -d "$2" 127.0.0.1:7878/api/$1; }
$ ask flip '{"id":"api"}' | jq -r '.result.switches[0].what'
nothing listens on localhost:8080
$ ask recall '{"query":"api port"}' | jq -r .result.text
4 facts: 2 broken, 1 blocked, 1 holds.

BROKEN    f-7k2m9x  The API listens on port 8080
          proof failed: localhost:8080 does not accept connections: connection refused · checked just now · it last held 7m ago
          check: port localhost:8080
BROKEN    f-c4hd8p  The health endpoint answers 200 with ok
          proof failed: http://localhost:8080/healthz did not answer: connection refused · checked just now · it last held 7m ago
          check: http 200 http://localhost:8080/healthz ok
[...]

BROKEN: this was true once and is not now. Do not rely on it. If you find out what is true now, remember that with replaces set to the old id.
[...]
```

The notes file still says port 8080, and nothing in it can say otherwise. The memory answers with two facts that no longer hold, and with what each check found: the port refuses connections, and the health endpoint does not answer. This is the demo's page after the same switch.

![The Holdfast ledger for the demo project atlas after its API was stopped. The headline reads 2 facts are no longer true. Two facts are struck through, each with what its check found: localhost:8080 does not accept connections, and the health endpoint did not answer. On the right, a notes file still says the API listens on port 8080, marked as no longer true, and Holdfast answers the same question with BROKEN.](figure-1)

## Why notes drift

A notes file is text that gets loaded into the agent's context. Claude Code's documentation, for one, says its `CLAUDE.md` files are read [at the start of every session](https://code.claude.com/docs/en/memory), and the same page advises reviewing them periodically to remove outdated instructions. That review falls to a person because the file has no link to what it describes. Stopping a service, raising a version or renaming a Makefile target changes the project and leaves every sentence about it as it was.

The age of a line does not help. A line written long ago can be right, and one written an hour ago can be wrong. What decides it is whether the thing changed, and the notes do not record how to find that out.

You can check this without any tool. Open the notes your agent keeps for a project you work on, take each line that names a port, a version, a path or a command, and test it by hand. Every line that fails was true on the day it was written.

## A fact is stored with its check

In Holdfast a fact is one sentence plus one line that says how to test it. "The API listens on port 8080" is stored with `port localhost:8080`. "Go is pinned to 1.24" is stored with `contains go.mod "go 1.24"`. There are ten kinds of check. Five read files: `file`, `contains`, `matches`, `unchanged` and `fresh`. Three use the network: `http`, `port` and `dns`. Two run a program: `cmd` and `says`. Any of them can start with `not` to assert the opposite.

The check is a gate in two places. When a fact is stored, the check runs first, and a fact whose check fails is refused. When a fact is recalled, the check runs again before the fact is returned. File checks run on every recall. An answer from the network or from a command is reused for up to 30 seconds. The `verify` tool reuses nothing.

That gives the loose word "stale" two exact meanings. A fact whose check ran and failed is BROKEN: it was true once and is not now. A fact that cannot be tested is kept as a note, marked UNPROVEN, and it turns STALE when it outlives its time to live, which is 30 days unless you set another. The other two statuses are HOLDS, and BLOCKED for a check that was not allowed to run. A fact whose check does not finish inside the 12 seconds a recall gives all its checks is never reported as HOLDS: one that held before is labelled TIMED OUT.

Two choices shaped this. The first is that a check is a line in a small grammar and not a script. I rejected letting a fact carry a shell command, because the agent writes the checks, and a memory that runs whatever it is handed becomes a way around the agent's own permissions. A check is parsed into a structure and never passed to a shell. What it may touch is set by a policy file that starts with the project folder and this machine, and none of the agent's tools can widen it. A check outside the policy is not run. Its fact is shown as BLOCKED, with the line a person would type to allow it.

The second is that proof happens at the moment of use. I rejected giving every fact an expiry date, because age is the wrong signal. I rejected a scheduled scan too, because a scan is only as current as its last run. Expiry is kept for the notes, which have nothing better.

An agent reaches the memory through the Model Context Protocol. Its client starts `holdfast mcp` as a subprocess and exchanges JSON-RPC messages with it, one per line, over standard input and output: the protocol's [stdio transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports). The server offers four tools: `remember`, `recall`, `verify` and `retract`. It answers clients that open with the [`initialize` handshake](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle), and clients on the revision that [has no handshake](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning) and names the protocol version in every request. A refused `remember` comes back as a tool result with `isError` set. The specification keeps that form for [errors a model can read and correct](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).

## How it is proven

`make verify` runs every step of the CI workflow's main job. CI adds the Go tests on macOS and on the oldest Go the module allows. These counts are from a fresh clone of the public repository.

```console
$ go test ./... -v | grep -c '^=== RUN'
1698
$ make page-test | grep -e 'Test Files' -e 'Tests'
 Test Files  4 passed (4)
      Tests  37 passed (37)
$ HOLDFAST_BIN=$PWD/bin/holdfast go test -count=1 -v ./e2e | grep -e '^---' -e '^ok'
--- PASS: TestAClientInstallsTheBundle (0.60s)
--- PASS: TestAPersonAtTheCommandLine (0.03s)
--- PASS: TestAnAgentOverThePipe (0.02s)
--- PASS: TestAnAgentWithoutAHandshake (0.01s)
--- PASS: TestFactsTravelAndProofStaysHome (0.01s)
--- PASS: TestTheLedgerAnswersOnlyItsOwnPage (0.06s)
ok  	github.com/gallowforge/holdfast/e2e	0.746s
```

The Go figure is 541 test functions, 613 named sub-cases, and 5 fuzz targets whose 539 seed inputs run as cases. The six scenarios at the end drive the built binary from outside. `TestAPersonAtTheCommandLine` stores a fact, changes the file under it, and fails unless the very next recall says BROKEN and `holdfast check` exits 1. `TestAnAgentOverThePipe` is a client of the suite's own. It starts `holdfast mcp`, does the handshake, requires the tool list to be exactly those four, and proposes three checks outside the policy. It fails if one of them comes back as anything but BLOCKED, or if the file the blocked command would have created exists.

The protocol can be driven by hand as well. This is a whole session in bash, one request and one reply at a time, with the file changed in the middle.

```console
$ mkdir atlas && cd atlas
$ printf 'module example.com/atlas\n\ngo 1.24\n' > go.mod
$ holdfast init
[...]
$ coproc MCP { holdfast mcp; }
$ rpc() { echo "$1" >&"${MCP[1]}"; read -r reply <&"${MCP[0]}"; }
$ rpc '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"by-hand","version":"1"}}}'
$ jq -c '.result | [.protocolVersion, .serverInfo.name]' <<< "$reply"
["2025-11-25","holdfast"]
$ echo '{"jsonrpc":"2.0","method":"notifications/initialized"}' >&"${MCP[1]}"
$ rpc '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
$ jq -c '.result.tools | map(.name)' <<< "$reply"
["remember","recall","verify","retract"]
$ call() {
>   rpc "$(printf '{"jsonrpc":"2.0","id":%s,"method":"tools/call",' "$1"
>          printf '"params":{"name":"%s","arguments":%s}}' "$2" "$3")"
>   jq -r '.result.content[0].text' <<< "$reply"
> }
$ call 3 remember '{"claim":"Go is pinned to 1.25","check":"contains go.mod \"go 1.25\""}'
the check fails right now, so this is not a fact yet: go.mod does not contain "go 1.25". Correct the claim or the check; or, to record that something is not so, start the check with "not".
$ jq -c '.result.isError' <<< "$reply"
true
$ call 4 remember '{"claim":"Go is pinned to 1.24","check":"contains go.mod \"go 1.24\""}'
Stored, and proved just now.

HOLDS     f-9sacsp  Go is pinned to 1.24
          proof: go.mod contains "go 1.24" (line 3) · checked just now
$ printf 'module example.com/atlas\n\ngo 1.25\n' > go.mod
$ call 5 recall '{"query":"which go version do we use"}'
1 fact: 1 broken.

BROKEN    f-9sacsp  Go is pinned to 1.24
          proof failed: go.mod does not contain "go 1.24" · checked just now · it last held just now
          check: contains go.mod "go 1.24"

BROKEN: this was true once and is not now. Do not rely on it. If you find out what is true now, remember that with replaces set to the old id.
$ exec {MCP[1]}>&-; wait $MCP_PID; echo $?
0
```

A guess was refused, a true fact was stored, the project changed, and the next question came back BROKEN with the reason.

## Limits

- A check proves what it tests and nothing more. `port localhost:8080` proves that something accepts connections there, not that it is your API.
- HOLDS on a network or command check can be up to 30 seconds old. Its line then gives that age: `checked just now` is kept for a check that ran in the call. In the demo, a recall made just before the API stopped and another made just after both answered HOLDS, the second with `checked under 1s ago`. A third, 31 seconds later, answered BROKEN.
- Recall matches words. There is no model and no embedding, so `database` does not find a fact that says only `Postgres`.
- A fact that cannot be tested stays a note. Holdfast marks it and lets it expire. It does not prove it.
- The transport is stdio only. The server is tested by the suite's own client over a real pipe, and by hand as above. No third-party agent client runs in CI, so nothing here proves a session with Claude Code, Cursor or Codex CLI. Their setup lines in the documentation follow each vendor's documentation.
- Linux and macOS only. CI runs the tests on Linux amd64 and macOS arm64. The linux/arm64 and darwin/amd64 binaries are cross-compiled and not run. Every session in this article ran on Linux amd64.
- An agent that has a shell can edit the policy file. The policy keeps the memory from being a way around the agent's permissions. It is not a sandbox.

## Try it

The [live demo](https://gallowforge.dev/holdfast/) runs in a browser tab and installs nothing. Building it needs Go 1.24 or newer, Node 22 or newer and `make`.

```console
$ git clone https://github.com/gallowforge/holdfast.git && cd holdfast
$ make
[...]
$ bin/holdfast serve --demo
The ledger is open at http://127.0.0.1:7878  (Ctrl+C to close it)
$ make verify
[...]
verify: every check passed
```

The source, the check reference and the policy rules are at [github.com/gallowforge/holdfast](https://github.com/gallowforge/holdfast).
