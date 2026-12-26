#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The variants: input from a seed, the generator counted apart. See README.md.

    variants.py build [--configs ...]   build every variant program
    variants.py measure [--configs ...] [--seeds 11,99] [--out FILE]
                                        run every case on every seed, in every configuration

Tools are found as for run.py. Without --seeds the ten of variants/seeds.txt are used.
"""
import argparse
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import run

HERE = Path(__file__).resolve().parent
VARIANTS = HERE / "variants"
WORK = run.OUT / "variants"
DEFAULT = "rust,rust-checked,blood"


def lines(name):
    return [l.split() for l in (VARIANTS / name).read_text().splitlines() if l.strip() and not l.startswith("#")]


def programs():
    return sorted({case[1] for case in lines("cases.txt")})


def binary(program, config):
    return WORK / "bin" / f"{program}-{config}"


def build(configs):
    failed = []
    for program in programs():
        for config in configs:
            target = binary(program, config)
            target.parent.mkdir(parents=True, exist_ok=True)
            source = VARIANTS / f"{program}.rs"
            env, cwd = None, run.OUT
            if config.startswith("rust"):
                cmd = [run.RUSTC, *run.CONFIGS[config], "-o", str(target), str(source)]
            elif config == "blood":
                package = WORK / "blood-pkg" / program
                package.mkdir(parents=True, exist_ok=True)
                (package / "package.blood").write_text(
                    'Package {\n    name: "bench"\n    version: "0.1.0"\n    entry: "bench.main"\n}\n')
                shutil.copy(VARIANTS / "blood" / f"{program}.blood", package / "main.blood")
                for d in ("home", "tmp"):
                    (run.OUT / d).mkdir(parents=True, exist_ok=True)
                cmd = ["/usr/bin/sandbox-exec", "-p", run.profile(), str(Path(run.BLOOD).resolve()), "build",
                       "-o", str(target), *run.CONFIGS[config]]
                env = {"HOME": str(run.OUT / "home"), "TMPDIR": str(run.OUT / "tmp"),
                       "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "BLOOD_JOBS": run.JOBS}
                cwd = package
            else:
                crates = WORK / "crates" / f"{program}.crates"
                crates.parent.mkdir(parents=True, exist_ok=True)
                crates.write_text(f"{program} {source} std\n")
                env = dict(__import__("os").environ)
                env.setdefault("RATTLE_STORE", str(run.OUT / "rattle-store"))
                cmd = [str(HERE.parent / "tools" / "rattle-mac" / "build.sh"), str(crates), "-o", str(target),
                       "--work", str(WORK / "rattle-work" / f"{program}-{config}"), "--jobs", run.JOBS,
                       *run.CONFIGS[config]]
            done = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
            ok = done.returncode == 0 and target.exists()
            print(f"{program:10} {config:16} {'ok' if ok else 'FAILED'}", flush=True)
            if not ok:
                (WORK / f"{program}-{config}.log").write_text(done.stdout + done.stderr)
                failed.append(f"{program}-{config}")
    if failed:
        sys.exit("failed to build: " + ", ".join(failed))


def counted(program, config, args):
    status, out, counters = run.run_counted(binary(program, config), run.OUT, args)
    if status != 0:
        sys.exit(f"DIFF: {program} {config} {' '.join(args)} ended with status {status}")
    return out.strip(), counters


def measure(configs, seeds, path):
    run.in_sandbox()
    data = {"meta": {"chip": run.output_of(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"]),
                     "macos": platform.mac_ver()[0], "seeds": seeds, "configs": configs}, "cases": {}}
    for name, program, *args in lines("cases.txt"):
        case = data["cases"][name] = {c: [] for c in configs}
        for seed in seeds:
            sums = {}
            for config in configs:
                out, full = counted(program, config, [seed, *args, "run"])
                sums[config] = out
                _, gen = counted(program, config, [seed, *args, "gen"])
                case[config].append({"seed": seed, "cycles": full["cycles"], "gen_cycles": gen["cycles"],
                                     "instructions": full["instructions"], "gen_instructions": gen["instructions"],
                                     "peak_bytes": full["peak_bytes"]})
            if len(set(sums.values())) != 1:
                sys.exit(f"DIFF: {name} seed {seed}: {sums}")
        print(f"measured {name}", flush=True)
        path.write_text(json.dumps(data) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["build", "measure"])
    parser.add_argument("--configs", default=DEFAULT)
    parser.add_argument("--seeds")
    parser.add_argument("--out", default=str(run.OUT / "variants.json"))
    args = parser.parse_args()
    configs = args.configs.split(",")
    if args.command == "build":
        build(configs)
    else:
        seeds = args.seeds.split(",") if args.seeds else [row[0] for row in lines("seeds.txt")]
        measure(configs, seeds, Path(args.out))


if __name__ == "__main__":
    main()
