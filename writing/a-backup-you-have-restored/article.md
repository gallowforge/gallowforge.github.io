# A backup is not a backup until you have restored it

*A server left alone for months fails quietly in two ways, an archive that restores nothing and an alert that was muted, and each has a rule that can be tested.*

## An archive that lists fine and restores nothing

Here is a backup job that looks reasonable: archive the application's database file every night. I ran it against a SQLite database in write-ahead mode while another process held it open, as a running app does.

```console
$ sqlite3 vault.db 'PRAGMA journal_mode=WAL; CREATE TABLE users(id)'
wal
$ (echo "INSERT INTO users VALUES (1), (2);"; sleep 60) | sqlite3 vault.db &
$ sleep 1; sqlite3 vault.db 'SELECT count(*) FROM users'
2
$ tar -czf vault.tar.gz vault.db && tar -tzf vault.tar.gz
vault.db
$ mkdir restored && tar -xzf vault.tar.gz -C restored
$ sqlite3 restored/vault.db 'PRAGMA integrity_check'
ok
$ sqlite3 restored/vault.db 'SELECT count(*) FROM users'
0
```

The live database has two rows. The archive exists, `tar` lists its member, the restored file passes SQLite's integrity check, and the table is empty. No step exits with an error, so the job reports success every night until the night someone needs the rows.

The second quiet failure is on the alerting side. A check that works, and reports the same problem on every run, sends the same message every time. Someone who has received two hundred copies mutes the channel, and a muted channel does not carry the next problem either.

## Why each one happens

