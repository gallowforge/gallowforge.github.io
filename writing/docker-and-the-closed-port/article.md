# Your firewall says the port is closed. Docker disagrees.

*A firewall front end reports what it was told to allow, the kernel decides from the rules that are loaded, and one published container port shows how far apart the two can be.*

## Five ports on the list, seven that answer

Seaward's repository ships an invented server, `shop-1`, as a snapshot: one text file with the output of the usual listing commands (`iptables-save`, `ss`, `ip`, `docker ps`, `ufw status verbose`). Every command below runs from the repository root, on that file. This is what ufw reports on that server:

```console
$ sed -n '/^### ufw-status/,$p' samples/shop-1.snapshot
### ufw-status
Status: active
Logging: on (low)
Default: deny (incoming), allow (outgoing), deny (routed)
New profiles: skip

To                         Action      From
--                         ------      ----
22/tcp                     LIMIT IN    Anywhere
80/tcp                     ALLOW IN    Anywhere
443/tcp                    ALLOW IN    Anywhere
9100/tcp                   ALLOW IN    198.51.100.0/24            # monitoring
8443/tcp                   ALLOW IN    Anywhere
[...]
```

Incoming traffic is denied by default and five ports are let in. No database is on the list. Seaward reads the same file and follows a packet through the rules the kernel has loaded:

```console
$ bin/seaward scan -f samples/shop-1.snapshot
seaward  shop-1

7 ports can be reached from outside. ufw allows only 4 of them.
Docker publishes the other 3 with rules of its own, which never pass
ufw's list.

EXPOSED  tcp 5432  postgres in container db (postgres:16)
  Reachable from the internet. ufw does not allow it.
  reached by  the internet (IPv4 only)
  why         A rule in chain DOCKER of table nat sends it on to
              172.18.0.2:5432, container db. From there it is forwarded, not
              delivered to this machine, so the INPUT chain, where ufw keeps
              its list, never sees it.
  rewritten   nat DOCKER
              -A DOCKER ! -i br-4c2f9a71d0e3 -p tcp -m tcp --dport 5432
                -j DNAT --to-destination 172.18.0.2:5432
  decided by  filter DOCKER
              -A DOCKER -d 172.18.0.2/32 ! -i br-4c2f9a71d0e3
                -o br-4c2f9a71d0e3 -p tcp -m tcp --dport 5432 -j ACCEPT

[...]
```

Two more ports follow in the same form: 6379, a cache, and 8081, an admin page. The fifth port on ufw's list, 8443, has nothing listening. So seven ports can be reached from outside and ufw allowed four of them. ufw is not wrong about anything it says. It was never asked about the other three.

