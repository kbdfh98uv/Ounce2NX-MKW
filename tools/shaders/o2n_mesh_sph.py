"""Original SPH linkage evidence, not a substitute for translated GLSL review.

Pixel IMAP: four 2-bit modes per generic at 0x18 (Ryujinx ShaderHeader.cs).
Mesh OMAP fields are decoded by the existing ISBE layout reader.
"""
import o2n_mesh_isbe as isbe
import o2n_mesh_vertex as vertex

MODES={1:"flat",2:"smooth",3:"noperspective"}

def audit(mesh_ctl,mesh_code,pixel_code):
    if len(pixel_code)<0x80 or (int.from_bytes(pixel_code[:4],"little")>>10)&15!=5:
        raise ValueError("invalid fragment SPH")
    info=isbe.layout(mesh_ctl,mesh_code)
    if info["stage"]!="ms":raise ValueError("expected mesh SPH")
    vf={tuple(x) for x in info["vertex_fields"]}
    pf={tuple(x) for x in info["primitive_fields"]}
    inputs=[];blockers=list(info["blockers"])
    if any(x[0]!="generic" for x in pf) or any(x[0] not in ("position","generic") for x in vf):
        blockers.append("unsupported mesh system output")
    for loc,byte in enumerate(pixel_code[0x18:0x38]):
        if not byte:continue
        modes=[(byte>>(2*c))&3 for c in range(4)]
        active=[c for c,m in enumerate(modes) if m]
        qual={MODES[modes[c]] for c in active}
        origins=[]
        for c in active:
            f=("generic",loc,c)
            if (f in vf)==(f in pf):
                blockers.append(f"missing or ambiguous generic {loc}.{c}")
                origins.append("unresolved")
            elif f in pf:
                origins.append("primitive")
                if modes[c]!=1:blockers.append(f"non-flat primitive generic {loc}.{c}")
            else:origins.append("vertex")
        if len(qual)!=1:blockers.append(f"mixed interpolation at generic {loc}")
        if len(set(origins))!=1:blockers.append(f"mixed origin at generic {loc}")
        inputs.append(dict(generic=loc,components=active,modes=[MODES[modes[c]] for c in active],
                           origins=origins))
    return dict(schema=1,inputs=inputs,primitive_mode=any("primitive" in r["origins"] for r in inputs),
                blockers=blockers,review_required=True)

def check_link(report,link,pixel=None):
    """Verify the original IMAP lane mask and interpolation.

    Wider translated vectors are permitted only with an explicit mask and
    a conservative proof that all GLSL reads stay within the original lanes.
    """
    if report["blockers"]:raise ValueError("SPH linkage blocked: "+report["blockers"][0])
    rows=link["inputs"];by={r["generic"]:r for r in report["inputs"]}
    if len(rows)!=len(by) or len({r["generic"] for r in rows})!=len(rows):
        raise ValueError("link does not cover original SPH inputs")
    for r in rows:
        x=by.get(r["generic"])
        if x is None or r["location"]!=r["generic"]:
            raise ValueError("link remaps original SPH generic")
        width=int(r["type"][-1]) if r["type"][-1].isdigit() else 1
        active=r.get("components",list(range(width)))
        if (not isinstance(active,list) or not active or
            any(type(c) is not int or not 0<=c<width for c in active) or
            active!=x["components"] or set(x["modes"])!={r["interpolation"]}):
            raise ValueError("link differs from original SPH lanes/interpolation")
        if active!=list(range(width)):
            if pixel is None or not vertex.pixel_read_components(pixel,r["location"])<=set(active):
                raise ValueError("sparse SPH lanes lack GLSL read proof")


def propose_link(report,pixel):
    """Static proposal only; no tuple authorization or ABI certification."""
    expected=vertex.pixel_inputs(pixel)
    inputs=[]
    for x in report["inputs"]:
        loc=x["generic"]
        if loc not in expected:raise ValueError("original SPH input missing from GLSL")
        ty,interp,_=expected[loc]
        row=dict(location=loc,generic=loc,type=ty,interpolation=interp,
                 components=x["components"])
        inputs.append(row)
    if set(expected)!={r["location"] for r in inputs}:
        raise ValueError("GLSL input not present in SPH")
    link=dict(schema=1,inputs=inputs)
    check_link(report,link,pixel)
    return link
