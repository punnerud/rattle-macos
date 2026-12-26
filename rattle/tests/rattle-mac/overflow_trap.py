# SPDX-License-Identifier: Apache-2.0
"""overflow_trap.py WORK: a program that runs out of stack ends by SIGTRAP, at the runtime's `brk #0`.

The proofs' trusted spec of Darwin says that this word ends a process as an overflow does (`break_word` in
compiler/backend/arm64/darwin/specs/System.antt). The word is read from the built program, not from the proofs.
RATTLE_BIN names the compiler."""

import os
import signal
import subprocess
import sys

SOURCE = """#[unconfined]
fn main() {
    println!("{}", recurse(1_000_000_000));
}

#[inline(never)]
fn recurse(depth: u64) -> u64 {
    if depth == 0 { 0 } else { recurse(depth - 1) + 1 }
}
"""

BRK_0 = 0xD4200000


def fail(message):
    sys.exit(f"FAIL: {message}")


def words(program):
    """The words of the program's code, by address."""
    listing = subprocess.run(["otool", "-X", "-t", program], check=True, capture_output=True, text=True).stdout
    found = {}
    for line in listing.splitlines():
        address, *rest = line.split()
        for index, word in enumerate(rest):
            found[int(address, 16) + 4 * index] = int(word, 16)
    return found


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: overflow_trap.py WORK")
    work = os.path.abspath(sys.argv[1])
    os.makedirs(work, exist_ok=True)
    program = os.path.join(work, "overflow")
    with open(program + ".rt", "w") as out:
        out.write(SOURCE)
    with open(program + ".crates", "w") as out:
        out.write("overflow  overflow.rt std\n")
    build = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../tools/rattle-mac/build.sh")
    subprocess.run([os.environ.get("BUILD_BASH", "/opt/homebrew/bin/bash"), build, program + ".crates", "-o", program,
                    "--store", os.path.join(work, "store")], stdin=subprocess.DEVNULL, check=True)

    ended = subprocess.run([program], capture_output=True)
    if ended.returncode != -signal.SIGTRAP:
        fail(f"the program ended with {ended.returncode}, not by SIGTRAP ({-signal.SIGTRAP}): {ended.stderr[-200:]}")
    print("PASS: a program that runs out of stack ends by SIGTRAP")

    names = subprocess.run(["nm", program], check=True, capture_output=True, text=True).stdout
    at = [int(line.split()[0], 16) for line in names.splitlines() if line.split()[-1] == "_overflow"]
    if len(at) != 1:
        fail(f"{len(at)} symbols named _overflow")
    code = words(program)
    if code.get(at[0]) != BRK_0:
        fail(f"the word at _overflow is {code.get(at[0])}, not {BRK_0:#x}")
    # `BRK #n` is 0xD4200000 with `n` from bit 5. No other one is there, so the signal came from this word.
    others = {address: word for address, word in code.items() if word & 0xFFE0001F == 0xD4200000 and address != at[0]}
    if others:
        fail("other `brk` words: " + ", ".join(f"{a:#x}: {w:#x}" for a, w in sorted(others.items())[:5]))
    print(f"PASS: _overflow holds {BRK_0:#x} (brk #0), and it is the program's only brk")


main()
