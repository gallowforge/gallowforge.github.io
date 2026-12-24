# Pick the cheapest model that passes, and keep the evidence

*A model's reputation was earned on someone else's tasks, so I measure the candidates on my own examples, take the cheapest one that clears a bar set in advance, and keep every number that led to the pick.*

## A reputation is not a measurement

The usual way to choose a language model for a job is to take the best name, or the top of a public leaderboard. That fails in two directions. The job gets a larger model than it needs and the bill follows, or a smaller one that fails quietly on the cases that matter.

Here is the same decision made by measurement, on the demo job that ships with [Evalbench](https://github.com/gallowforge/evalbench), the tool I wrote: 24 support messages to label and answer, five candidate models, a bar of 90%. The models and their prices are invented, and their answers and the judges' choices are scripted. The grading, the costs, the fitted ratings and the verdict come from the code that grades a real run.

```text
model       right  tokens in/out  $ per 1,000  rating (95% range)
Nimbus Pro  24/24     557.9/90.5       3.032     1302 (1234 to 1402)
Orion Mini  22/24     557.9/53.3       0.116     1029 (957 to 1122)
Atlas 70B   21/24     557.9/82.2       0.000     1079 (999 to 1175)
Lyra Flash  20/24     557.9/57.6       0.677      929 (853 to 992)
Vega 8B     15/24     557.9/44.2       0.000      660 (516 to 754)

Use Orion Mini: 22 of 24 right at the 90% bar, $0.12 per 1,000 answers.
Nimbus Pro gets 24 of 24, at 26x the price.
It clears the bar with nothing to spare: one more miss and it would not.
```

The most accurate model costs 26 times as much as the one that is good enough. Both free local models miss the bar. Lyra Flash costs nearly six times as much as Orion Mini and gets two fewer right. The [live demo](https://gallowforge.dev/evalbench/) shows the pick with the proof under it.

![The evidence under the pick in the Evalbench demo. A table gives each of five models one line: how many of 24 it got right, the cost of 1,000 answers, the median latency and a verdict, with the bar ruled between Orion Mini, the pick, and Atlas 70B, 1 short. Below it: the pick needs 22 of 24 and gets exactly 22, its true pass rate could be anywhere from 74% to 98%, a million answers cost $116 against $3,032 for Nimbus Pro, and the two examples it gets wrong are named.](figure-1)

## Why a name or a price cannot answer it

A leaderboard ranks models on tasks its authors chose. This job has rules of its own. Its prompt says "Never promise a refund or a credit", caps the reply at 60 words and fixes what counts as urgent. A model can be strong in general and still break one of those rules.

The demo's judges lean towards Atlas 70B over Orion Mini, 1079 against 1029. Atlas still misses the bar by one: it promises a refund in one reply, runs past 60 words in another and gets one urgency wrong. Preference and passing are different measurements, so I take both.

The table can be redone by hand. A 90% bar on 24 examples needs ceil(0.9 × 24) = 22 right. Cost is tokens times price: Orion Mini averaged 557.9 input and 53.3 output tokens per answer, and at its invented prices of $0.15 and $0.60 per million tokens that is $0.116 per 1,000 answers. The sample is small: the 95% Wilson score interval on 22 of 24 runs from 74% to 98% (formula in [the statistics page](https://github.com/gallowforge/evalbench/blob/main/docs/statistics.md)).

## How the pick is made

A task carries its own checks and passes only when every one passes. There are seven kinds: `exact`, `contains`, `not_contains`, `regex`, `length`, `json` and `python`. The first six read the text, and each failure keeps its reason. Orion Mini's miss on "Polite, but locked out" reads `expected "high", got "normal"`.

The seventh exists because code cannot be graded by reading it: `python` runs the task's tests against the code in the answer. Model-written code is the dangerous part, so the child process first installs a [seccomp filter](https://www.kernel.org/doc/html/latest/userspace-api/seccomp_filter.html) on itself. The filter makes the `socket` and `io_uring_setup` system calls fail with `EPERM` whatever the address family, and a call made through another ABI is killed or refused. CPU, memory, file-size and open-file limits apply too, and a process limit of zero stops it forking. If the filter cannot be installed, nothing runs.

```console
$ .venv/bin/python -c "
from evalbench.sandbox.runner import run_python
r = run_python('import socket; socket.socket()')
print(r.exit_code, r.stderr.strip().splitlines()[-1])"
1 PermissionError: [Errno 1] Operation not permitted
```

The Docker setup adds a second wall: the sandbox container sits on a Compose network marked [`internal`](https://docs.docker.com/reference/compose-file/networks/#internal), and the app answers 403 to anything that comes from it.

Checks cannot count tone, so people judge as well. Two answers to the same task appear side by side, sides shuffled, and the server sends each as an answer id and its text, with no model name. Blind, because a judge who sees the name rates the reputation again. Pairwise, because I can answer "which of these would I send" the same way twice, and not "is this a 3 or a 4".

The preferences are fitted with the [Bradley-Terry model](https://www.jstor.org/stable/2334029). Each model gets one positive strength, and the chance that judges prefer one model's answer to another's is its share of the two strengths. The fit finds the strengths that make the recorded preferences most likely, with a tie counted as half a win for each side. One virtual drawn game per model keeps an unbeaten model's rating finite.

```text
P(i preferred to j) = s_i / (s_i + s_j)
rating_i = 1000 + 400 * log10(s_i / g)     g: geometric mean of all s
```

So 400 points is 10 to 1 odds. Nimbus Pro leads Orion Mini by 273 points, which is 10^(273/400) = 4.8 to 1, or 83%.

The ranges come from a [bootstrap](https://projecteuclid.org/journals/annals-of-statistics/volume-7/issue-1/Bootstrap-Methods-Another-Look-at-the-Jackknife/10.1214/aos/1176344552.full) over tasks. Group the 151 ratings by the task they judged, draw 24 tasks with replacement, keep every rating of each drawn task, refit, and repeat 1,000 times with a fixed seed. The range is the 2.5th to the 97.5th percentile. Resampling single ratings is the alternative I dropped: ratings of one task rise and fall together. In a simulation with five models and six ratings per task, the 95% range of a gap between two models held the true gap 91.1% of the time at 12 judged tasks, 92.6% at 24 and 93.2% at 48 when tasks were resampled. With single ratings it stayed between 91.0% and 91.3%. A true 95% range would hold it 95% of the time, so these are somewhat narrow, more so with few tasks: 80.3% at 4. None is shown below 12.

One model is called clearly preferred only when the range of the gap, read from the same resamples, stays above zero. Nimbus Pro over Orion Mini is 169 to 394: clear. Atlas 70B over Orion Mini is -72 to 169, so the page says the ratings cannot separate them yet.

![The judges' section of the Evalbench demo. It reads: Judges clearly prefer Nimbus Pro to Orion Mini (1,302 against 1,029). They also lean towards Atlas 70B (1,079 against 1,029), but the gap is within the noise: 151 ratings cannot separate the two yet. Each of five models has its rating with the 95% range drawn as a band, and a head-to-head grid shows how often each model was preferred over each other one.](figure-2)

The rule is small on purpose. Take each model's latest finished run. Keep the models with at least ceil(bar × n) right. Of those, pick the cheapest by measured cost per 1,000 answers. A tie goes to the more accurate model, and a model with no price is never the cheapest. When nothing clears, the answer is `No model reaches the 95% bar.` The ratings do not move the pick. A blended quality-per-dollar score is the obvious alternative, and I do not use one: nobody can check it by hand, or say which requirement was traded for which.

## How it is proven

Each claim above has a test that fails if it stops being true.

- Seven kinds of check: one test compares the list with the type the parser accepts and makes each kind pass once and fail once.
- No network: seven tests try to open a socket inside the sandbox: a default socket, an IPv6 datagram socket, a Unix socket, a connection to 192.0.2.1, a connection to a loopback server the test has just reached, the raw system calls through libc, and `urllib`. Each must fail with `EPERM`.
- Blind pairs: a test requires that no model name appears anywhere in a pair.
- The fit: 12 wins in 16 must give 400 × log10(3) points, and a bootstrap range must equal the one worked out from the binomial distribution.
- The rule: 33 cases in one JSON file run against the Python rule and its TypeScript twin, and a test pins the demo's scores and pick.

```console
$ .venv/bin/pytest
[...]
170 passed in 74.65s (0:01:14)
$ .venv/bin/pytest tests/test_sandbox.py \
    -k "socket or listening or kernel or urllib"
.......                                                                  [100%]
7 passed, 12 deselected in 0.48s
```

With 105 web unit tests, 19 end-to-end tests and 32 demo smoke tests, that is 326. I ran all four suites on a fresh clone, and `.venv/bin/python tests/coverage_simulation.py` printed the coverage figures above. CI runs three jobs: the Python suite (x86-64 on Python 3.12 and 3.14, arm64 on 3.14), the web suites, and a Docker job that starts the Compose stack and checks from inside the containers that `socket()` fails, that there is no route out, and that the app refuses the sandbox. I did not start Docker: that part rests on the [public CI run](https://github.com/gallowforge/evalbench/actions/workflows/ci.yml), which passed on the commit I tested.

## Limits

- The bar is a rule on the measured rate, not a significance test, and 24 examples is a small sample.
- The ratings do not enter the pick. If judges clearly prefer the model that costs 26 times as much, that trade is yours to make.
- The ranges are somewhat narrow. Judges are pooled: a harsh or careless one is not modelled, and "slightly" counts the same as "clearly". Five models make ten gaps, with no correction for testing all of them.
- Blind means the names are off the judging screen. Every judge signs in with the same account, which also opens the run's pages, so it is not a security boundary.
- The socket filter covers Linux on x86-64 and arm64. Without Docker, the code can still read what your user can read. With it, the sandbox is a container, not a virtual machine.

## Try it

```console
$ git clone https://github.com/gallowforge/evalbench && cd evalbench
$ python3 -m venv .venv && .venv/bin/pip install -q -e ".[dev]"
$ .venv/bin/pytest
[...]
170 passed in 74.65s (0:01:14)
$ .venv/bin/python - <<'EOF'
import asyncio
from evalbench.db import Database
from evalbench.demo import load_demo
from evalbench.sandbox import Sandbox
from evalbench.verdict import explain, verdict

db = Database(":memory:")
asyncio.run(load_demo(db, Sandbox()))
v = verdict(db, "support-triage")
judges = v["human"]["models"]
print("model       right  tokens in/out  $ per 1,000  rating (95% range)")
for m in v["models"]:
    j = judges[m["id"]]
    lo, hi = j["ci"]
    print(f"{m['label']:<11} {m['passed']}/{m['attempted']}"
          f"  {m['input_tokens']:>8.1f}/{m['output_tokens']:<5.1f}"
          f"  {m['cost']:>9.3f}   {j['rating']:>6.0f} ({lo:.0f} to {hi:.0f})")
print()
print(*explain(v["models"], v["decision"]), sep="\n")
EOF
model       right  tokens in/out  $ per 1,000  rating (95% range)
Nimbus Pro  24/24     557.9/90.5       3.032     1302 (1234 to 1402)
[...]
Use Orion Mini: 22 of 24 right at the 90% bar, $0.12 per 1,000 answers.
[...]
```

For your own job, start from `examples/suite-template.yaml` and pass the suite to `evalbench run` with your models and prices. It prints the same verdict lines. `evalbench stand-in` serves the demo's models, to try it with no key.
