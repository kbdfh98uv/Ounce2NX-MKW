"""Build a private, reviewed mesh pack and prove exact pixel source/entry identity.

No automatic review, no activation, no modification of existing conventional
packs. Without --conventional-pack, emits an isolated pixel-only shaders.pack
for the selected tuples; it is NOT the game's complete ordinary shader pack.
"""
import argparse
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools/shaders"))
sys.path.insert(0,str(ROOT/"tools/host"))
import o2n_mesh_real as real
import o2n_mesh_pack as mp
import o2n_shpack as shpack
import o2n_mesh_vertex as vertex
import o2n_mesh_wrap as wrap
import o2n_mesh_sph as sph
from o2n_mesh_identity import verify_main

def template(capture,translation,out):
    capture,translation,out=map(pathlib.Path,(capture,translation,out))
    pairs=real.load(capture/"pairing.json")
    translated=real.load(translation/"translation.json")
    if translated["capture_sha256"]!=real.digest((capture/"pairing.json").read_bytes()):
        raise ValueError("translation belongs to another capture")
    rows=[];unique={}
    for r in pairs["groups"]:
        if r["status"]!="candidate":continue
        key=(r["task"],r["mesh"],r["pixel"])
        if key in unique:
            unique[key]["occurrences"].append(r["id"])
            continue
        row=dict(id=r["id"],occurrences=[r["id"]],reviewed=False,
                 child_limit=1 if r["task"] is None else None,link=None,evidence="",sph=r.get("sph"))
        if row["sph"]:
            try:
                glsl,_=checked_translation(translation,translated,r["pixel"],"glsl","pixel-glsl")
                row["link"]=sph.propose_link(row["sph"],glsl.read_text(encoding="utf-8"))
            except (ValueError,KeyError,OSError) as e:row["link_blocker"]=str(e)
        rows.append(row);unique[key]=row
    review=dict(schema=1,pairing_sha256=translated["capture_sha256"],
                translation_sha256=real.digest((translation/"translation.json").read_bytes()),
                programs=rows)
    with out.open("x",encoding="utf-8") as f:json.dump(review,f,indent=2);f.write("\n")
    return review

def checked_translation(translation,report,ident,mode,folder):
    rows=[r for r in report["translations"] if r["mode"]==mode]
    if len(rows)!=1 or ident not in rows[0]["passed"]:raise ValueError("selected shader has no successful translation")
    hashes=rows[0]["artifacts"][ident]
    glsl=translation/folder/(ident+".glsl");meta=translation/folder/(ident+".json")
    if real.digest(glsl.read_bytes())!=hashes["glsl"] or real.digest(meta.read_bytes())!=hashes["reflection"]:
        raise ValueError("translated shader/reflection changed since capture")
    return glsl,real.load(meta)

def selected(capture,translation,review):
    pairs=real.load(capture/"pairing.json");tr=real.load(translation/"translation.json")
    h=real.digest((capture/"pairing.json").read_bytes())
    if (pairs["schema"]!=1 or tr["schema"]!=1 or review.get("schema")!=1 or
        tr["capture_sha256"]!=h or review.get("pairing_sha256")!=h or
        review.get("translation_sha256")!=real.digest((translation/"translation.json").read_bytes())):
        raise ValueError("review/capture/translation identity mismatch")
    groups={r["id"]:r for r in pairs["groups"]}
    seen=set();tuples=set();out=[];pixels={}
    for row in review["programs"]:
        if row.get("reviewed") is not True:continue
        i=row["id"]
        if type(i) is not int or i in seen:raise ValueError("duplicate or invalid reviewed candidate")
        seen.add(i);candidate=groups.get(i)
        if not candidate or candidate["status"]!="candidate":raise ValueError("review names a blocked or missing group")
        evidence=row.get("evidence")
        if not isinstance(evidence,str) or not evidence.strip():raise ValueError("missing explicit review evidence")
        task,mesh,pixel=(candidate[k] for k in ("task","mesh","pixel"))
        for st,ident in (("ts",task),("ms",mesh),("ps",pixel)):
            if ident is None and st=="ts":continue
            m=real.STEM.fullmatch(ident)
            if not m or m[1]!=st:raise ValueError("invalid selected stage identity")
        key=(task.split("-")[1] if task else "0"*16,mesh.split("-")[1],pixel.split("-")[1])
        if key in tuples:raise ValueError("duplicate runtime tuple; review one proven occurrence")
        tuples.add(key)
        mc=None;tc=None
        for ident in (task,mesh):
            if ident:
                checked_translation(translation,tr,ident,"mesh-body","mesh-glsl")
                c=real.load(translation/"wrapped"/(ident+".json"))
                if c.get("key")!=ident or not c.get("resource_binding_sha256"):
                    raise ValueError("selected shader has no binding plan")
                if ident==mesh:mc=c
                else:tc=c
        # Validate pixel raw identity again, not just a translated filename.
        ctl=(capture/"pixels"/(pixel+".ctl")).read_bytes();code=(capture/"pixels"/(pixel+".code")).read_bytes()
        if not real.parser.nvn2_ok(ctl,code) or real.parser.nvn2_stage(ctl,code)!="ps" or real.stem_for("ps",ctl,code)!=pixel:
            raise ValueError("selected pixel capture changed")
        mctl=(capture/"mesh"/(mesh+".ctl")).read_bytes()
        mcode=(capture/"mesh"/(mesh+".code")).read_bytes()
        if real.stem_for("ms",mctl,mcode)!=mesh:raise ValueError("selected mesh capture changed")
        glsl,meta=checked_translation(translation,tr,pixel,"glsl","pixel-glsl")
        sph.check_link(sph.audit(mctl,mcode,code),row["link"],glsl.read_text(encoding="utf-8"))
        if meta.get("key")!=pixel or meta.get("stage")!="ps" or meta.get("program_stage")!="Fragment":
            raise ValueError("invalid pixel reflection")
        if key[2] in pixels and pixels[key[2]][0]!=pixel:
            raise ValueError("ambiguous pixel raw variants share runtime key")
        pixels[key[2]]=(pixel,glsl,meta)
        wrap.pair_limits(tc,mc,row["child_limit"])
        vertex.generate(mc,glsl.read_text(encoding="utf-8"),row["link"])
        out.append(dict(task=task,mesh=mesh,pixel_key=key[2],pixel_glsl=str(glsl.resolve()),
                        child_limit=row["child_limit"],link=row["link"],
                        evidence=f"BAHS program {candidate['variation']}, subvariation {candidate.get('subvariation',0)}; {evidence}"))
    if not out:raise ValueError("no explicitly reviewed candidates")
    return out,pixels

