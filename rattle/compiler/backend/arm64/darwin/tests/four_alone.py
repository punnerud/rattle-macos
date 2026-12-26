#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""four_alone.py [--also NAME]: asks this Mac's dlsym whether one of mmap, mprotect, munmap and pthread_create shares its
address with another function that the proofs ask about. That none does is assumed of macOS (`FourAlone`).

The names are read from the specs, so that what is asked here is what is assumed: `spoken_texts` in lemmas/System.antt and
the runtime's table of functions, which is proved to be that of macOS (NamedRows.antt). Three more names of the
assumption are places of the model's own inside functions, which libSystem doesn't export, so no Mac can be asked about
them. `--also NAME` adds a name, to see the test fail: `--also __mprotect`."""
import ctypes, os, re, sys

BACKEND = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
LIST = f"{BACKEND}/arm64/darwin/lemmas/System.antt"
ROWS = f"{BACKEND}/runtime/specs/NamedRows.antt"
FOUR = ("mmap", "mprotect", "munmap", "pthread_create")


def names(system, rows):
    """The C names, from the two texts."""
    part = re.search(r"-- FOUR-ALONE NAMES BEGIN\n(.*?)-- FOUR-ALONE NAMES END", system, re.S)
    listed = re.findall(r'"([^"]+)"', re.sub(r"--[^\n]*", "", part[1])) if part else []
    table = re.findall(r'^  \("\w+", "(\w+)", \w+\),$', rows, re.M)
    if not set(FOUR) <= set(listed) or len(table) < 60: raise ValueError(f"the specs have another form: {len(listed)} names, {len(table)} rows")
    return list(dict.fromkeys(listed + table))


def shared(wanted, address):
    """Each pair of one of the four and another name with the same address. `address` gives none for a name that isn't there."""
    there = {name: address(name) for name in wanted}
    if missing := [name for name in FOUR if there.get(name) is None]: raise ValueError(f"libSystem has no {', '.join(missing)}")
    return [(four, name) for four in FOUR for name, at in there.items() if name != four and at == there[four]], sorted(n for n, at in there.items() if at is None)


def main(also):
    if sys.platform != "darwin": sys.exit("only a Mac can be asked")
    # The names of one library and what it takes along, as our linker's two-level namespace looks them up.
    system = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    def address(name):
        try: return ctypes.cast(getattr(system, name), ctypes.c_void_p).value
        except AttributeError: return None
    with open(LIST) as a, open(ROWS) as b: wanted = names(a.read(), b.read()) + also
    pairs, missing = shared(wanted, address)
    print(f"macOS {os.uname().release} (Darwin): {len(wanted) - len(missing)} of {len(wanted)} names found" + (f"; not found: {', '.join(missing)}" if missing else ""))
    for four, name in pairs: print(f"SHARED: {name} has the address of {four}")
    if pairs: sys.exit(1)
    print("none of the four shares its address with another of these names")


if __name__ == "__main__":
    # No `match`: macOS's own python3 is 3.9.
    words = sys.argv[1:]
    if not words: main([])
    elif len(words) == 2 and words[0] == "--also": main(words[1:])
    else: sys.exit(__doc__)
