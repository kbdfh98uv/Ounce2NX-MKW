// MKW 1.8.0. The offline profile omits the sole context constructor.
// Probe and open still run without a room. Both explicitly accept 0x7c4
// as a non-success result. Rejoin their own result handlers, leaving
// availability, output handles and retries to MAIN. Never invent a camera.
//! base = 0x40
//! patch = main+0x25a6ac 0xf9400008 b:{probe} Guard offline USB camera mode query
//! patch = main+0x1c6b660 0xf9400008 b:{open_camera} Guard offline USB camera open
.text
probe:
    cbz x0, no_probe
    ldr x8, [x0]
    b main_25a6b0
no_probe:
    mov w0, #0x7c4
    b main_25a6b8
open_camera:
    cbz x0, no_open
    ldr x8, [x0]
    b main_1c6b664
no_open:
    mov w0, #0x7c4
    b main_1c6b670
