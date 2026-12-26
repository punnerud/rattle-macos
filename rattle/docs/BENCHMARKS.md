# Benchmarks: Rattle MPE, Rust and Blood on Apple silicon

Twelve small programs, written in each language with the same algorithm and data, built natively on arm64 macOS
and compared. [Blood](https://github.com/anomalyco/blood) is an early pre-alpha, and says so itself. Rattle MPE's
own `-O3` is new, and its machine code is not proved. These are small programs: they say something about how
the compilers treat loops, checks, allocation and a few library types, and little about large programs.

## In short

<!-- begin:short -->
<!-- end:short -->

![CPU cycles compared with Rust, per program, for Rattle MPE -O3 and Blood](assets/benchmarks.svg)

## Results

Counted on an Apple M3 Pro while it was busy with other work: CPU cycles and instructions retired hold up under
load much better than seconds do. Each figure is the median of five runs. In brackets is the ratio to Rust's
default release build (lower is better).

**CPU cycles, millions**

<!-- begin:cycles -->
<!-- end:cycles -->

**Instructions retired, millions**

<!-- begin:instructions -->
<!-- end:instructions -->

**Peak memory, MiB**

<!-- begin:memory -->
<!-- end:memory -->

**Size of the program, KiB, stripped**

<!-- begin:size -->
<!-- end:size -->

Which columns check integer overflow: "Rust, overflow checks", Blood and all three Rattle columns (the programs
are in Rattle's Rust dialect, where overflow and bad indices panic). Rust's default release build wraps instead.
All of them check indices. None of the Rattle builds measured here has a proof verdict: they were made without
`--prove`.

### Time in seconds

<!-- begin:wall -->
<!-- end:wall -->

## Safety

The same small faults in each language. Every cell was run; the programs are in
[`bench-native/safety/`](../bench-native/safety/).

<!-- begin:safety -->
<!-- end:safety -->

## Method

<!-- begin:versions -->
- **Machine for the counts:** Apple M3 Pro, macOS 26.7.2.
- **Rust:** rustc 1.97.1 (Homebrew), `-C opt-level=3 -C target-cpu=apple-m1 -C panic=unwind`, edition 2021, no
  LTO; "overflow checks" adds `-C overflow-checks=on`.
- **Blood:** release v0.0.23, `blood-0.0.23-macos-arm64.tar.gz`, SHA-256
  `f211878a859e2c230a952092a10b07979783afc18d68ab321f4ea927c3e34355`; `blood build --release --opt 3 --lto thin`.
  Its documentation names these settings to try for speed; no PGO was used in any language. It has no build
  without overflow and bounds checks, so there is one Blood column.
- **Rattle MPE:** the compiler built from commit `f7703d76b` (SHA-256
  `81cd0c456e0468dccbca4616b06430cfe09d03e8314f783d0ab9d2931fe07f72`), with the library of main. Built with
  `tools/rattle-mac/build.sh`: baseline with no option, O3 with `--native-o3`, O3 whole with
  `--native-o3 --whole-program`. This compiler can't build with Quick alone, so there is no Quick column. An
  O3 build leaves the functions that its optimizing backend declines to Quick or to the baseline generator.
- **What is proved of these builds:** nothing was. They were built without `--prove`. With `--prove`, this
  compiler builds the baseline only; a verdict is then about the MIR, not about the Mach-O writer or the
  runtime's C half. Its O3 is not proved to write what the MIR says.
<!-- end:versions -->

- **Programs.** [`bench-native/programs/`](../bench-native/programs/). Each `.rs` file is compiled both by
  `rustc` and by Rattle, byte for byte the same file. The Blood versions are in `programs/blood/`. Every
  program prints a checksum, and nothing is measured unless all builds print the same.
- **Counts.** `proc_pid_rusage` of each finished process: instructions retired, cycles (performance and
  efficiency cores together) and peak physical footprint. They include starting the process. Runs of the
  configurations are interleaved.
- **Isolation.** Blood's compiler and everything that was measured ran under `sandbox-exec` with no network
  and writes only in the benchmark's output folder.
- **Time.** Each round runs every program once in every configuration, in the order A B C D in one round and
  D C B A in the next. A round is left out if the 1-minute load before or after it is above half the number of
  processors plus one, a rule fixed before any data was taken. Ratios are taken within one round on one machine,
  and seconds are never averaged across chips. The Rattle baseline build is counted but not timed.
- **Run it yourself.** See [`bench-native/README.md`](../bench-native/README.md).

### Where the programs differ

<!-- begin:differences -->
The algorithm and the data are the same. These are the places where the languages, or their libraries, differ:

- **hashmap** measures the default map of each library, not only the compiler. Rust hashes with SipHash-1-3
  and a random seed, which resists chosen keys. Rattle's default is a fixed FoldHash, and Blood's a fixed fast
  hash that also keeps insertion order. **probe** is the same job with a table and hash written in the program.
- **sort** calls each library's stable sort: three different implementations.
- **trees** and everything that allocates use each language's allocator: macOS's `malloc` for Rust, their own
  runtimes for Rattle and Blood.
- **queue:** Rattle's library has no channel, so Rust and Rattle use a `Mutex`, two `Condvar`s and a
  `VecDeque` with a limit of 1024. Blood uses its bounded `Channel` of 1024, which is the usual way there and
  may wake threads differently. Instruction counts of this program also depend on how the two threads meet.
- **files:** Blood reads with `std.os.read` (which needs its `ffi` grant) and closes with `defer`. Rust and
  Rattle use `std::fs::File`. None of them asks for a sync to the disk.
- **sha256:** Blood has no `!` on integers in this release, so `!e & g` is written `(e ^ 0xffffffff) & g`.
- Blood has no `as`: conversions are methods. Its integer conversions truncate like Rust's `as`.
<!-- end:differences -->

## Known weaknesses

<!-- begin:weaknesses -->
<!-- end:weaknesses -->
