# Fork change history

Unreleased development changes, relative to upstream Ounce2NX v0.1.3. This is not a release announcement. The upstream [CHANGELOG](../../CHANGELOG.md) is retained unchanged for its release tooling.

| Change | Source | Verification scope |
| --- | --- | --- |
| Native Mesh Vertex Adapter and synthetic indirect rasterization | [37fcbe1](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/37fcbe16947459699e5b4337cb808c693bcfcb7a) · [notes](research/shaders/mesh-vertex-adapter.md) | 29/29 mesh host tests; real MKW linkage and Maxwell pending |
| Geometry output finalizer, indirect draw argument and bounded scratch | [6566d2b](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/6566d2b342293fe50500a849e9613f218765d105) · [notes](research/shaders/mesh-finalizer.md) | 24 host tests passed; vertex adapter and Deko3D execution pending |
| Task/mesh compute wrapper generator and per-meshlet count allocation | [3ae169c](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/3ae169c8905a305a9a2281689c38ee256261f96e) · [notes](research/shaders/mesh-compute-wrappers.md) | 16 host tests incl. 2 synthetic GL integration tests; no UAM/console certification |
| Mesh ISBE layout, diagnostic body prep and guarded translator mode | [240507d](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/240507dc7ef12e185cf80f3d9155b30c20d8fcef) · [notes](research/shaders/mesh-isbe-and-backend.md) | Host layout/output tests; translator and GPU execution unverified |
| Bounded NDSR reader for both known descriptor layouts | [db3954e](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/db3954ea6c75a5b7281c5b9ceb4d53595603aee7) · [notes](research/shaders/NDSR-implementation.md) | Synthetic parser/CLI tests and reference comparison; actual pack and compilation pending |
| Native PACGA compatibility lowering, expanded console self-test | [3f99e0c](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/3f99e0ce23368fea2c38a6ea9e88593b2f13158d) · [notes](research/pacga.md) | Actual five NSOs passed host scan/apply; model tests; no hardware authentication or console validation |
| Native CASP lowering (eight size/order variants), extended console self-test | [76a7f12](https://github.com/kbdfh98uv/Ounce2NX-MK/commit/76a7f124299ffeafc5c5f2c840ce5323b29c2e21) · [notes](research/casp.md) | Host emitter/model checks; A57 execution pending |
| BAHS parser, nested SARC traversal, stage census and identity guard | [3c3fdbf](https://github.com/kbdfh98uv/Ounce2NX-MK/commit/3c3fdbf6516e0f53f4e318162bb057af17709164) · [notes](research/shaders/BAHS-implementation.md) | Synthetic host checks; actual dump pending |
| Mandatory lazy heap and raw kernel memory diagnostics | [d0ad3ed](https://github.com/kbdfh98uv/Ounce2NX-MK/commit/d0ad3ed17ce23356752f47ba2f7b26aa6f60a09d) · [notes](research/ounce2nx/memory-implementation.md) | Host parser checks; runtime validation pending |
| PC-built packed RomFS, split storage, verification and transfer | [8b097f8](https://github.com/kbdfh98uv/Ounce2NX-MK/commit/8b097f8026a2dfdbcdbc296ed8045659d570c806) · [35914e4](https://github.com/kbdfh98uv/Ounce2NX-MK/commit/35914e4e69578842d718f6a51074afeeed865c1c) · [cdbc913](https://github.com/kbdfh98uv/Ounce2NX-MK/commit/cdbc913f8a1c14c8f75d37122039843bbdc41fd9) · [notes](research/ounce2nx/romfs-implementation.md) | Portable layout/transfer checks; console pending |

No verified game profile, MKW build, shader pack, first boot or performance result yet. Consult the individual notes for the exact test scope and remaining limitations.
