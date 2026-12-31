# tailpair

Check whether a new inference build misses a deadline on requests the baseline handled on time. Replay the same synthetic requests against both builds and compare the two CSV files offline. Python 3.10 or newer is enough.

## Try it

```sh
python3 tailpair.py demo/baseline.csv demo/candidate.csv --deadline-ms 100
```

Both runs meet the deadline on three of six requests. Even the totals within each cohort stay the same. The command exits with **1** because two requests newly miss the deadline.

- `q1` goes from 100 to 101 ms, just over the deadline.
- `q4` returns an error after 4 ms.
- `q3` and `q5` recover. Neither recovery offsets a new miss.

Each row of the report divides its requests into four groups. Read each arrow from baseline to candidate. The four counts add up to `N`. The lines below the table identify changed outcomes, with status and latency for each run.

## Choose a budget

Repeat the baseline under the same load to see how often timing jitter alone can move requests across the deadline.

```sh
python3 tailpair.py demo/baseline.csv demo/repeat.csv --deadline-ms 100
python3 tailpair.py demo/baseline.csv demo/candidate.csv --deadline-ms 100 --budget 1
```

The synthetic repeat has one new miss, on `q1`. The candidate still fails with a budget of one. For real comparisons, use several repeats with the same workload size and warm-up. Pick a count you can tolerate before testing the candidate. A single repeat cannot establish how often jitter causes misses.

The budget covers the entire run and defaults to zero. Exit **0** means the new miss count is at or below the budget. Exit **1** means it exceeds the budget. Exit **2** means invalid arguments or input. Both numeric options take nonnegative integers.

## CSV input

Use UTF-8 with this exact header and at least one data row in each file.

```csv
request_id,cohort,status,latency_ms
q1,short,ok,100
q2,long,timeout,200
```

- Each request ID must occur once in each file with the same cohort. Order can differ. Use printable, nonempty IDs and cohort labels without surrounding whitespace.
- Only `ok` at or below the deadline counts as met. Both `timeout` and `error` always miss.
- Record elapsed milliseconds as a nonnegative integer for every outcome, including the time until a failure or timeout. Blank latency is invalid.

Run the tests with `python3 -m unittest -v`.
