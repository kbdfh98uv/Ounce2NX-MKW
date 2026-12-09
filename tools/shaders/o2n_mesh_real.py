"""Private targeted MKW mesh pipeline. No inferred activation or game data in Git.

prepare: capture validated BAHS records and original variation candidates,
         retaining ambiguous groups and exact raw identities.
translate: run the existing Ampere translator on captured mesh/task and
           candidate pixel stages, then generate wrappers and bindings.
review/build is deliberately separate: see mesh-real-pack.md.
"""
import argparse
import collections
import hashlib
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import o2n_shextract as parser
import o2n_mesh_extract as extract
import o2n_mesh_body as body
import o2n_mesh_wrap as wrap
import o2n_mesh_sph as sph

MEMBER = "DrivePassShaderDefault.sharcb"
STEM = re.compile(r"(ts|ms|ps)-([0-9a-f]{16})-([0-9a-f]{64})")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def dump(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def stem_for(st, ctl, code):
    return f"{st}-{parser.shader_key(ctl, code)}-{digest(ctl+code)}"

def find_bahs(data, label, member=MEMBER, depth=0):
    """Target only the requested archive member; accept an explicit BAHS file."""
    if depth > 8:
        raise ValueError("nested archive depth limit")
    magic = data[:4]
    if magic == parser.ZSTD_MAGIC:
        d = parser.zstd_decompress(data)
        if d is None:
            raise ValueError("Zstandard unavailable; use the shader tools venv")
        yield from find_bahs(d, label, member, depth+1)
    elif magic == b"BAHS":
        yield label, data
    elif magic == b"SARC":
        for name, payload in parser.o2n_agl.sarc_members(data):
            # Inspect exact requested member; also traverse nested wrappers.
            if name == member or pathlib.PurePosixPath(name).name == member:
                yield from find_bahs(payload, label+"#"+name, member, depth+1)
            elif payload[:4] == b"SARC":
                yield from find_bahs(payload, label+"#"+name, member, depth+1)
    elif depth == 0:
        raise ValueError("expected BAHS, SARC or zstd archive")

def split_mesh_variations(records, mask, by_offset):
    """Candidate boundaries from the observed BAHS kind/mask contract.

    In the supplied Drive archive mask 0x32 has repeating (1,4,5)
    pixel/task/mesh records; mask 0x22 has repeating (1,5) pixel/mesh.
    Validate the ENTIRE range first, including control stage agreement.
    No partial recovery, reordering, or pairing across program boundaries.
    Other layouts remain unsupported. Results still need linkage review.
    """
    patterns = {0x32: ((1,"ps"),(4,"ts"),(5,"ms")),
                0x22: ((1,"ps"),(5,"ms"))}
    pat = patterns.get(mask)
    if not pat or not records or len(records) % len(pat):
        raise ValueError("ambiguous or incomplete variation")
    for i,(a,k) in enumerate(records):
        if a not in by_offset:
            raise ValueError("unresolved record")
        expected_kind,expected_stage = pat[i % len(pat)]
        if k != expected_kind or by_offset[a][0] != expected_stage:
            raise ValueError("variation kind/order/stage mismatch")
    return [records[i:i+len(pat)] for i in range(0,len(records),len(pat))]


def capture_bahs(data, label, inv, pixels):
    groups = []
    entries, _, note = parser.o2n_agl.bahs(data, label, parser.nvn2_ctl, parser.nvn2_stage, groups=groups)
    by_offset = {}
    for off, ctl, code in entries:
        st = parser.nvn2_stage(ctl, code)
        if not parser.nvn2_ok(ctl, code):
            raise ValueError("BAHS control/code length mismatch")
        ident = stem_for(st, ctl, code)
        if off in by_offset:
            raise ValueError("duplicate descriptor offset")
        by_offset[off] = (st, ident, ctl, code)
        if st in ("ts", "ms"):
            inv.add(st, parser.shader_key(ctl, code), bytes(ctl), bytes(code),
                    f"{label}#BAHS@{off:#x}", note)
    report = []
    covered = set()
    for group, lo, hi, records, mask in groups:
        if not any(a in by_offset and by_offset[a][0] in ("ts","ms") for a, _ in records):
            continue
        covered.update(a for a,k in records if a in by_offset)
        def make_row(items, sub, first, last):
            return dict(source=label, variation=group, subvariation=sub, stage_mask=mask,
                        record_range=[first,last],
                        records=[dict(offset=a,kind=k,shader=by_offset[a][1] if a in by_offset else None)
                                 for a,k in items], status="blocked")
        try:
            chunks=split_mesh_variations(records,mask,by_offset)
        except ValueError as e:
            row=make_row(records,None,lo,hi);row["reason"]=str(e);report.append(row);continue
        for sub,chunk in enumerate(chunks):
            first=lo+sub*len(chunk)
            row=make_row(chunk,sub,first,first+len(chunk));report.append(row)
            stages={by_offset[a][0]:by_offset[a][1:] for a,_ in chunk}
            ms,mc,mk=stages["ms"]
            try:
                mf=extract.facts("ms",mc,mk)
                if mf["has_task"] != ("ts" in stages):
                    raise ValueError("mesh task flag disagrees with variation")
                if "ts" in stages:
                    _,tc,tk=stages["ts"]
                    if extract.facts("ts",tc,tk)["payload_bytes"]!=mf["payload_bytes"]:
                        raise ValueError("task/mesh payload mismatch")
            except ValueError as e:
                row["reason"]=str(e);continue
            ps,pc,pk=stages["ps"]
            for ext,blob in ((".ctl",pc),(".code",pk)):
                p=pixels/(ps+ext)
                if not p.exists():p.write_bytes(blob)
                elif p.read_bytes()!=blob:raise ValueError("pixel identity collision")
            try:row["sph"]=sph.audit(mc,mk,pk)
            except ValueError as e:row["sph"]=dict(blockers=[str(e)],review_required=True)
            row.update(status="candidate",task=stages["ts"][0] if "ts" in stages else None,
                       mesh=ms,pixel=ps,review_required=True)
    for off,(st,ident,_,_) in by_offset.items():
        if st in ("ts","ms") and off not in covered:
            report.append(dict(source=label,offset=off,shader=ident,status="blocked",
                               reason="no validated variation group"))
    return report, note

def prepare(archive, dest, member=MEMBER):
    archive,dest=map(pathlib.Path,(archive,dest))
    if dest.exists():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".mesh-real-",dir=dest.parent) as tmp:
        work=pathlib.Path(tmp)/"capture";work.mkdir()
        inv=extract.Inventory(work/"mesh");pixels=work/"pixels";pixels.mkdir()
        data=archive.read_bytes()
        found=list(find_bahs(data,archive.name,member))
        if len(found)!=1:
            raise ValueError(f"expected exactly one target BAHS; found {len(found)}")
        label,raw=found[0]
        rows,note=capture_bahs(raw,label,inv,pixels)
        inventory=inv.finish()
        # Stable source binding for review; not proof of original ABI/linkage.
        for i,r in enumerate(rows):r["id"]=i
        report=dict(schema=1,archive_sha256=digest(data),member_sha256=digest(raw),
                    source=label,parser_note=note,mesh_records=inventory["records"],
                    unique_stage_keys=inventory["unique_stage_keys"],raw_variants=inventory["raw_variants"],
                    candidates=sum(r["status"]=="candidate" for r in rows),
                    unique_candidates=len({(r["task"],r["mesh"],r["pixel"]) for r in rows if r["status"]=="candidate"}),groups=rows,
                    runtime_ready=False)
        dump(work/"pairing.json",report)
        os.rename(work,dest)
    return report

