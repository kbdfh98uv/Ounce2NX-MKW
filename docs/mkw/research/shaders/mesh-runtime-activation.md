# Native Mesh Runtime Activation

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Experimental 1D direct replay wiring. Not default-enabled or gameplay certified.

## Evidence and scope

The standalone synthetic NRO built in run [48181454933](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48181454933) was run by the owner on physical Switch V1, handheld, title override, no overclock. Both policies passed 128/128 cases (16 distinct cases repeated). Sanitized observations only: mean ticks 103515 / 103219, minimum 40160 / 38592, maximum 414848 / 414176; Full barriers 416 / 400, Primitives 320 / 336, relaxed entries 0 / 16; peak arena 9445376 bytes and CPU metadata 8384 bytes in both. No raw log or capture committed. A single A/B run is not a statistically reliable speedup, and does not prove game ABI, game shaders, restoration between ordinary game draws, or race FPS.

## Activation contract

The runtime now has an actual path from the typed direct mesh record to o2n_mng_batch, rather than always counting the draw as skipped. Default remains diagnostic only. It requires a private locally generated pack matching all 32 main NSO ID bytes, an exact tuple and fragment entry digest, and a local 96-byte receipt binding that build, the validated pack index (including each module digest) and one task/mesh/pixel tuple. No automatic authorization, no public receipt, no capability advertisement. The receipt records developer intent, not ABI evidence.

Only direct 1D draws fitting the whole planned arena are accepted. The initial path rejects indirect guest arguments, C2 and push banks, task/mesh descriptor reads, fragment textures/images/C2, unverified storage fixes, unmapped or trimmed guest buffer spans, sparse/aliased pools, render gating and bisect, sticky faults and insufficient scratch. C0/buffer ABI, linkage, support buffer semantics and lifetime still must be reviewed for the selected tuple. The original fragment is loaded with the conventional loader and bound using its reflection, not substituted. The observer tracks compute/graphics clobbers and forces ordinary restoration. Conservative barriers remain; no per-draw readback, no CPU GPU wait, no split or over-capacity partial draw. One arena: 8 MiB geometry, 4 x 64 KiB fenced constant pages, 512 KiB static constants and 4 MiB code; cap 12.75 MiB, lazy allocation. CPU resident/staging cap 12 MiB separately. Busy/page-full/unsupported cases are counted and logged as rejected, not accepted; a partial or driver-error recording disables further experimental draws and quarantines the arena on submission. These paths still need physical mixed-replay validation.

## Local handoff (only after actual tuple review)

Use the verified private pack and independently checked main ID, not a synthetic pack or guessed keys:

```sh
python3 tools/host/o2n_mesh_activate.py /path/to/private/shaders.mesh.pack \
    --main-build-id FULL_64_HEX_DIGITS --task TASK_HEX_OR_0 \
    --mesh MESH_HEX --pixel PIXEL_HEX --reviewed-direct-abi
```

The tool checks index dimensions, digest, exact tuple, every module digest and file bounds; refuses overwrite. Keep the generated mesh-runtime.enable beside the private shaders.mesh.pack in the game directory; delete it and relaunch to disable. Do not use before reviewing actual stage masks, direct call arguments, resource layouts, lifetime, and shader linkage. No game pack or authorizing receipt is supplied by this repository. No indirect activation.

## Remaining blocker

Obtain actual translated mesh/task/pixel linkage and per-tuple manifest from the verified local dump, audit the exact SDK masks and resource layout, then build and authorize the first compatible direct tuple. If every real tuple needs currently rejected resources, qualify and implement those with targeted tests before broadening activation. Cross-build and run physical mixed NVN replay, check command ring, queue retirement and ordinary draw restoration; only then expand indirect and descriptor/push/sparse paths. No boot or gameplay claim.

## Private inventory limitation

The owner-supplied report's programs.tsv has conventional vs/hs/ds/gs/ps columns only, and shaders.tsv lists 11,539 conventional stage rows (3,543 vs, 7,298 ps, 698 cs). The separate census identifies 19 mesh and 7 task keys, but those rows do not provide verified mesh/task/pixel linkage or translated bodies. No genuine tuple is authorized from these counts alone.

The next private build workflow is [Real MKW Shader Pack](mesh-real-pack.md). It extracts candidate groups from the original BAHS rather than inferring associations from census keys. Activation remains separate.
