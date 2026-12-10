# Native Mesh host benchmark

On a Linux PC, set `O2N_DEKO_INCLUDE` to the directory containing
`deko3d.h`, then run `python3 tests/shaders/bench_mesh_exec.py`. It reports
median CPU nanoseconds per warm draw, raw samples, binding counts and command
traces for direct and indirect draws, with and without a task shader. Use the
same machine, toolchain and draw count when comparing checkouts. The workload
uses synthetic shaders and a mock driver: it measures neither GPU time nor FPS.

The host raster test in `test_mesh_vertex_gl.py` checks synthetic Task/Mesh
payload routing across zero-, one- and two-child tasks, both index modes,
rejected indirect inputs and the full 64×64 output. It does not validate the
original paired shader binaries or Switch execution.

To compile the same synthetic raster sources for Maxwell, set `O2N_UAM`
to the path of the project-approved UAM executable and run
`python3 tests/shaders/test_mesh_vertex_uam.py`. The test checks the DKSH
stage, compute workgroup shape and memory budget. It does not execute the
Maxwell binaries or use original game files.

The same `O2N_UAM` setting also enables a test in `test_mesh_pack.py`.
It builds the standalone synthetic pack twice, compares both outputs and
loads every module with the runtime C pack reader.
