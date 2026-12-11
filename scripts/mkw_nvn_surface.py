"""Compare a private NVN2 catalog with the checked-out runtime.

Presence in a dispatch table never means an implementation is complete or used.
No database, raw instructions or proprietary output belongs in the public tree.
"""
import argparse
import collections
import csv
import gzip
import io
import json
import pathlib
import re
import sqlite3
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def table(source, marker):
    # Match the actual initializer, not declarations or function calls.
    match = re.search(r"\b" + re.escape(marker) + r"\s*\[\s*\]\s*=\s*\{(.*?)\n\};", source, re.S)
    if not match:
        raise ValueError(f"missing table: {marker}")
    return re.sub(r"/\*.*?\*/|//[^\n]*", "", match[1], flags=re.S)


def native_cpu_forwards(gfx):
    if "g_native_cpu_sdk" not in gfx:
        return []
    proc = re.search(r"^static void \*nvn_proc\(const char \*name\)\s*\{(.*?)^\}",
                     gfx, re.M | re.S)
    guarded = re.search(r"^    if \(!fn && g_native_cpu_sdk\) \{(.*?)^    \}",
                        proc[1], re.M | re.S) if proc else None
    if guarded is None:
        raise ValueError("native CPU resolver changed; review parser")
    body = guarded[1]
    pattern = re.compile(
        r'\s*(if|else if) \(o2n_strcmp\(name, "(nvn\w+)"\) == 0\) \{\s*'
        r'fn = \(void \*\)\(uintptr_t\)\(g_native_cpu_sdk \+ O2N_NVN_CPU_\w+_RVA\);\s*}')
    names = []
    while body.strip():
        route = pattern.match(body)
        if not route or route[1] != ("else if" if names else "if"):
            raise ValueError("unrecognized native CPU route")
        names.append(route[2])
        body = body[route.end():]
    if not names:
        raise ValueError("empty native CPU resolver")
    return names


def classify(runtime, state, gfx):
    entries = {}
    stubs = set(re.findall(r"^\s*S2\((nvn\w+),\s*\w+\)", runtime, re.M))
    unsupported = set(re.findall(
        r"^static void\s+(nvn\w+)\s*\([^;{}]*\)\s*\{\s*"
        r"(?:\(void\)\w+;\s*)*unsupported\(c,\s*U_\w+\);\s*\}", runtime, re.M))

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
                if direct in stubs:
                    add(direct, "s2_stub")
                elif direct in unsupported:
                    add(direct, "unsupported_command")
                else:
                    add(direct, category)
            elif ignored:
                add(ignored, "ignored")
            else:
                add(alias, "alias")
            body = body[match.end():]
    if not stubs <= entries.keys():
        raise ValueError("unregistered S2 stub")
    if not unsupported <= entries.keys():
        raise ValueError("unregistered unsupported command")
    if not re.search(r'o2n_strcmp\(name,\s*"nvnDeviceGetProcAddress"\)\s*==\s*0\)\s*\{\s*return\s+\(void\s*\*\)\(uintptr_t\)&hk_nvn_get_proc_address;', gfx):
        raise ValueError("special GetProcAddress resolver changed; review parser")
    add("nvnDeviceGetProcAddress", "special")
    for name in native_cpu_forwards(gfx):
        add(name, "native_cpu_forward")
    return entries


def validate_build_ids(actual_ids, expected_ids):
    if len(actual_ids) != len(expected_ids) or dict(actual_ids) != expected_ids:
        raise ValueError("catalog build IDs do not match checked-out profile")


def classify_rows(rows, entries, expected_count):
    names = {row[1] for row in rows}
    if (len(rows) != expected_count or len(names) != expected_count or
            [row[0] for row in rows] != list(range(expected_count)) or
            any(not isinstance(name, str) or not re.fullmatch(r"nvn\w+", name, re.ASCII)
                for name in names)):
        raise ValueError("unexpected or duplicate NVN2 catalog entries")
    result = [(idx, name, hex(rva), refs, entries.get(name, "missing"), "unknown")
              for idx, name, rva, refs in rows]
    return result, sorted(entries.keys() - names)


def matrix(db, entries, expected_ids, expected_count=731):
    validate_build_ids(db.execute("SELECT module, build_id FROM modules").fetchall(), expected_ids)
    rows = db.execute("SELECT idx, name, sdk_rva, main_string_xrefs FROM nvn2 ORDER BY idx").fetchall()
    return classify_rows(rows, entries, expected_count)


