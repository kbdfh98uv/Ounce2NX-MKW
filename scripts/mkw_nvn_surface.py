"""Compare a private NVN2 SQLite catalog with the checked-out runtime.

Presence in a dispatch table never means an implementation is complete or used.
No database, raw instructions or proprietary output belongs in the public tree.
"""
import argparse
import collections
import csv
import pathlib
import re
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parents[1]


def table(source, marker):
    # Match the actual initializer, not declarations or function calls.
    match = re.search(r"\b" + re.escape(marker) + r"\s*\[\s*\]\s*=\s*\{(.*?)\n\};", source, re.S)
    if not match:
        raise ValueError(f"missing table: {marker}")
    return re.sub(r"/\*.*?\*/|//[^\n]*", "", match[1], flags=re.S)


def classify(runtime, state, gfx):
    entries = {}
    stubs = set(re.findall(r"^\s*S2\((nvn\w+),\s*\w+\)", runtime, re.M))

    def add(name, category):
        if name in entries:
            raise ValueError(f"duplicate entry: {name}")
        entries[name] = category

    for source, marker, category in ((runtime, "g_entries", "runtime"),
                                      (state, "o2n_nvn_state_entries", "state")):
        body = table(source, marker)
        # Consume the full table, rejecting unexpected registration syntax.
        pattern = re.compile(r'\s*(?:E\((nvn\w+)\)|EI\("(nvn\w+)"\)|\{"(nvn\w+)",\s*\(void\s*\*\)\s*&(?:nvn\w+)\})\s*,')
        while body.strip():
            match = pattern.match(body)
            if not match:
                raise ValueError(f"unrecognized entry in {marker}: {body[:80]!r}")
            direct, ignored, alias = match.groups()
            if direct:
                add(direct, "s2_stub" if direct in stubs else category)
            elif ignored:
                add(ignored, "ignored")
            else:
                add(alias, "alias")
            body = body[match.end():]
    if not stubs <= entries.keys():
        raise ValueError("unregistered S2 stub")
    if not re.search(r'o2n_strcmp\(name,\s*"nvnDeviceGetProcAddress"\)\s*==\s*0\)\s*\{\s*return\s+\(void\s*\*\)\(uintptr_t\)&hk_nvn_get_proc_address;', gfx):
        raise ValueError("special GetProcAddress resolver changed; review parser")
    add("nvnDeviceGetProcAddress", "special")
    return entries


def matrix(db, entries, expected_ids, expected_count=731):
    actual_ids = dict(db.execute("SELECT module, build_id FROM modules"))
    if actual_ids != expected_ids:
        raise ValueError("catalog build IDs do not match checked-out profile")
    rows = db.execute("SELECT idx, name, sdk_rva, main_string_xrefs FROM nvn2 ORDER BY idx").fetchall()
    if len(rows) != expected_count or len({r[1] for r in rows}) != expected_count or [r[0] for r in rows] != list(range(expected_count)):
        raise ValueError("unexpected or duplicate NVN2 catalog entries")
    result = [(idx, name, hex(rva), refs, entries.get(name, "missing"), "unknown")
              for idx, name, rva, refs in rows]
    return result, sorted(entries.keys() - {r[1] for r in rows})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("database", type=pathlib.Path)
    p.add_argument("--output", type=pathlib.Path, help="private TSV; outside checkout or in private/")
    p.add_argument("--root", type=pathlib.Path, default=ROOT)
    args = p.parse_args()
    root = args.root.resolve()
    profile = (root / "games/mario-kart-world/versions/917504/version.ini").read_text()
    ids = dict(re.findall(r"^module_id\s*=\s*(\w+)\s+([0-9a-f]{64})\s*$", profile, re.M))
    if len(ids) != 5:
        raise ValueError("expected five profile module IDs")
    entries = classify(*[(root / path).read_text() for path in
                         ("src/runtime/nvn.c", "src/common/nvn_state.c", "src/runtime/gfx.c")])
    with sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        rows, extra = matrix(db, entries, ids)
    print("catalog entries:", len(rows))
    for category, count in sorted(collections.Counter(r[4] for r in rows).items()):
        print(f"{category}: {count}")
    print("runtime-only:", len(extra))
    print("MAIN name references (not call evidence):", sum(r[3] > 0 for r in rows))
    if args.output:
        out = args.output.resolve()
        if out.is_relative_to(root) and not out.is_relative_to(root / "private"):
            raise ValueError("output must stay outside public checkout")
        if out == args.database.resolve():
            raise ValueError("output must not overwrite database")
        with out.open("x", newline="", encoding="utf-8") as stream:
            w = csv.writer(stream, delimiter="\t")
            w.writerow(("idx", "name", "sdk_rva", "main_name_xrefs", "entry_kind", "execution"))
            w.writerows(rows)


if __name__ == "__main__":
    main()
