#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Writes the tables of docs/BENCHMARKS.md and its chart from the data in results/.

    report.py            results/counts-*.json and results/wall-*.json -> tables and chart
The page's text is by hand; only what stands between `<!-- begin:X -->` and `<!-- end:X -->` is replaced.
"""
import json
import math
import re
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "docs" / "BENCHMARKS.md"
CHART = HERE.parent / "docs" / "assets" / "benchmarks.svg"
NAMES = {"rust": "Rust", "rust-checked": "Rust, overflow checks", "blood": "Blood",
         "rattle-baseline": "Rattle baseline", "rattle-o3": "Rattle O3", "rattle-o3-whole": "Rattle O3 whole"}


def load_limit(cpus):
    """A round is left out if the 1-minute load before or after it is above half the processors plus one.
    (Fixed before any data was taken; the benchmark itself is a load of about one.)"""
    return cpus / 2 + 1


def median(data, program, config, key):
    return statistics.median(r[key] for r in data["programs"][program][config]["runs"])


def geomean(values):
    return math.exp(sum(map(math.log, values)) / len(values))


def number(value):
    if value >= 100:
        return f"{value:,.0f}"
    return f"{value:.1f}" if value >= 10 else f"{value:.2f}"


def table(data, value, scale, ratio_to="rust", mean=True):
    configs = list(next(iter(data["programs"].values())).keys() - {"output"})
    configs = [c for c in NAMES if c in configs]
    lines = ["| Program | " + " | ".join(NAMES[c] for c in configs) + " |",
             "|---|" + "---:|" * len(configs)]
    ratios = {c: [] for c in configs}
    for program in data["programs"]:
        base = value(data, program, ratio_to)
        cells = []
        for c in configs:
            v = value(data, program, c)
            ratios[c].append(v / base)
            cells.append(number(v / scale) if c == ratio_to else f"{number(v / scale)} ({v / base:.2f}x)")
        lines.append(f"| {program} | " + " | ".join(cells) + " |")
    if mean:
        lines.append("| geometric mean of the ratios to Rust | " +
                     " | ".join(f"{geomean(ratios[c]):.2f}x" for c in configs) + " |")
    return "\n".join(lines)


def counts_tables(data):
    def of(key):
        return lambda d, p, c: median(d, p, c, key)

    def size(d, p, c):
        return d["programs"][p][c]["stripped_bytes"]

    return {
        "cycles": table(data, of("cycles"), 1e6),
        "instructions": table(data, of("instructions"), 1e6),
        "memory": table(data, of("peak_bytes"), 2 ** 20),
        "size": table(data, size, 1024),
    }


def spread(values):
    ordered = sorted(values)
    return ordered[int(0.1 * (len(ordered) - 1))], ordered[int(round(0.9 * (len(ordered) - 1)))]


def data_programs():
    """The programs of the counts, so that a timing run which lacks one says so."""
    return list(json.loads(sorted((HERE / "results").glob("counts-*.json"))[-1].read_text())["programs"])


def wall_tables(files):
    """A machine may have several runs (files with the same machine name), each of some of the programs."""
    if not files:
        return "No wall time: no quiet machine was available. Nothing about speed in seconds is claimed."
    machines = {}
    for path in files:
        d = json.loads(path.read_text())
        m = machines.setdefault(d["machine"], {"info": d, "times": {}, "configs": set(d["configs"]),
                                               "rounds": 0, "left_out": 0})
        m["configs"] &= set(d["configs"])
        kept = [r for r in d["rounds"] if max(r["load_before"], r["load_after"]) <= load_limit(d["cpus"])]
        m["rounds"] += len(d["rounds"])
        m["left_out"] += len(d["rounds"]) - len(kept)
        for r in kept:
            for program, times in r["times"].items():
                m["times"].setdefault(program, []).append(times)
    out = ["| Machine | Chip | macOS | Processors | Load limit | Rounds | Rounds left out |",
           "|---|---|---|---:|---:|---:|---:|"]
    for name, m in machines.items():
        d = m["info"]
        out.append(f"| {name} | {d['chip']} | {d['macos']} | {d['cpus']} | {load_limit(d['cpus']):g} "
                   f"| {m['rounds']} | {m['left_out']} |")
    used = {name: m for name, m in machines.items() if m["times"]}
    if not used:
        return "\n".join(out + ["", "Every round was left out, so no wall time is given."])
    configs = [c for c in NAMES if all(c in m["configs"] for m in used.values()) and c != "rust"]
    programs = [p for p in data_programs() if any(p in m["times"] for m in used.values())]
    missing = [f"{p} on {name}" for name, m in used.items() for p in data_programs() if p not in m["times"]]
    if missing:
        out += ["", "Not timed: " + ", ".join(missing) + "."]
    out += ["", "Time as a ratio to Rust, taken round by round on the same machine: the geometric mean over the "
            "rounds kept, and in brackets the 10th and 90th percentile. With more than one machine, the last "
            "column gives each of them the same weight.", ""]
    many = len(used) > 1
    out += ["| Program | Config | " + " | ".join(used) + (" | all machines" if many else "") + " |",
            "|---|---|" + "---:|" * (len(used) + many)]
    overall = {(name, c): [] for name in used for c in configs}
    for p in programs:
        for c in configs:
            cells, means, every = [], [], []
            for name, m in used.items():
                if p not in m["times"]:
                    cells.append("not run")
                    continue
                ratios = [t[c] / t["rust"] for t in m["times"][p]]
                lo, hi = spread(ratios)
                cells.append(f"{geomean(ratios):.2f} ({lo:.2f}-{hi:.2f})")
                means.append(geomean(ratios))
                every += ratios
                overall[name, c].append(geomean(ratios))
            lo, hi = spread(every)
            if many:
                cells.append(f"{geomean(means):.2f} ({lo:.2f}-{hi:.2f})")
            out.append(f"| {p} | {NAMES[c]} | " + " | ".join(cells) + " |")
    for name in used:
        out += ["", f"Over the programs timed on {name}, the geometric mean: " +
                ", ".join(f"{NAMES[c]} {geomean(overall[name, c]):.2f}x" for c in configs) + " of Rust's time."]
    out += ["", "Median seconds of Rust's build on each machine, for scale (not to be averaged across chips):", "",
            "| Program | " + " | ".join(f"{n} ({m['info']['chip']})" for n, m in used.items()) + " |",
            "|---|" + "---:|" * len(used)]
    for p in programs:
        out.append(f"| {p} | " + " | ".join(
            f"{statistics.median(t['rust'] for t in m['times'][p]):.3f}" if p in m["times"] else "not run"
            for m in used.values()) + " |")
    return "\n".join(out)


def variant_ratios(v, case, config):
    """Cycles without the generator's, against Rust's with the same seed."""
    base = {r["seed"]: r["cycles"] - r["gen_cycles"] for r in v["cases"][case]["rust"]}
    return [(r["cycles"] - r["gen_cycles"]) / base[r["seed"]] for r in v["cases"][case][config]]


def variants_table(v):
    configs = [c for c in NAMES if c in v["meta"]["configs"] and c != "rust"]
    lines = [f"Counted on an {v['meta']['chip']}, {len(v['meta']['seeds'])} seeds. Rust's column is the median "
             "of its cycles without the generator, in millions; the others are the median ratio to Rust with the "
             "same seed, and in brackets the smallest and the largest.", "",
             "| Case | Rust | " + " | ".join(NAMES[c] for c in configs) + " |",
             "|---|---:|" + "---:|" * len(configs)]
    for case in v["cases"]:
        own = [r["cycles"] - r["gen_cycles"] for r in v["cases"][case]["rust"]]
        cells = []
        for c in configs:
            ratios = variant_ratios(v, case, c)
            cells.append(f"{statistics.median(ratios):.2f} ({min(ratios):.2f}-{max(ratios):.2f})")
        lines.append(f"| {case} | {number(statistics.median(own) / 1e6)} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def total_with_random(data, v):
    """The geometric mean of the cycle table with the random hashmap case in place of the program `hashmap`."""
    configs = [c for c in NAMES if c in v["meta"]["configs"] and c in next(iter(data["programs"].values()))]
    old, new = [], []
    for c in configs:
        ratios = {p: median(data, p, c, "cycles") / median(data, p, "rust", "cycles") for p in data["programs"]}
        old.append(f"{geomean(list(ratios.values())):.2f}x")
        ratios["hashmap"] = statistics.median(variant_ratios(v, "hmap-large-50", c))
        new.append(f"{geomean(list(ratios.values())):.2f}x")
    return "\n".join(["The total with the random hashmap case `hmap-large-50` in place of `hashmap` (lookups in "
                      "insertion order), and the old total:", "",
                      "| Geometric mean of cycle ratios | " + " | ".join(NAMES[c] for c in configs) + " |",
                      "|---|" + "---:|" * len(configs),
                      "| with the random hashmap case | " + " | ".join(new) + " |",
                      "| with `hashmap` in insertion order | " + " | ".join(old) + " |"])


def chart(data):
    """Cycles as a ratio to Rust, per program, on a logarithmic axis."""
    series = [("rattle-o3", "#257de0"), ("blood", "#f47230")]
    programs = list(data["programs"])
    ratios = {(p, c): median(data, p, c, "cycles") / median(data, p, "rust", "cycles")
              for p in programs for c, _ in series}
    low = min(0.25, min(ratios.values()) / 1.6)
    high = max(4.0, max(ratios.values()) * 1.6)
    left, width, row, top = 90, 520, 34, 62

    def x(v):
        return left + width * (math.log(v) - math.log(low)) / (math.log(high) - math.log(low))

    height = top + row * len(programs) + 34
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{left + width + 60}" height="{height}" '
           f'viewBox="0 0 {left + width + 60} {height}" font-family="-apple-system, Helvetica, Arial, sans-serif" '
           'font-size="12" role="img" aria-label="CPU cycles as a ratio to Rust, per program">',
           f'<rect width="100%" height="100%" fill="#ffffff"/>',
           f'<text x="10" y="20" font-size="14" fill="#191919">CPU cycles compared with Rust (lower is better)</text>']
    at = 10
    for c, colour in series:
        out.append(f'<rect x="{at}" y="32" width="10" height="10" rx="2" fill="{colour}"/>'
                   f'<text x="{at + 15}" y="41" fill="#666666">{NAMES[c]}</text>')
        at += 110
    for tick in [0.125, 0.25, 0.5, 1, 2, 4, 8, 16, 32, 64, 128, 256]:
        if low <= tick <= high:
            strong = "#666666" if tick == 1 else "#e7e7e7"
            out.append(f'<line x1="{x(tick):.1f}" y1="{top - 6}" x2="{x(tick):.1f}" y2="{height - 26}" '
                       f'stroke="{strong}" stroke-width="1"/><text x="{x(tick):.1f}" y="{height - 10}" '
                       f'fill="#666666" text-anchor="middle">{"Rust" if tick == 1 else f"{tick:g}x"}</text>')
    for i, p in enumerate(programs):
        y = top + row * i
        out.append(f'<text x="{left - 8}" y="{y + 16}" fill="#191919" text-anchor="end">{p}</text>')
        for k, (c, colour) in enumerate(series):
            v = ratios[p, c]
            a, b = sorted((x(1), x(v)))
            out.append(f'<rect x="{a:.1f}" y="{y + 3 + 12 * k}" width="{max(b - a, 1):.1f}" height="10" '
                       f'rx="2" fill="{colour}"><title>{p}, {NAMES[c]}: {v:.2f}x</title></rect>'
                       f'<text x="{(b + 4) if v >= 1 else (a - 4):.1f}" y="{y + 12 + 12 * k}" fill="#666666" '
                       f'font-size="10" text-anchor="{"start" if v >= 1 else "end"}">{v:.2f}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


SHORT = {"refused when compiling": "refused when compiling", "stopped at run time": "stopped at run time",
         "undetected": "**undetected**"}
# The function in safety/proof/ that stands for each fault; `unwrap` claims #[never_panics].
PROVED = {"index": "index", "overflow": "overflow", "divzero": "divzero", "unwrap": "unwrap",
          "dangling_raw": "raw", "uninit_raw": "raw", "race_raw": "race_raw"}


def safety_table():
    faults = {"index": "Index out of range", "overflow": "Integer overflow", "divzero": "Division by zero",
              "unwrap": "Unwrap of nothing", "dangling": "Reference kept while the vector grows",
              "race": "Data race", "uninit": "Read of a variable never set",
              "dangling_raw": "Use after free, raw pointer", "race_raw": "Data race, raw pointer",
              "uninit_raw": "Read of uninitialised memory, raw pointer"}
    ran = json.loads((HERE / "results" / "safety.json").read_text())
    proofs_path = HERE / "results" / "proofs.json"
    proofs = json.loads(proofs_path.read_text()) if proofs_path.exists() else {}
    columns = [("rust", "Rust release"), ("rust-checked", "Rust, overflow checks"), ("blood", "Blood"),
               ("rattle-dialect", "Rattle, Rust dialect, not proved"), ("rattle-plain", "Plain Rattle, not proved")]
    lines = ["| Fault | " + " | ".join(n for _, n in columns) + " | Plain Rattle, `--prove` |",
             "|---|" + "---|" * (len(columns) + 1)]
    for fault, title in faults.items():
        cells = [SHORT[ran[fault][c]["outcome"]] if c in ran[fault] else "not run" for c, _ in columns]
        if fault not in PROVED:
            # The compiler refuses these before any proof would start.
            cells.append(cells[-1])
        else:
            name = PROVED[fault]
            bad, good = proofs.get(f"{name}.rt"), proofs.get(f"{name}_ok.rt")
            if not bad or not good:
                cells.append("not run")
            elif not bad["accepted"] and good["accepted"]:
                cells.append("refused by the proof")
            elif bad["accepted"]:
                cells.append("**accepted by the proof**")
            else:
                cells.append("not shown (the correct form was refused too)")
        lines.append(f"| {title} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def put(text, name, body):
    pattern = re.compile(f"(<!-- begin:{name} -->\n).*?(<!-- end:{name} -->)", re.S)
    if not pattern.search(text):
        raise SystemExit(f"the page has no place for {name}")
    return pattern.sub(lambda m: m[1] + body + "\n" + m[2], text)


def main():
    counts = sorted((HERE / "results").glob("counts-*.json"))
    data = json.loads(counts[-1].read_text())
    text = PAGE.read_text()
    for name, body in counts_tables(data).items():
        text = put(text, name, body)
    text = put(text, "wall", wall_tables(sorted((HERE / "results").glob("wall-*.json"))))
    text = put(text, "safety", safety_table())
    found = sorted((HERE / "results").glob("variants-*.json"))
    if found:
        v = json.loads(found[-1].read_text())
        text = put(text, "variants", variants_table(v))
        text = put(text, "total", total_with_random(data, v))
    CHART.write_text(chart(data))
    PAGE.write_text(text)


if __name__ == "__main__":
    main()