def reports_member(archive, path):
    members = [member for member in archive.infolist() if member.filename.replace("\\", "/") == path]
    if len(members) != 1:
        raise ValueError(f"expected one reports archive member: {path}")
    return archive.open(members[0])


def reports_matrix(path, entries, expected_ids, expected_count=731):
    with zipfile.ZipFile(path) as archive:
        with reports_member(archive, "inventory.json") as inventory:
            try:
                actual_ids = [(module["module"], module["build_id"])
                              for module in json.load(inventory)["modules"]]
                validate_build_ids(actual_ids, expected_ids)
            except (KeyError, TypeError) as exc:
                raise ValueError("invalid build IDs in reports inventory") from exc
        with io.TextIOWrapper(reports_member(archive, "catalog/nvn2.tsv"),
                              encoding="utf-8", newline="") as catalog:
            reader = csv.DictReader(catalog, delimiter="\t")
            if reader.fieldnames != ["idx", "name", "name_rva", "pointer_slot", "sdk_rva",
                                     "main_string_xrefs"]:
                raise ValueError("invalid NVN2 reports catalog header")
            try:
                rows = [(int(row["idx"]), row["name"], int(row["sdk_rva"], 16),
                         int(row["main_string_xrefs"])) for row in reader]
            except (TypeError, ValueError) as exc:
                raise ValueError("invalid values in NVN2 reports catalog") from exc
    rows.sort(key=lambda row: row[0])
    return classify_rows(rows, entries, expected_count)


def resolver_slots(db, resolver, source, names):
    """Find named proc slots from one resolver function, never from all text.
    Fail closed on changed decompiler format or ambiguous relocations.
    """
    assignments = re.findall(
        r"\(\*param_2\)\(param_1,&DAT_([0-9a-fA-F]+)\);\s*\*DAT_([0-9a-fA-F]+)\s*=\s*\w+;",
        source)
    slots = {}
    got_seen, target_seen = set(), set()
    for name_rva, got_rva in assignments:
        a, b = int(name_rva, 16), int(got_rva, 16)
        name_rows = db.execute(
            "SELECT text FROM code_strings WHERE module='main' AND rva=?", (a,)).fetchall()
        target_rows = db.execute(
            "SELECT addend FROM relocations WHERE module='main' AND rva=? AND kind=1027",
            (b,)).fetchall()  # R_AARCH64_RELATIVE
        if len(name_rows) != 1 or len(target_rows) != 1:
            raise ValueError("ambiguous resolver name or slot relocation")
        name = name_rows[0][0]
        name = name if name.startswith("nvn") else "nvn" + name
        target = target_rows[0][0]
        if name in slots or b in got_seen or target in target_seen or target is None or target <= 0:
            raise ValueError("duplicate or invalid resolver name/slot")
        slots[name] = (a, b, target)
        got_seen.add(b)
        target_seen.add(target)
    if set(slots) != set(names):
        raise ValueError(f"resolver coverage mismatch ({len(slots)}/{len(names)})")
    if got_seen & target_seen:
        raise ValueError("resolver GOT and destination slots overlap")
    return slots


def resolver_source(db, root, rva):
    record = db.execute(
        "SELECT c_file,status FROM functions WHERE module='main' AND rva=?", (rva,)).fetchone()
    if not record or record[1] != "ok" or not record[0]:
        raise ValueError("resolver pseudocode unavailable or not decompiled")
    root = root.resolve()
    path = (root / record[0]).resolve()
    if not path.is_relative_to(root):
        raise ValueError("resolver pseudocode path escaped private root")
    with gzip.open(path, "rt", encoding="utf-8") as f:
        text = f.read()
    marker = re.compile(r"/\* ==== main\+0x" + format(rva, "x") + r"\b")
    matches = list(marker.finditer(text))
    if len(matches) != 1:
        raise ValueError("resolver function section missing or duplicate")
    m = matches[0]
    end = text.find("/* ====", m.end())
    return text[m.start():end if end >= 0 else len(text)]