![The chart of the sample server in Seaward's demo page: ports 5432, 6379 and 8081 cross the shoreline in magenta although the column for ufw says not allowed, followed by the four ports ufw allows.](figure-1)

## Why ufw is never asked

Netfilter gives the kernel a few fixed hooks on a packet's path. An arriving packet passes the prerouting hook. Then the routing code decides whether it is for this machine or for another one. The first kind passes the input hook, the second the forward hook, never both. The [netfilter architecture notes](https://www.netfilter.org/documentation/HOWTO/netfilter-hacking-HOWTO-3.html) draw this fork.

Destination NAT sits before the fork. The [netfilter NAT HOWTO](https://www.netfilter.org/documentation/HOWTO/NAT-HOWTO-6.html) says it is done in the PREROUTING chain, just as the packet comes in, so routing and packet filtering see the packet going to its new destination.

Docker publishes a port with these two facts. Its page on [Docker with iptables](https://docs.docker.com/engine/network/firewall-iptables/) says it creates a chain `DOCKER` in the nat table for port mapping, and adds rules to FORWARD that jump to its own chains. On `shop-1`, a packet for port 5432 has its destination rewritten to `172.18.0.2`, the container. That is not one of the machine's own addresses, so routing sends the packet to the forward hook. ufw keeps its list in chains that hang off INPUT. Docker's page on [packet filtering and firewalls](https://docs.docker.com/engine/network/packet-filtering-firewalls/) states the result: packets are diverted before they reach the INPUT and OUTPUT chains that ufw uses.

![One packet for port 5432 on its way through the kernel: a rule in the nat chain DOCKER rewrites its destination during prerouting, routing then forwards it, Docker's filter chains accept it, and the INPUT chains where ufw keeps its list are never entered.](figure-2)

ufw's status also says `deny (routed)`. That is its default for forwarded packets ([ufw manual](https://manpages.ubuntu.com/manpages/noble/en/man8/ufw.8.html)), the policy of the FORWARD chain, and a policy applies only when no rule has decided first. Docker's jumps are the first rules there:

```console
$ grep -e '-A FORWARD' samples/shop-1.snapshot | head -4
-A FORWARD -j DOCKER-USER
-A FORWARD -j DOCKER-FORWARD
-A FORWARD -j ufw-before-logging-forward
-A FORWARD -j ufw-before-forward
```

None of this needs Seaward. On your own server, `iptables-save` prints the DNAT rule in the nat table and the jumps at the top of FORWARD.

Docker documents the way out as well. The [port publishing page](https://docs.docker.com/engine/network/port-publishing/) says a published port is open to the outside world by default, and that `127.0.0.1` in the publish flag keeps it to the host. For rules of your own there is the `DOCKER-USER` chain, which runs before Docker's chains. It has a documented trap: a packet arrives there after the rewrite, so a rule sees the container's address and port, and needs the conntrack match (`--ctorigdstport`) to name the port the sender used.

## How Seaward decides

Seaward does that reasoning for every port. It reads the loaded rules from both `iptables-save` and the nftables listing, the listening sockets, addresses, routes, forwarding switches and Docker's containers. Then it follows the first packet of a new connection through the hooks in the kernel's order: prerouting, where the first NAT rule that matches rewrites the destination, then the routing decision, then either input and the socket lookup, or forward and the container behind it. `seaward why` prints that walk:

```console
$ bin/seaward why 5432 -f samples/shop-1.snapshot
tcp 5432  postgres in container db (postgres:16)
Reachable from the internet. ufw does not allow it.

gets through  anyone (192.0.2.7) -> 203.0.113.10
              anyone on the local network (203.0.113.11) -> 203.0.113.10
  A rule in chain DOCKER of table nat sends it on to 172.18.0.2:5432,
  container db. From there it is forwarded, not delivered to this machine, so
  the INPUT chain, where ufw keeps its list, never sees it.

  1  prerouting  nat PREROUTING         to chain DOCKER
                 -A PREROUTING -m addrtype --dst-type LOCAL -j DOCKER
> 2  prerouting  nat DOCKER             destination becomes 172.18.0.2:5432
                 -A DOCKER ! -i br-4c2f9a71d0e3 -p tcp -m tcp --dport 5432
                   -j DNAT --to-destination 172.18.0.2:5432
  3  route       forwarded: 172.18.0.2 is reached through br-4c2f9a71d0e3
  4  forward     filter FORWARD         to chain DOCKER-FORWARD
                 -A FORWARD -j DOCKER-FORWARD
  5  forward     filter DOCKER-FORWARD  to chain DOCKER-BRIDGE
                 -A DOCKER-FORWARD -j DOCKER-BRIDGE
  6  forward     filter DOCKER-BRIDGE   to chain DOCKER
                 -A DOCKER-BRIDGE -o br-4c2f9a71d0e3 -j DOCKER
  7  forward     filter DOCKER          accept
                 -A DOCKER -d 172.18.0.2/32 ! -i br-4c2f9a71d0e3
                   -o br-4c2f9a71d0e3 -p tcp -m tcp --dport 5432 -j ACCEPT
> 8  deliver     handed to container db, where postgres is listening on
                 port 5432

dropped       anyone (2001:db8:99::7) -> 2001:db8:1::10
              anyone on the local network (2001:db8:1::11) -> 2001:db8:1::10
  No rule lets it in: chain INPUT ends with policy drop.

  1  route  for this machine: 2001:db8:1::10 is one of its own addresses
> 2  input  ip6 filter INPUT  policy drop: no rule let it through
```

The second half is the same port over IPv6. The sample has no IPv6 NAT rule, so that packet stays addressed to the machine, goes to INPUT, and the policy drops it. One port number, two address families, two chains deciding.

Do not read that as Docker leaving IPv6 to your firewall. It holds here because this container's network has no IPv6. Since [version 27.0](https://docs.docker.com/engine/release-notes/27/), Docker writes IPv6 rules of its own by default, so on a network with IPv6 switched on the packet takes the same way round `INPUT` as over IPv4. A `DOCKER-USER` rule added with `iptables` does not cover it either: IPv6 needs its own rule, added with `ip6tables`.

Two design choices matter. First, the answer is worked out from the rules and no packet is sent. The obvious alternative is a port scan from outside, and I did not build on it: a scan shows what one address sees at one moment, and it cannot name the rule responsible. Working from the rules, Seaward asks from every outside interface, once for each group of senders the rules tell apart. That is how the chart can say port 9100 answers `198.51.100.0/24` only.

Second, it does not guess. When a rule tests something the model cannot evaluate, the walk follows both answers. If every branch ends the same way, the result stands. If not, the port is reported as undecided and the rule is named. Without root, when the rules cannot be read, the report says nothing is decided. It does not show an empty firewall.

## Checked against a real kernel

A model is worth what the kernel says about it, so the tests ask the kernel. The CI job "the engine against the real kernel" builds 90 written rulesets and 40 random ones, each in throwaway network namespaces on a GitHub runner. In each one it starts listeners, takes a snapshot of the rules, sockets, addresses and routes with the same listing commands the tool runs, and sends every probe as one real packet: a TCP connect or a UDP datagram, never retried. The kernel's answer is one of three: connected, refused, or silence. The engine reads the snapshot and predicts every probe, and the two are compared: open with connected, closed or rejected with refused, filtered with silence.

One difference fails the build. So does a packet the engine leaves undecided without a ruleset that expects it, and so does a written ruleset whose author expected something the kernel did not do. The scan is held to the same packets: a port the kernel answered on has to be a port the scan found by itself and did not call blocked or closed. Twelve of the written rulesets put a container behind Docker's kind of rules. One of them is the `DOCKER-USER` trap: a drop that names the published port with `--dport` and stops nothing.

The size of a run is fixed, and a test that needs no root counts it:

```console
$ go test ./internal/lab -run TestLabSize -v
=== RUN   TestLabSize
    lab_test.go:380: 90 scenarios, 40 random rulesets, 2136 probes
--- PASS: TestLabSize (0.04s)
PASS
ok  	github.com/gallowforge/seaward/internal/lab	0.040s
```

The run itself needs root on a machine that may be changed, so its result comes from CI. For version 0.1.4 the job reported 2,136 probes, 536 stated expectations matched, 0 disagreements, 12 undecided and 0 failed runs, on a 7.0 kernel with iptables 1.8.10 (nf_tables) and nftables 1.0.9. The 12 are undecided on purpose. The kernel runs chains of equal priority in the reverse of the order they were made, and a listing does not show that order across two tables. Where the orders end differently, Seaward names both chains and does not pick one. Up to 0.1.3 it had this order backwards, and no test noticed until mutation testing asked.

A second job checks whole machines: one Ubuntu 24.04 runner with ufw on and one with firewalld on, each allowing ssh and one more port while a real Docker publishes another. Seaward has to call the published port exposed, and then real connections from a separate network namespace have to do what it said. Both legs passed on the same commit. The gap is not ufw's alone.

The rest runs anywhere with `make verify`: 1,281 Go test cases under the race detector and 78 tests of the demo page. The parsers of text from the machine have seven fuzz targets, and their saved inputs run as ordinary tests every time. The tool has no third-party Go dependencies:

```console
$ go list -m all
github.com/gallowforge/seaward
$ grep -rhE '^func Fuzz' --include='*_test.go' . | wc -l
7
```

There is no `go.sum`. What runs under `sudo` is the repository and the Go standard library.

## Limits

- A cloud firewall, a security group or a router in front of the machine is not seen. Every scan report says so.
- It is a model. eBPF programs, IPVS, IPsec, policy routing beyond the main table and reverse-path filtering are not modelled, and replies are assumed to get out. Chains on an egress hook or in a bridge table are not walked: a port behind one is reported as undecided.
- A scan covers TCP and UDP and judges the first packet only. A rule that lets the first connection in and slows the tenth counts as open.
- Only Docker is asked for its containers. Rules loaded by other runtimes are read like any others, without naming the container. Docker's nftables backend has not been tested.
- The kernel comparison runs on one system, an Ubuntu 24.04 runner with the nf_tables backend. iptables-legacy and ipset are tested from fixtures only. The random rulesets come from a fixed seed, so every run sends the same 2,136 packets and explores nothing new by itself.
- Fuzzing runs on demand, not in CI. CI replays the saved inputs.
- The whole-machine check is one container and three ports on each of two front ends.

Anything that matters deserves a real connection from outside as well.

## Try it

With Go 1.24 or newer:

```bash
git clone https://github.com/gallowforge/seaward
cd seaward
make
bin/seaward scan -f samples/shop-1.snapshot
```

The last line of that report gives the next command. The same engine runs in a browser tab at [gallowforge.dev/seaward](https://gallowforge.dev/seaward/), and the source is at [github.com/gallowforge/seaward](https://github.com/gallowforge/seaward).