In write-ahead mode SQLite appends committed transactions to a second file beside the database and moves them into the main file later. Its documentation says: "The WAL file is part of the persistent state of the database and should be kept with the database if the database is copied or moved" ([Write-Ahead Logging](https://www.sqlite.org/wal.html)). The two rows were committed, but they lived in `vault.db-wal`, and the job archived only `vault.db`. A copy taken in the middle of a write can be worse than stale: SQLite lists [a backup made while a transaction is active](https://www.sqlite.org/howtocorrupt.html#_backup_or_restore_while_a_transaction_is_active) among the ways to corrupt a database.

Each check in that session answered a narrower question than "can I restore this". That the archive exists proves a file was created. The listing proves the archive can be read, and names its members. The [integrity check](https://www.sqlite.org/pragma.html#pragma_integrity_check) proves that the pages form a consistent database, and an empty table is consistent. The reverse case exists too: a database can answer every count while some of its pages belong to nothing, and only the integrity check sees that.

A check that runs every five minutes and reports each time sends 288 messages a day. The public ntfy.sh service has [a daily message limit of 250](https://docs.ntfy.sh/publish/#limitations), so the repeats can use up the allowance a different alert needs. Google's SRE book gives the human side: "Every page should be actionable", and "I can only react with a sense of urgency a few times a day before I become fatigued" ([Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/)).

## What counts as a backup

[homelab](https://github.com/gallowforge/homelab) is a repository that keeps a home server as code: seven container stacks, the host scripts and timers around them, and tests. Its first rule is that a backup counts only after it is verified and after it has been restored.

Verified, every night. `homelab-backup` does not copy a database file. It uses SQLite's [online backup](https://www.sqlite.org/backup.html), which reads through the database engine and so includes what is still in the write-ahead file:

```console
$ sqlite3 vault.db '.backup copy.db'
$ sqlite3 copy.db 'PRAGMA integrity_check; SELECT count(*) FROM users'
ok
2
```

It then runs `PRAGMA quick_check` on the copy, counts the rows of one named table, reads the archive's member list back, and requires the members that matter, such as the vault's signing key. The archive keeps a temporary name until all of this has passed, so a final name means verified. Only then are older archives pruned, and never the newest three. A set that fails keeps everything it had.

Restored, every week. `homelab-restore-drill` restores the newest archive of every set into RAM and proves something specific for each kind of data:

- **A SQLite database**: the full `integrity_check`, then the row count of the named table, printed beside the live count. A copy with no rows while the live table has rows is a failure.
- **A key file**: identical to the live file, byte for byte. Vaultwarden [signs login tokens with its key](https://github.com/dani-garcia/vaultwarden/wiki/Backing-up-your-vault), so a restore without it logs every user out.
- **The repository**: it travels as a [git bundle](https://git-scm.com/docs/git-bundle). The drill clones the bundle, and its HEAD must be the live HEAD or an ancestor of it.
- **A folder of files**: it extracts, the required members are present, and a named file contains an expected line.

![A terminal session: a backup run that verifies seven sets, then a restore drill that passes all seven and says what it proved for each](figure-1)

A PASS line says what was proven, so "7 passed" is never the only evidence. The alternative I rejected is the cheap one: trust the job's exit status and the archive's size. The opening case passes both.

## One problem, one alert, one all-clear

Every alert carries a key that names the incident, and the notifier keeps a small state file for each key. The same key again is suppressed until its repeat interval has passed, 20 hours for the daily health check. When the check is healthy again, one all-clear goes out, and only if the alert had reached the endpoint. A healthy run sends nothing.

```console
$ chmod 644 couchdb/.env                 # a secret file becomes readable by everyone
$ homelab-health
[...]
PROBLEM [guards/high] Stack secrets readable by other accounts: couchdb/.env (644). They must be mode 600
homelab-notify: sent prio=high key=health-guards title="homelab: guards" http=200 attempts=1
1 problem(s) in 1 of 17 categories
$ homelab-health                         # still wrong: no second alert
[...]
homelab-notify: suppressed key=health-guards title="homelab: guards" (already sent 0 min ago; repeat every 20h)
1 problem(s) in 1 of 17 categories
$ chmod 600 couchdb/.env
$ homelab-health
[...]
homelab-notify: resolved key=health-guards prio=default title="homelab: guards is fine again" http=200 attempts=1
all healthy (17 categories checked)
$ jq -r '"\(.priority)\t\(.title)"' $ALERTS     # what the endpoint received
high	homelab: guards
default	homelab: guards is fine again
```

Three runs, two messages. I rejected repeating on every run until the problem is fixed, because that is the design that gets muted.

Silence as the healthy state has one flaw: a dead server is silent too. This is what a dead-man switch is for. The server pings a URL at an outside service every five minutes, and that service raises the alert when the pings stop. [Healthchecks.io](https://healthchecks.io/docs/) describes the idea: it "keeps silent as long as pings arrive on time". The ping is also withheld when the uptime prober is unhealthy, or when the daily health check has not finished a run for 29 hours. A broken watcher then looks like a dead server from outside.

## How it is proven

I planted faults in a copy of the repository, one at a time, and ran the matching test file after each: a check removed, a failed step ignored, a condition turned around.

The backup engine and the restore drill got one fault for every refusal they can make, 105 in all. The tests of release 2.0.0 noticed 30. One of the 75 they missed was the nightly `quick_check` switched off: the only test of a broken database used a file that failed earlier, at the copy. Release 2.0.1 adds a test for each, and all 105 now fail a test. The `quick_check` test uses the reverse case from above: a database with orphaned pages answers every query, and the online backup copies it without complaint.

The sweep also found two defects, both fixed. An archive got its final name before its member list was checked, so one with a forbidden member carried a trusted name for a moment. And one check could not fail: it looked for a tab in a list whose headings contain tabs.

The alerts and the dead-man switch got five faults, a sample and not a sweep:

- A repeat sent again (six checks fail in `tests/04-notify.sh`), an all-clear sent for an alert nobody received (two), no all-clear from the health check (two in `tests/05-health.sh`).
- A ping sent although the health check is stale, and although the prober is unhealthy. Three checks fail each time in `tests/09-watchdogs.sh`.

`make verify` runs the suite against a synthetic server, with stand-ins for every command that reaches outside: 1150 checks in 10 files, 465 of them for the backup, 135 for the drill and 74 for the notifier.

The CI workflow has a job that installs the repository from scratch on an Ubuntu 24.04 runner, starts three stacks as real containers, takes a backup and runs the drill. It then moves the vault's signing key away and requires exactly one alert at a local endpoint, still one after a second failing run, and exactly one all-clear after the repair.

## Limits

The README states these limits, in its words:

- "Proven on x86-64 Linux, and nowhere else yet. [...] No run on arm64, on a real install of another distribution, with Podman or with rootless Docker backs any claim here."
- "The restore drill proves an archive is usable, not that an application starts from it. It restores into RAM and inspects the copy. Starting a second instance of each app is not attempted."
- "Backups stay on the server until you say where they go." There is no cloud or off-site target built in.
- "The CI run uses three stacks."
- "It is one server. No clustering, no high availability."

The [README](https://github.com/gallowforge/homelab#limits) lists four more. Two limits follow from the design. The drill is weekly, so an archive can be up to a week old before one has been restored. And a problem that stays is repeated only every 20 hours, so the first message has to be read.

## Try it

`make demo` runs the homelab sessions shown above on synthetic data, without root and without Docker. It needs bash, git, sqlite3, jq, tar, gzip, openssl and python3.

```console
$ git clone https://github.com/gallowforge/homelab
$ cd homelab
$ make demo
[...]
$ make verify | tail -n 1
RESULT: 1150 checks in 10 files, all passed
```
