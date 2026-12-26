#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Builds and measures the programs in programs/ with Rust, Blood and Rattle MPE on an Apple silicon Mac.

    run.py build                 build every program in every configuration and compare the outputs
    run.py measure [--runs N]    instructions, cycles, peak memory and size; writes results.json
    run.py wall --machine NAME   wall time of the programs in BENCH_OUT/bin, round by round; writes
                                 wall-NAME.json with every time and the load around each round

Tools are found through the environment (see README.md):
    RUSTC       default /opt/homebrew/bin/rustc
    BLOOD       the `blood` binary of an unpacked release (left out if unset)
    RATTLE_BIN  the native `rattle` binary (left out if unset)
    BENCH_OUT   where builds go, default ./out

Everything that is built runs, and Blood builds, inside sandbox-exec: no network, writes only under BENCH_OUT.
"""
import argparse
import ctypes
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get("BENCH_OUT", HERE / "out")).resolve()
RUSTC = os.environ.get("RUSTC", "/opt/homebrew/bin/rustc")
BLOOD = os.environ.get("BLOOD")
RATTLE = os.environ.get("RATTLE_BIN")
JOBS = os.environ.get("BENCH_JOBS", "2")

PROGRAMS = ["sieve", "nbody", "spectral", "matmul", "sort", "hashmap", "probe", "parse", "sha256",
            "trees", "queue", "files"]
RUST_FLAGS = ["--edition", "2021", "-C", "opt-level=3", "-C", "target-cpu=apple-m1", "-C", "panic=unwind"]
CONFIGS = {
    "rust": RUST_FLAGS,
    "rust-checked": RUST_FLAGS + ["-C", "overflow-checks=on"],
    "blood": ["--release", "--opt", "3", "--lto", "thin"],
    "rattle-baseline": [],
    "rattle-o3": ["--native-o3"],
    "rattle-o3-whole": ["--native-o3", "--whole-program"],
}


def configs():
    skip = set()
    if not BLOOD:
        skip.add("blood")
    if not RATTLE:
        skip |= {c for c in CONFIGS if c.startswith("rattle")}
    return [c for c in CONFIGS if c not in skip]


def profile():
    return ('(version 1)(allow default)(deny network*)(deny file-write*)'
            f'(allow file-write* (subpath "{OUT}") (literal "/dev/null") (literal "/dev/tty")'
            ' (literal "/dev/stdout") (literal "/dev/stderr"))')


def binary(program, config):
    return OUT / "bin" / f"{program}-{config}"


def build_one(program, config):
    """Returns (ok, log text)."""
    target = binary(program, config)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    source = HERE / "programs" / f"{program}.rs"
    env = dict(os.environ)
    if config.startswith("rust"):
        cmd = [RUSTC, *CONFIGS[config], "-o", str(target), str(source)]
        cwd = OUT
    elif config == "blood":
        package = OUT / "blood-pkg" / program
        package.mkdir(parents=True, exist_ok=True)
        ffi = "    ffi: Ffi {}\n" if program == "files" else ""
        (package / "package.blood").write_text(
            f'Package {{\n    name: "bench"\n    version: "0.1.0"\n    entry: "bench.main"\n{ffi}}}\n')
        shutil.copy(HERE / "programs" / "blood" / f"{program}.blood", package / "main.blood")
        for d in ("home", "tmp"):
            (OUT / d).mkdir(exist_ok=True)
        cmd = ["/usr/bin/sandbox-exec", "-p", profile(), str(Path(BLOOD).resolve()), "build", "-o", str(target),
               *CONFIGS[config]]
        env = {"HOME": str(OUT / "home"), "TMPDIR": str(OUT / "tmp"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
               "BLOOD_JOBS": JOBS}
        cwd = package
    else:
        crates = OUT / "crates" / f"{program}.crates"
        crates.parent.mkdir(exist_ok=True)
        crates.write_text(f"{program} {source} std\n")
        env.setdefault("RATTLE_STORE", str(OUT / "rattle-store"))
        cmd = [str(HERE.parent / "tools" / "rattle-mac" / "build.sh"), str(crates), "-o", str(target),
               "--work", str(OUT / "rattle-work" / f"{program}-{config}"), "--jobs", JOBS, *CONFIGS[config]]
        cwd = OUT
    done = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    return done.returncode == 0 and target.exists(), f"exit {done.returncode}\n" + done.stdout + done.stderr


# --- counting ---------------------------------------------------------------------------------------
_FIELDS = ("user_time system_time pkg_idle_wkups interrupt_wkups pageins wired_size resident_size "
           "phys_footprint proc_start_abstime proc_exit_abstime child_user_time child_system_time "
           "child_pkg_idle_wkups child_interrupt_wkups child_pageins child_elapsed_abstime diskio_bytesread "
           "diskio_byteswritten qos_default qos_maintenance qos_background qos_utility qos_legacy "
           "qos_user_initiated qos_user_interactive billed_system_time serviced_system_time logical_writes "
           "lifetime_max_phys_footprint instructions cycles billed_energy serviced_energy "
           "interval_max_phys_footprint runnable_time flags user_ptime system_ptime pinstructions pcycles").split()


class _Rusage(ctypes.Structure):
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in _FIELDS] + [
        ("rest", ctypes.c_uint64 * 32)]


def run_counted(path, cwd, args=()):
    """Runs a program; returns (status, stdout, counters) from proc_pid_rusage, read before it is reaped."""
    libc = ctypes.CDLL(None, use_errno=True)
    libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
    out = OUT / "tmp" / "stdout"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as sink:
        start = time.monotonic()
        child = subprocess.Popen([str(path), *args], cwd=cwd, stdout=sink, stderr=subprocess.DEVNULL,
                                 stdin=subprocess.DEVNULL)
        siginfo = ctypes.create_string_buffer(256)
        # waitid(P_PID, pid, &info, WEXITED | WNOWAIT): wait, but leave the zombie so that it can be asked.
        if libc.waitid(1, child.pid, siginfo, 0x04 | 0x20) != 0:
            raise OSError(ctypes.get_errno(), "waitid")
        seconds = time.monotonic() - start
        usage = _Rusage()
        if libproc.proc_pid_rusage(child.pid, 6, ctypes.byref(usage)) != 0:
            raise OSError("proc_pid_rusage")
        status = child.wait()
    counters = {
        "seconds": seconds,
        "instructions": usage.instructions,
        "cycles": usage.cycles,
        "p_instructions": usage.pinstructions,
        "p_cycles": usage.pcycles,
        "peak_bytes": usage.lifetime_max_phys_footprint,
    }
    return status, out.read_bytes().decode(), counters


def in_sandbox():
    """The counted programs are run by a copy of this script inside the sandbox, so that the sandbox's own
    start-up is not counted in each program."""
    if os.environ.get("BENCH_SANDBOXED"):
        return
    OUT.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, BENCH_SANDBOXED="1", PYTHONDONTWRITEBYTECODE="1", BENCH_OUT=str(OUT))
    os.execve("/usr/bin/sandbox-exec", ["sandbox-exec", "-p", profile(), sys.executable, *sys.argv], env)


# --- commands ---------------------------------------------------------------------------------------
def checksums(cfgs, programs):
    """Runs everything once and requires one output per program."""
    cwd = OUT / "run"
    cwd.mkdir(parents=True, exist_ok=True)
    wrong = []
    result = {}
    for program in programs:
        outputs = {}
        for config in cfgs:
            if not binary(program, config).exists():
                wrong.append(f"{program} {config}: not built")
                continue
            status, out, _ = run_counted(binary(program, config), cwd)
            outputs[config] = (status, out.strip())
        print(program, sorted(set(outputs.values())), flush=True)
        if len(set(outputs.values())) != 1 or next(iter(outputs.values()))[0] != 0:
            wrong.append(f"{program}: {outputs}")
        else:
            result[program] = next(iter(outputs.values()))[1]
    if wrong:
        sys.exit("outputs differ or a program is missing:\n" + "\n".join(wrong))
    return result


def command_build(args):
    OUT.mkdir(parents=True, exist_ok=True)
    failed = []
    for program in args.programs:
        for config in args.configs:
            start = time.monotonic()
            ok, log = build_one(program, config)
            (OUT / "logs").mkdir(exist_ok=True)
            (OUT / "logs" / f"{program}-{config}.log").write_text(log)
            print(f"{program:9} {config:16} {'ok' if ok else 'FAILED'} {time.monotonic() - start:.0f} s", flush=True)
            if not ok:
                failed.append(f"{program} {config}")
    if failed:
        sys.exit("failed to build: " + ", ".join(failed))


def output_of(cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


def sizes(path):
    stripped = OUT / "tmp" / "stripped"
    shutil.copy(path, stripped)
    subprocess.run(["strip", str(stripped)], capture_output=True)
    return {"bytes": path.stat().st_size, "stripped_bytes": stripped.stat().st_size}


def meta():
    info = {
        "chip": output_of(["sysctl", "-n", "machdep.cpu.brand_string"]),
        "macos": platform.mac_ver()[0],
        "date": time.strftime("%Y-%m-%d"),
        "rustc": output_of([RUSTC, "--version"]),
        "flags": {c: " ".join(v) for c, v in CONFIGS.items()},
    }
    if BLOOD:
        info["blood"] = subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny network*)"
                                        "(deny file-write*)", BLOOD, "--version"],
                                       capture_output=True, text=True).stdout.strip() or os.environ.get("BLOOD_VERSION", "")
    if RATTLE:
        import hashlib
        info["rattle_sha256"] = hashlib.sha256(Path(RATTLE).read_bytes()).hexdigest()
        build_info = Path(RATTLE).parent / "BUILDINFO"
        if build_info.exists():
            info["rattle_commit"] = build_info.read_text().splitlines()[0].split()[-1]
    return info


def command_measure(args):
    before = meta() if not os.environ.get("BENCH_SANDBOXED") else None
    if before is not None:
        os.environ["BENCH_META"] = json.dumps(before)
    in_sandbox()
    expected = checksums(args.configs, args.programs)
    data = {"meta": json.loads(os.environ["BENCH_META"]), "runs": args.runs, "programs": {}}
    for program in args.programs:
        data["programs"][program] = {c: {"runs": [], **sizes(binary(program, c))} for c in args.configs}
        for round_ in range(args.runs):
            order = args.configs if round_ % 2 == 0 else args.configs[::-1]
            for config in order:
                status, out, counters = run_counted(binary(program, config), OUT / "run")
                if status != 0 or out.strip() != expected[program]:
                    sys.exit(f"{program} {config}: wrong output in round {round_}")
                data["programs"][program][config]["runs"].append(counters)
        data["programs"][program]["output"] = expected[program]
        print("measured", program, flush=True)
    path = OUT / "results.json"
    path.write_text(json.dumps(data, indent=1) + "\n")
    print("wrote", path)


def command_wall(args):
    """Times prebuilt programs, round by round with the order of the configurations reversed every other
    round, and writes every single time with the load before and after its round. Nothing is left out here:
    report.py applies the rule about load."""
    in_sandbox()
    cfgs = args.configs
    cwd = OUT / "run"
    cwd.mkdir(parents=True, exist_ok=True)
    expected = checksums(cfgs, args.programs)
    path = Path(args.out).resolve() if args.out else OUT / f"wall-{args.machine}.json"
    data = {
        "machine": args.machine,
        "chip": output_of(["sysctl", "-n", "machdep.cpu.brand_string"]),
        "cpus": os.cpu_count(),
        "macos": platform.mac_ver()[0],
        "date": time.strftime("%Y-%m-%d"),
        "configs": cfgs,
        "rounds": [],
    }
    start = time.monotonic()
    longest = 0.0
    for number in range(args.rounds):
        # Never start a round that would not end in time.
        if time.monotonic() - start + longest > args.max_seconds:
            break
        round_start = time.monotonic()
        record = {"load_before": os.getloadavg()[0], "times": {}, "counters": {}}
        order = cfgs if number % 2 == 0 else cfgs[::-1]
        for program in args.programs:
            record["times"][program] = {}
            record["counters"][program] = {}
            for config in order:
                status, out, counters = run_counted(binary(program, config), cwd)
                if status != 0 or out.strip() != expected[program]:
                    sys.exit(f"{program} {config}: wrong output in round {number}")
                record["times"][program][config] = counters.pop("seconds")
                record["counters"][program][config] = counters
        record["load_after"] = os.getloadavg()[0]
        data["rounds"].append(record)
        path.write_text(json.dumps(data) + "\n")
        longest = max(longest, time.monotonic() - round_start)
        print(f"round {number + 1}: {time.monotonic() - round_start:.0f} s, load {record['load_before']:.1f} "
              f"-> {record['load_after']:.1f}", flush=True)
    print(f"wrote {path}: {len(data['rounds'])} rounds")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["build", "measure", "wall"])
    parser.add_argument("--runs", type=int)
    parser.add_argument("--programs", default=",".join(PROGRAMS), type=lambda s: s.split(","))
    parser.add_argument("--configs", default=None, type=lambda s: s.split(","))
    parser.add_argument("--machine", default="local", help="wall: a label for the data file (no personal names)")
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--max-seconds", type=int, default=420, help="wall: start no round that would end later")
    parser.add_argument("--out", help="wall: the data file")
    args = parser.parse_args()
    if args.command == "wall":
        # Built programs are enough: take what is in BENCH_OUT/bin. The baseline build of Rattle is many times
        # slower than the others and would take most of the time, so it is only counted, not timed.
        args.configs = args.configs or [c for c in CONFIGS if c != "rattle-baseline"
                                        and all(binary(p, c).exists() for p in args.programs)]
    args.configs = args.configs or configs()
    args.runs = args.runs or 5
    {"build": command_build, "measure": command_measure, "wall": command_wall}[args.command](args)


if __name__ == "__main__":
    main()
