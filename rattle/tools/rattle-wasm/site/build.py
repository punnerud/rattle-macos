#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""build.py --out FOLDER [--work FOLDER] [--jobs N]: writes the static page that runs Rattle programs as
WebAssembly. Experimental, not verified.

It builds the examples and every program test that expected.tsv lists as `same` with rattle-wasm, and writes
the folder that a web server can serve from any path. RATTLE_BIN and RATTLE_WASM_CACHE are those of
rattle-wasm. The folder is removed first if it has an index.html.

The programs are built with paths relative to the tree, so that no path of this machine gets into a module.
"""
import argparse
import base64
import concurrent.futures
import getpass
import gzip
import html
import importlib.machinery
import importlib.util
import json
import os
import platform
import shutil
import sys
import tempfile

SITE = os.path.dirname(os.path.realpath(__file__))
HERE = os.path.dirname(SITE)
TREE = os.path.dirname(os.path.dirname(HERE))
GENERATOR = os.path.join(TREE, "third_party", "rattle-wasm")
MOST_FOLDER_BYTES = 10_000_000

# id, title, what it shows, source, arguments (None: no field), input (None: no field)
EXAMPLES = [
    ("hello", "Hello", "Prints a line, fills a vector and adds it up.", "tools/rattle-wasm/example/main.rt",
     None, None),
    ("primes", "Primes and factors", "Computes with a sieve, iterators and an enum.",
     "tests/first_programs/prime_explorer/src/main.rt", None, None),
    ("words", "Word frequency", "Uses the heap: strings, vectors and sorting.",
     "tests/first_programs/word_frequency/src/main.rt", None, None),
    ("panic", "A panic", "A meter that stops on Sunday: a subtraction overflows. The message is in the output.",
     "tests/first_programs/meter_ring_buffer/src/main.rt", None, None),
    ("greet", "Your text", "Reads the arguments and the input that you type here.",
     "tools/rattle-wasm/site/examples/greet.rt", "Ada Grace",
     "The quick brown fox\njumps over the extraordinarily lazy dog.\n"),
]

LICENSES = [
    ("LICENSE.txt", os.path.join(TREE, "LICENSE")),
    ("NOTICE.txt", os.path.join(TREE, "NOTICE")),
    ("rattle-wasm-NOTICE.txt", os.path.join(GENERATOR, "NOTICE")),
    ("RATTLEFORGE-CHANGES.md", os.path.join(GENERATOR, "RATTLEFORGE-CHANGES.md")),
    ("rattle-wasm-changes.md", os.path.join(GENERATOR, "README.md")),
]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


def command_module():
    """rattle-wasm, with every source named relative to the tree."""
    command = load("rattle_wasm_command", os.path.join(HERE, "rattle-wasm"))
    command.LIBRARY = "library"
    planned = command.planned

    def relative(program, work):
        plan = planned(program, work)
        for row in plan["rattle"]:
            row["root"] = os.path.relpath(row["root"], TREE)
        return plan

    command.planned = relative
    return command


def write_module(command, program, work, path):
    os.makedirs(work, exist_ok=True)
    module = command.module_of(program, work, False)
    with open(path, "wb") as f:
        f.write(gzip.compress(module, 9, mtime=0))


def left_out(test, included):
    """What the page says about the tests that aren't in it, from expected.tsv."""
    rows = test.table()
    refused = [why for result, why in rows.values() if result == "refused"]
    signals = sum(1 for why in refused if "signal" in why and "threads" in why)
    threads = sum(1 for why in refused if why == "threads")
    calls = len(refused) - signals - threads
    text = ("%d tests are refused when the module is built: %d use threads, %d use sockets or other system calls "
            "that the host doesn't have, and %d uses signals and threads." % (len(refused), threads, calls, signals))
    more = len(rows) - included - len(refused)
    if more:
        text += " %d more are left out to keep the page small." % more
    return len(rows), text


def example_section(identifier, title, what, source, arguments, data):
    with open(os.path.join(TREE, source), encoding="utf-8") as f:
        code = f.read()
    fields = ""
    if arguments is not None:
        fields += ('<label>Arguments, separated by spaces\n<input class="args" type="text" value="%s" '
                   'autocomplete="off" autocapitalize="off" spellcheck="false"></label>\n' % html.escape(arguments))
    if data is not None:
        fields += ('<label>Input\n<textarea class="input" rows="4" spellcheck="false">%s</textarea></label>\n'
                   % html.escape(data))
    return """<section class="card example" id="{id}" data-module="modules/{id}.wasm.gz" aria-labelledby="{id}-title">
<h2 id="{id}-title">{title}</h2>
<p>{what}</p>
<pre class="source" tabindex="0" role="region" aria-label="Source of {title}"><code>{code}</code></pre>
{fields}<button type="button" class="run" disabled>Run</button>
<button type="button" class="stop" disabled>Stop</button>
<p class="status" role="status"></p>
<pre class="output" tabindex="0" role="region" aria-label="Output of {title}"></pre>
</section>
""".format(id=identifier, title=html.escape(title), what=html.escape(what), code=html.escape(code), fields=fields)