def compile_pixel(uam,work,key,glsl,meta):
    # Fresh output compiled directly from the exact reviewed source; ordinary
    # pack writer reused. Fail closed on unsupported/dropped bindings.
    src=work/(key+".frag");src.write_bytes(glsl.read_bytes().replace(b"\r\n",b"\n"));out=work/(key+".dksh")
    subprocess.run([str(uam),"-s","frag","-o",str(out),str(src)],check=True,timeout=300)
    dk=out.read_bytes();mp.dksh_info(dk,mp.PIXEL)
    if any(t.get("array",1)>=shpack.POOL_ARRAY for t in meta.get("textures",[])):
        raise ValueError("pixel uses unqualified bindless pool")
    entry,skipped,dropped=shpack.entry(meta,dk)
    if skipped or dropped:raise ValueError("pixel reflection lost resources")
    return entry

def build(capture,translation,review_path,main_nso,main_build_id,uam,dest,conventional=None):
    capture,translation,review_path,main_nso,uam,dest=map(pathlib.Path,(capture,translation,review_path,main_nso,uam,dest))
    if dest.exists():raise FileExistsError(dest)
    build_id=mp.hexid(main_build_id,64).to_bytes(32,"big")
    main_identity=verify_main(main_nso,build_id)
    review=real.load(review_path);programs,pixels=selected(capture,translation,review)
    uam=uam.resolve(strict=True)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".real-mesh-pack-",dir=dest.parent) as tmp:
        tmp=pathlib.Path(tmp);work=tmp/"pixel-build";work.mkdir()
        keys=sorted(pixels);entries=[];pixel_evidence=[]
        for key in keys:
            ident,glsl,meta=pixels[key]
            entry=compile_pixel(uam,work,key,glsl,meta)
            if conventional and mp.pixel_entry(conventional,int(key,16))!=mp.sha(entry):
                raise ValueError("existing conventional pixel entry differs from reviewed GLSL/UAM output: "+key)
            entries.append(entry)
            pixel_evidence.append(dict(key=key,raw_identity=ident,glsl_sha256=real.digest(glsl.read_bytes()),
                                       entry_sha256=mp.sha(entry).hex()))
        pack=pathlib.Path(conventional).resolve() if conventional else tmp/"shaders.pack"
        if not conventional:shpack.write_part(str(pack),keys,entries)
        manifest=dict(schema=1,main_build_id=main_build_id,main_nso=str(main_nso.resolve()),
                      conventional_pack=str(pack),programs=programs)
        mf=tmp/"manifest.json";real.dump(mf,manifest)
        stage=tmp/"result"
        receipt=mp.build(mf,capture/"mesh",translation/"mesh-glsl",translation/"wrapped",uam,stage)
        if not conventional:os.replace(pack,stage/"shaders.pack")
        audit=dict(schema=1,runtime_ready=False,main_build_id=main_build_id,
                   main_identity=main_identity,pairing_sha256=review["pairing_sha256"],translation_sha256=review["translation_sha256"],
                   review_sha256=real.digest(review_path.read_bytes()),pack_sha256=receipt["pack_sha256"],
                   compiler_sha256=receipt["compiler_sha256"],program_count=receipt["program_count"],
                   pixel_pack="existing exact match" if conventional else "isolated subset only",
                   pixels=pixel_evidence)
        real.dump(stage/"real-pack-evidence.json",audit)
        os.rename(stage,dest)
    return audit

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("review-template");a.add_argument("capture");a.add_argument("translation");a.add_argument("out")
    a=sub.add_parser("build");a.add_argument("capture");a.add_argument("translation");a.add_argument("review")
    a.add_argument("--main-nso",required=True);a.add_argument("--main-build-id",required=True)
    a.add_argument("--uam",required=True);a.add_argument("--conventional-pack");a.add_argument("--out",required=True)
    args=p.parse_args()
    try:
        if args.cmd=="review-template":
            r=template(args.capture,args.translation,args.out)
            print("%d candidates; no automatic approval"%len(r["programs"]))
        else:
            r=build(args.capture,args.translation,args.review,args.main_nso,args.main_build_id,args.uam,args.out,args.conventional_pack)
            print("%d reviewed programs; %s; NOT runtime-certified"%(r["program_count"],r["pixel_pack"]))
    except (ValueError,KeyError,TypeError,OSError,struct.error,subprocess.SubprocessError) as e:p.error(str(e))

if __name__=="__main__":main()
