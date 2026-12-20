"""Build a separate experimental MKW pack from a completed local Windows job.

Never select it, change the normal build result or write to the SD.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools/shaders")]
import mkw_first_boot as boot
import o2n_shbuild as build
import o2n_hmma_compact as compact

# Sorted 8-byte keys and SHA256 of each full entry (bindings + DKSH) from
# the offline validation in docs/mkw/research/shaders/ndsr-hmma-validation.md.
REVIEWED = "25a4aaf943af4d981765fdba87c9c54bdb80bb801e1a2b9b26b6acf4febffe7f"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def entries_digest(entries):
    h = hashlib.sha256()
    for key, data in sorted(entries.items()):
        h.update(bytes.fromhex(key))
        h.update(hashlib.sha256(data).digest())
    return h.hexdigest()


def check_failures(path, keys):
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f, delimiter="\t"))
    require(len(rows) == len(keys) == 30 and {r[0] for r in rows if r} == keys,
            "Se esperaban exactamente los 30 errores NDSR.")
    for key, stage, result, detail in rows:
        match = build.TGSI_LIMIT.fullmatch(detail)
        require(stage == "cs" and result == "uam_failed" and match and int(match[1]) > 65472,
                "Error distinto del limite TGSI en " + key)


def candidates(work, keys, uam):
    check_failures(work / "failed.txt", keys)
    folder = work / "hmma-candidates"
    report = load(folder / "candidates.json")
    require(report["status"] == "experimental_candidate_only" and set(report["shaders"]) == keys,
            "Los candidatos no corresponden a los 30 NDSR.")
    jobs = build.load_jobs(str(work))
    result = {}
    for key, rec in report["shaders"].items():
        require(rec["status"] == "candidate" and rec["uam"] == uam and
                re.fullmatch(key + r"-[0-9a-f]{16}\.dksh", rec["file"]),
                "Candidato incompatible o sin compilar " + key)
        path = folder / rec["file"]
        job = jobs[key]
        info = compact.dksh_info(path, job["local"], job["shared"])
        meta = load(work / "glsl" / (key + ".json"))
        require(info["scratch_per_warp"] <= boot.shpack.SMALL_SCRATCH and
                meta["key"] == key and meta["stage"] == "cs" and not meta.get("notes"),
                "Recursos incompatibles en " + key)
        data = path.read_bytes()
        blob, skip, drop = boot.shpack.entry(meta, data)
        require(not skip and not drop and hashlib.sha256(data).hexdigest() == rec["module_sha256"],
                "Modulo alterado o enlaces incompletos en " + key)
        result[key] = blob
    require(entries_digest(result) == REVIEWED,
            "Los 30 modulos o sus enlaces difieren de la referencia experimental.")
    return result


def prepare(inventory, work, pack, output):
    expected = boot.expected_inventory(inventory)
    with inventory.open(encoding="utf-8", newline="") as f:
        keys = {row["key"] for row in csv.DictReader(f, delimiter="\t")
                if row["stage"] == "cs" and "#agl_ndsr.pck#NDSR@" in row["source"]}
    require(len(keys) == 30 and len(expected) >= 11581,
            "Inventario incompleto o distinto del perfil MKW 917504.")
    require(not any((pack.parent / n).exists() for n in ("shaders.fix.pack", "shaders.sbuf")),
            "Se necesita un paquete base sin archivos de reemplazo.")
    actual = boot.pack_inventory(pack)
    require(actual == {k: v for k, v in expected.items() if k not in keys},
            "El paquete parcial no corresponde al inventario sin los 30 NDSR.")
    tools = load(work / "tools.json")
    receipt = load(pack.parent / boot.shpack.RECORD_NAME)
    require(boot.compiler_report(pack, len(actual))["pack_uam_current"] and
            receipt["uam"] == tools["uam"] and receipt["uam_id"] == tools["uam_id"],
            "Compilador distinto del usado para el paquete.")
    extra = candidates(work, keys, tools["uam"])
    entries, _ = boot.shpack.read_pack(str(pack))
    entries.update(extra)
    ordered = sorted(entries)
    output.mkdir(parents=True, exist_ok=True)
    # A unique folder also prevents a stale fix or later part overriding this pack.
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        target = Path(tmp) / "shaders.pack"
        boot.shpack.write_part(str(target), ordered, [entries[k] for k in ordered])
        build.write_uam_record(str(target), tools)
        require(boot.pack_inventory(target) == expected and
                boot.shpack.read_pack(str(target))[0] == entries, "Error de lectura del paquete.")
        final = output / ("NDSR-experimental-" + Path(tmp).name)
        Path(tmp).rename(final)
    print(f"{len(actual)} + {len(extra)} = {len(expected)} shaders. Cobertura del inventario local.")
    print("Experimental. Sin validar en GPU real. Mesh y Task quedan fuera. No se instala ni se selecciona.")
    print(final / "shaders.pack")
    return final / "shaders.pack"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("portable", type=Path, help="Carpeta que contiene Ounce2NX.exe y data")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--pack", type=Path)
    args = parser.parse_args()
    data = args.portable.resolve() / "data"
    sub = Path("mario-kart-world/917504")
    work = args.work or data / "work" / sub
    pack = args.pack or data / "output/packs" / sub / "shaders.pack"
    try:
        prepare(work / "extract/shaders.tsv", work / "build", pack, ROOT.parent / "NDSR")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"No se genero el paquete experimental. {exc}")


if __name__ == "__main__":
    main()