def test_entry(test, package, a):
    """What the self-test holds one module against, as test.py does."""
    status, data, _, arguments, output = test.declared(package, a)
    encoded = lambda b: None if b is None else base64.b64encode(b).decode()
    name = package[len("tests/"):]
    if a["name"] != name.split("/")[-1]:
        name += " (%s)" % a["name"]
    slug = (package[len("tests/"):] + "-" + a["name"]).replace("/", "-")
    return {"name": name, "module": "tests/%s.wasm.gz" % slug, "status": status, "output": encoded(output),
            "input": encoded(data or b""), "arguments": arguments,
            "variables": dict({"PATH": "/usr/bin:/bin"}, **a.get("variables", {}))}


def size_of(folder):
    return sum(os.path.getsize(os.path.join(at, name)) for at, _, names in os.walk(folder) for name in names)


def private_words():
    """What must not be in the folder: paths and names of this machine."""
    words = ["/Users/", "/Volumes/", TREE, os.path.expanduser("~"), getpass.getuser(), platform.node()]
    return [w.encode() for w in words if len(w) > 3]


def leaks(folder):
    found = []
    words = private_words()
    for at, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(at, name)
            with open(path, "rb") as f:
                data = f.read()
            if name.endswith(".gz"):
                data = gzip.decompress(data)
            # The repository's address has its owner's name in it, and is meant to be there.
            data = data.replace(b"github.com/punnerud/rattle-mpe", b"")
            found += ["%s has %s" % (os.path.relpath(path, folder), w.decode()) for w in words if w in data]
    return found


def main():
    parser = argparse.ArgumentParser(description="Writes the static page. Experimental, not verified.")
    parser.add_argument("--out", required=True)
    parser.add_argument("--work")
    parser.add_argument("--jobs", type=int, default=2)
    options = parser.parse_args()
    out = os.path.abspath(options.out)
    work = os.path.abspath(options.work or tempfile.mkdtemp(prefix="rattle-wasm-site-"))
    if os.path.isdir(out) and os.listdir(out):
        if not os.path.isfile(os.path.join(out, "index.html")):
            sys.exit("error: %s isn't empty and has no index.html; it is left alone" % out)
        shutil.rmtree(out)
    for folder in ("modules", "tests", "host", "licenses"):
        os.makedirs(os.path.join(out, folder), exist_ok=True)

    test = load("rattle_wasm_test", os.path.join(HERE, "test.py"))
    command = command_module()
    os.chdir(TREE)
    print("generator and library", flush=True)
    command.generator(False)
    command.library_mir(False)

    for example in EXAMPLES:
        identifier, source = example[0], example[3]
        print("example", identifier, flush=True)
        write_module(command, source, os.path.join(work, "example-" + identifier),
                     os.path.join(out, "modules", identifier + ".wasm.gz"))

    rows = test.table()
    wanted = [(p, a) for p, a in test.program_tests() if rows.get((p, a["name"]), ("",))[0] == "same"]

    def one(item):
        package, a = item
        entry = test_entry(test, package, a)
        at = os.path.join(work, entry["module"][len("tests/"):-len(".wasm.gz")])
        os.makedirs(at, exist_ok=True)
        write_module(command, test.crates_file(package, a, at), at, os.path.join(out, entry["module"]))
        print("test", entry["name"], flush=True)
        return entry

    with concurrent.futures.ThreadPoolExecutor(options.jobs) as pool:
        entries = list(pool.map(one, wanted))

    for name in ("host.mjs", "files.mjs", "streams.mjs"):
        shutil.copyfile(os.path.join(GENERATOR, "host", name), os.path.join(out, "host", name))
    for name in ("app.js", "worker.js", "style.css"):
        shutil.copyfile(os.path.join(SITE, name), os.path.join(out, name))
    for name, path in LICENSES:
        shutil.copyfile(path, os.path.join(out, "licenses", name))
    open(os.path.join(out, ".nojekyll"), "w").close()

    def page(included):
        total, text = left_out(test, included)
        with open(os.path.join(SITE, "index.template.html"), encoding="utf-8") as f:
            result = f.read()
        result = result.replace("{{INCLUDED}}", str(included)).replace("{{TOTAL}}", str(total))
        result = result.replace("{{LEFT_OUT}}", html.escape(text, quote=False))
        result = result.replace("{{EXAMPLES}}", "".join(example_section(*e) for e in EXAMPLES))
        with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
            f.write(result)
        with open(os.path.join(out, "tests.json"), "w", encoding="utf-8") as f:
            json.dump(entries[:included], f, separators=(",", ":"))

    # The smallest modules first, as many as fit.
    entries.sort(key=lambda e: os.path.getsize(os.path.join(out, e["module"])))
    included = len(entries)
    page(included)
    while size_of(out) > MOST_FOLDER_BYTES and included:
        included -= 1
        os.remove(os.path.join(out, entries[included]["module"]))
        entries.pop()
        page(included)
    entries.sort(key=lambda e: e["name"])
    page(included)

    found = leaks(out)
    if found:
        sys.exit("error: names of this machine are in the folder:\n" + "\n".join(found[:20]))
    print("wrote %s: %d examples, %d tests, %d bytes" % (out, len(EXAMPLES), included, size_of(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