def pixel_jobs(capture, out):
    """Use identical NVN2 fragment body and stage-bank rules to shbuild."""
    rows=load(capture/"pairing.json")["groups"]
    ids=sorted({r["pixel"] for r in rows if r["status"]=="candidate"})
    out.mkdir(parents=True,exist_ok=False)
    jobs=[]
    for ident in ids:
        m=STEM.fullmatch(ident)
        if not m or m[1]!="ps":raise ValueError("invalid pixel identity")
        ctl=(capture/"pixels"/(ident+".ctl")).read_bytes()
        code=(capture/"pixels"/(ident+".code")).read_bytes()
        if not parser.nvn2_ok(ctl,code) or parser.nvn2_stage(ctl,code)!="ps" or stem_for("ps",ctl,code)!=ident:
            raise ValueError("pixel capture identity mismatch")
        ilen=struct.unpack_from("<I",ctl,0x38)[0]
        start,end=struct.unpack_from("<II",ctl,0x40)
        if not 0x80<=ilen<=start<=end==len(code) or ilen%16:
            raise ValueError("invalid pixel instruction/constant bounds")
        fn=out/(ident+".body");fn.write_bytes(code[:ilen])
        job=dict(key=ident,stage="ps",stage_bank=29,code=str(fn.resolve()))
        if start<end:
            c1=out/(ident+".c1");c1.write_bytes(code[start:end]);job["c1"]=str(c1.resolve())
        jobs.append(job)
    dump(out/"jobs.json",jobs)
    return jobs

