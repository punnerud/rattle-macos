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
