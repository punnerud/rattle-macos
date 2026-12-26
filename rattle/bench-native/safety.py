#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The same small faults in Rust, Blood and Rattle MPE: builds and runs each one and records what happened.

    safety.py run      compile and run every program in safety/ (writes results/safety.json)
    safety.py prove    give the functions in safety/proof/ to Rattle's prover (writes results/proofs.json)

Tools are found as for run.py. `prove` proves the library it needs on its first run (BENCH_OUT/prove-cache).
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import run

HERE = Path(__file__).resolve().parent
SAFETY = HERE / "safety"
RESULTS = HERE / "results"
FAULTS = {
    "index": "Index out of range",
    "overflow": "Integer overflow",
    "divzero": "Division by zero",
    "unwrap": "Unwrap of nothing",
    "dangling": "Reference kept while the vector grows",
    "race": "Data race",
    "uninit": "Read of a variable never set",
    "dangling_raw": "Use after free, through a raw pointer",
    "race_raw": "Data race, through a raw pointer",
    "uninit_raw": "Read of uninitialised heap memory, raw",
}
COLUMNS = ["rust", "rust-checked", "blood", "rattle-dialect", "rattle-plain"]


def execute(target, cwd):
    """Runs a fault program inside the sandbox."""
    done = subprocess.run(["/usr/bin/sandbox-exec", "-p", run.profile(), str(target)], cwd=cwd,
                          capture_output=True, text=True, errors="replace", timeout=120)
    return done.returncode, (done.stdout + done.stderr).strip()


def first_error(log):
    lines = log.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("error") or line.startswith("["):
            return line.strip()
    return lines[-1].strip() if lines else ""


def build(name, column, work):
    """Returns (path or None, the compiler's words)."""
    target = work / "bin" / f"{name}-{column}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    env = dict(os.environ)
    if column.startswith("rust"):
        cmd = [run.RUSTC, *run.CONFIGS[column], "-o", str(target), str(SAFETY / f"{name}.rs")]
        cwd = work
    elif column == "blood":
        package = work / "blood" / name
        package.mkdir(parents=True, exist_ok=True)
        ffi = '    ffi: Ffi { symbols: ["malloc", "free"] }\n' if name.endswith("_raw") else ""
        (package / "package.blood").write_text(
            f'Package {{\n    name: "bench"\n    version: "0.1.0"\n    entry: "bench.main"\n{ffi}}}\n')
        shutil.copy(SAFETY / "blood" / f"{name}.blood", package / "main.blood")
        for d in ("home", "tmp"):
            (run.OUT / d).mkdir(parents=True, exist_ok=True)
        cmd = ["/usr/bin/sandbox-exec", "-p", run.profile(), str(Path(run.BLOOD).resolve()), "build",
               *run.CONFIGS["blood"], "-o", str(target)]
        env = {"HOME": str(run.OUT / "home"), "TMPDIR": str(run.OUT / "tmp"),
               "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "BLOOD_JOBS": run.JOBS}
        cwd = package
    else:
        source = SAFETY / f"{name}.rs" if column == "rattle-dialect" else SAFETY / "plain" / f"{name}.rt"
        crates = work / "crates" / f"{column}-{name}.crates"
        crates.parent.mkdir(exist_ok=True)
        crates.write_text(f"{name} {source} std\n")
        env.setdefault("RATTLE_STORE", str(run.OUT / "rattle-store"))
        rattle_work = work / "rattle" / f"{column}-{name}"
        cmd = [str(HERE.parent / "tools" / "rattle-mac" / "build.sh"), str(crates), "-o", str(target),
               "--work", str(rattle_work), "--jobs", run.JOBS]
        cwd = work
    done = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, errors="replace")
    log = done.stdout + done.stderr
    if column.startswith("rattle") and done.returncode:
        err = work / "rattle" / f"{column}-{name}" / "selfbuild.err"
        log = err.read_text(errors="replace") + log if err.exists() else log
        # selfbuild leaves the compiler's words of a failed step in the store.
        store = Path(env["RATTLE_STORE"])
        for stderr in sorted(store.glob(f"**/failed/{name}.*object/stderr"), key=lambda p: p.stat().st_mtime)[-1:]:
            log = stderr.read_text(errors="replace")
    return (target if done.returncode == 0 and target.exists() else None), log


def command_run():
    work = run.OUT / "safety"
    (work / "run").mkdir(parents=True, exist_ok=True)
    results = {}
    for name in FAULTS:
        results[name] = {}
        for column in COLUMNS:
            if column == "blood" and not run.BLOOD or column.startswith("rattle") and not run.RATTLE:
                continue
            if column == "blood" and not (SAFETY / "blood" / f"{name}.blood").exists():
                continue
            target, log = build(name, column, work)
            if target is None:
                record = {"outcome": "refused when compiling", "words": first_error(log)}
            else:
                status, out = execute(target, work / "run")
                words = out.splitlines()
                # The line that says why, if the program said anything.
                why = next((w for w in words if any(k in w for k in ("panicked", "trap", "failure", "overflow",
                                                                     "divide", "bounds", "unwrap"))), "")
                if status == 0:
                    record = {"outcome": "undetected", "status": 0, "words": " / ".join(words[:2])}
                else:
                    record = {"outcome": "stopped at run time", "status": status, "words": why or " / ".join(words[:2])}
                if name == "race_raw" and status == 0:
                    record["five_runs"] = [out] + [execute(target, work / "run")[1] for _ in range(4)]
            record["words"] = record["words"].replace(str(HERE.parent) + "/", "").replace(str(run.OUT), "out")
            results[name][column] = record
            print(f"{name:13} {column:15} {record['outcome']:24} {record['words'][:90]}", flush=True)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "safety.json").write_text(json.dumps(results, indent=1) + "\n")


def command_prove():
    work = run.OUT / "proofs"
    work.mkdir(parents=True, exist_ok=True)
    cache = os.environ.get("RATTLE_PROVE_CACHE", str(run.OUT / "prove-cache"))
    results = {}
    for source in sorted((SAFETY / "proof").iterdir()):
        cmd = [str(HERE.parent / "tools" / "prove" / "rattle-prove"), "--prove-only", "--rattle", run.RATTLE,
               "--cache", cache, "--work", str(work / source.name), "--threads", run.JOBS,
               "--target", "aarch64-macos", f"fault={source},core"]
        done = subprocess.run(cmd, cwd=work, capture_output=True, text=True, errors="replace")
        log = done.stdout + done.stderr
        (work / f"{source.name}.log").write_text(log)
        words = first_error(log) if done.returncode else ""
        results[source.name] = {"accepted": done.returncode == 0, "status": done.returncode,
                                "words": words.replace(str(HERE.parent) + "/", "")}
        print(f"{source.name:22} {'accepted' if done.returncode == 0 else 'REFUSED'} {words[:100]}", flush=True)
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / "proofs.json").write_text(json.dumps(results, indent=1) + "\n")


def main():
    if sys.argv[1:] == ["run"]:
        command_run()
    elif sys.argv[1:] == ["prove"]:
        command_prove()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