def translate(capture, dest, xlate, host=None):
    """Keep failures and per-stage reports. Never promote body-only output."""
    from o2n_shbuild import xlate_argv
    capture,dest=map(pathlib.Path,(capture,dest))
    dest.mkdir(parents=True,exist_ok=False)
    xlate=pathlib.Path(xlate).resolve(strict=True)
    jobs,layout=body.prepare(capture/"mesh",dest/"body")
    pixels=pixel_jobs(capture,dest/"pixel-jobs")
    results=[]
    for mode,inputs,output,rows in (
            ("mesh-body",dest/"body"/"jobs.json",dest/"mesh-glsl",jobs),
            ("glsl",dest/"pixel-jobs"/"jobs.json",dest/"pixel-glsl",pixels)):
        output.mkdir()
        rc=0
        if rows:
            argv=xlate_argv(str(xlate))+[mode,str(inputs.resolve()),str(output.resolve())]
            if host:argv.append(str(pathlib.Path(host).resolve(strict=True)))
            with (dest/(mode+".log")).open("wb") as log:
                rc=subprocess.run(argv,stdout=log,stderr=subprocess.STDOUT,timeout=3600).returncode
        passed=[];artifacts={}
        for j in rows:
            key=j["key"];meta=output/(key+".json");src=output/(key+".glsl")
            if not (meta.is_file() and src.is_file()):continue
            r=load(meta)
            if r.get("key")==key and r.get("stage")==j["stage"] and src.stat().st_size:
                passed.append(key)
                artifacts[key]=dict(glsl=digest(src.read_bytes()),reflection=digest(meta.read_bytes()))
        results.append(dict(mode=mode,requested=len(rows),passed=passed,artifacts=artifacts,returncode=rc))
    wrapped=wrap.prepare(dest/"body",dest/"mesh-glsl",dest/"wrapped")
    report=dict(schema=1,candidates=load(capture/"pairing.json")["candidates"],
                capture_sha256=digest((capture/"pairing.json").read_bytes()),
                xlate_sha256=digest(xlate.read_bytes()),host_sha256=digest(pathlib.Path(host).read_bytes()) if host else None,
                layout_blocked=sum(bool(r["blockers"]) for r in layout),
                translations=results,wrapped=sum(r.get("resource_binding")=="planned" for r in wrapped),
                runtime_ready=False)
    dump(dest/"translation.json",report)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("prepare");a.add_argument("archive");a.add_argument("out");a.add_argument("--member",default=MEMBER)
    a=sub.add_parser("translate");a.add_argument("capture");a.add_argument("out");a.add_argument("--xlate",required=True);a.add_argument("--host")
    args=p.parse_args()
    try:
        if args.cmd=="prepare":
            r=prepare(args.archive,args.out,args.member)
            print("mesh/task keys=%d records=%d candidates=%d; review required" % (r["unique_stage_keys"],r["mesh_records"],r["candidates"]))
        else:
            r=translate(args.capture,args.out,args.xlate,args.host)
            print("translated mesh/pixel: %s; wrappers with bindings: %d; review required" %
                  (", ".join("%d/%d"%(len(x["passed"]),x["requested"]) for x in r["translations"]),r["wrapped"]))
            if not r["candidates"] or r["layout_blocked"] or any(x["returncode"] or len(x["passed"])!=x["requested"] for x in r["translations"]) or r["wrapped"]!=r["translations"][0]["requested"]:
                return 1
    except (ValueError,KeyError,OSError,subprocess.SubprocessError) as e:
        p.error(str(e))
    return 0

if __name__=="__main__":
    sys.exit(main())