def crossrefs(db, rows, resolver, slots):
    """Merge reference sites from native and Ghidra indexes. These are
    references to slots, not calls, and not proof of execution.
    """
    result = []
    for idx, name, sdk, _name_refs, category, _execution in rows:
        a, b, target = slots[name]
        sites = set()
        callers = set()
        for table_name, caller in (("static_refs", "source_function"), ("ghidra_refs", "caller")):
            for site, func in db.execute(
                f"SELECT site,{caller} FROM {table_name} WHERE module='main' "
                f"AND target IN (?,?) AND ({caller} IS NULL OR {caller}<>?)",
                (b, target, resolver)):
                sites.add(site)
                if func is not None and func >= 0:
                    callers.add(func)
        result.append((idx, name, sdk, category, hex(a), hex(b), hex(target),
                       len(sites), len(callers),
                       ";".join(hex(x) for x in sorted(callers)[:12]),
                       "static non-loader references; not execution" if sites else
                       "no indexed non-loader refs; not proof unused"))
    return result


def private_output(path, root, source):
    out = path.resolve()
    if out.is_relative_to(root) and not out.is_relative_to(root / "private"):
        raise ValueError("output must stay outside public checkout")
    if out == source.resolve():
        raise ValueError("output must not overwrite the input catalog")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("database", type=pathlib.Path, nargs="?", help="private SQLite catalog")
    source.add_argument("--reports-zip", type=pathlib.Path, help="private MKW-INFORMES.zip catalog")
    p.add_argument("--output", type=pathlib.Path, help="private TSV; outside checkout or in private/")
    p.add_argument("--root", type=pathlib.Path, default=ROOT)
    p.add_argument("--pseudocode-root", type=pathlib.Path, help="private extracted handoff root")
    p.add_argument("--resolver-rva", type=lambda s: int(s, 0), help="MAIN bulk resolver RVA")
    p.add_argument("--crossrefs-output", type=pathlib.Path, help="private slot reference TSV")
    args = p.parse_args()
    if any(x is not None for x in (args.pseudocode_root, args.resolver_rva, args.crossrefs_output)) and not all(
            x is not None for x in (args.pseudocode_root, args.resolver_rva, args.crossrefs_output)):
        p.error("cross-reference mode requires --pseudocode-root, --resolver-rva and --crossrefs-output")
    if args.reports_zip is not None and args.crossrefs_output is not None:
        p.error("cross-reference mode requires a SQLite catalog")
    root = args.root.resolve()
    profile = (root / "games/mario-kart-world/versions/917504/version.ini").read_text()
    ids = dict(re.findall(r"^module_id\s*=\s*(\w+)\s+([0-9a-f]{64})\s*$", profile, re.M))
    if len(ids) != 5:
        raise ValueError("expected five profile module IDs")
    entries = classify(*[(root / path).read_text() for path in
                         ("src/runtime/nvn.c", "src/common/nvn_state.c", "src/runtime/gfx.c")])
    refs = None
    if args.reports_zip is not None:
        rows, extra = reports_matrix(args.reports_zip, entries, ids)
    else:
        with sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True) as db:
            rows, extra = matrix(db, entries, ids)
            if args.crossrefs_output:
                pseudocode = resolver_source(db, args.pseudocode_root, args.resolver_rva)
                slots = resolver_slots(db, args.resolver_rva, pseudocode, [r[1] for r in rows])
                refs = crossrefs(db, rows, args.resolver_rva, slots)
    print("catalog entries:", len(rows))
    for category, count in sorted(collections.Counter(r[4] for r in rows).items()):
        print(f"{category}: {count}")
    print("runtime-only:", len(extra))
    print("MAIN name references (not call evidence):", sum(r[3] > 0 for r in rows))
    if refs is not None:
        print("APIs with non-resolver references:", sum(r[7] > 0 for r in refs))
        print("Reference sites (sum per API):", sum(r[7] for r in refs))
        for category, count in sorted(collections.Counter(r[3] for r in refs if r[7]).items()):
            print(f"referenced {category}: {count}")
        out = private_output(args.crossrefs_output, root, args.database)
        with out.open("x", newline="", encoding="utf-8") as stream:
            w = csv.writer(stream, delimiter="\t")
            w.writerow(("idx", "name", "sdk_rva", "entry_kind", "main_name_rva", "main_got_rva",
                        "main_slot_rva", "non_resolver_reference_sites", "non_resolver_functions",
                        "sample_caller_rvas", "evidence_limit"))
            w.writerows(refs)
    if args.output:
        out = private_output(args.output, root, args.reports_zip or args.database)
        with out.open("x", newline="", encoding="utf-8") as stream:
            w = csv.writer(stream, delimiter="\t")
            w.writerow(("idx", "name", "sdk_rva", "main_name_xrefs", "entry_kind", "execution"))
            w.writerows(rows)


if __name__ == "__main__":
    main()
