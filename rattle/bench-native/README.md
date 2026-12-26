# bench-native: Rattle MPE, Rust and Blood on Apple silicon

The programs, fault programs, runner and raw data behind [docs/BENCHMARKS.md](../docs/BENCHMARKS.md).
You need an Apple silicon Mac, Xcode's command line tools and Python 3.9 or newer.

## Tools

| Variable | What it is |
|---|---|
| `RUSTC` | a `rustc` (default `/opt/homebrew/bin/rustc`; the published figures used 1.97.1) |
| `BLOOD` | the `blood` binary of an unpacked release; without it Blood is left out |
| `RATTLE_BIN` | the native `rattle` (see [rattle-mac](../tools/rattle-mac/README.md)); without it Rattle is left out |
| `BENCH_OUT` | where everything is built (default `./out`) |
| `BENCH_JOBS` | compiler processes (default 2) |

Blood, without its installer and without changing `PATH`:

```sh
mkdir -p blood && cd blood
curl -fsSLO https://github.com/anomalyco/blood/releases/download/v0.0.23/blood-0.0.23-macos-arm64.tar.gz
echo "f211878a859e2c230a952092a10b07979783afc18d68ab321f4ea927c3e34355  blood-0.0.23-macos-arm64.tar.gz" | shasum -a 256 -c -
tar -xzf blood-0.0.23-macos-arm64.tar.gz
export BLOOD="$PWD/blood"
```

## Commands

```sh
python3 run.py build                 # all programs, all configurations; an -O3 build of Rattle takes minutes
python3 run.py measure               # instructions, cycles, peak memory, size -> out/results.json
python3 run.py wall --machine NAME   # seconds, round by round -> out/wall-NAME.json
python3 safety.py run                # the fault programs -> results/safety.json
python3 safety.py prove              # the functions in safety/proof/ -> results/proofs.json (slow the first time)
python3 report.py                    # results/ -> the tables of docs/BENCHMARKS.md and its chart
```

To add your data to the page, copy `out/results.json` to `results/counts-CHIP.json` and `out/wall-NAME.json`
to `results/`. Use labels that name a kind of machine, not a person.

`m1.sh` times prebuilt programs on a second Mac: copy `run.py`, `m1.sh` and `out/bin` there. The workflow
`.github/workflows/benchmarks.yml`, started by hand, does the same on GitHub's Apple silicon machines.

## Variants

A second group, in [`variants/`](variants/), written so that no language happens to fit a fixed pattern. This
section was written before any of them was measured.

- **Input from a seed.** Every program takes the seed as its first argument and makes its input with SplitMix64,
  written the same way in each language. The ten seeds are in [`variants/seeds.txt`](variants/seeds.txt), chosen
  before the first measurement; any other seed can be given on the command line. The cases and their sizes are
  in [`variants/cases.txt`](variants/cases.txt).
- **The generator is counted apart.** Each program is also run with `gen`, which only makes the input, and that
  count is taken off the full run's.
- **One checksum per seed.** All languages must print the same, or nothing is measured.
- Results are the median over the seeds and the spread over them. Every case is published, won or lost.

| Cases | What they test | Whom we expect them to favour |
|---|---|---|
| `hmap` small (1024 keys) and large (2 million), 10, 50 and 90 % of lookups hitting, then inserts, removals and lookups mixed, then iteration | the standard map under random use | large: Rust and Rattle over Blood than in insertion order, since Blood's gain from that order goes; iteration: Blood, whose entries are dense; removal: Rust and Rattle |
| `gather` | loads and stores at random places in 64 MiB, each with its bounds check | level; memory decides. Rattle's back end may lose on the loop itself |
| `chase` | following indices through one long cycle | level: the wait for memory is nearly all of it |
| `hist` small (64 Ki places) and large (4 Mi) | dependent loads and `+= 1` through a computed index | Rust and Blood (mature back ends) |
| `sort` random, sorted, few distinct values, structs by key, and small inputs many times | the library's stable sort | random: Rust; sorted: level; structs: Rust. Blood behind on random |
| `nbody7` | `f64` with 7 bodies, their count read at run time, fields in another order | Rust and Blood; Rattle far behind until its `-O3` takes floating point |
| `matmul` 64 x 64 many times and 640 x 640 once, size read at run time | the same with a matrix | Rust and Blood, both by vector instructions |

In the total of the page's cycle table the case `hmap-large-50` stands in for the program `hashmap`, which looks its
keys up in the order of insertion. Both totals are shown.
