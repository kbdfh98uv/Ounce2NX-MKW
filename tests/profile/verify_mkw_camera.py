"""Private ARM64 replay of the camera callers. Invoked by verify_mkw_workers.

Read only the user's rewritten MAIN and relocated cave. The external camera
object is a test double. All guest control flow and stores come from MAIN.
"""

import struct

from test_mkw_workers import arm, uc, CAVE, POOL, SP

PROBE, OPEN = 0x25A6AC, 0x1C6B660
UPDATE, ANY_MODE, TRY_OPEN, TICK = 0x259F98, 0x25A620, 0x2995000, 0x2994BB0
STATE, ABORT, END = 0x584AC0, 0x2BAE6F0, CAVE + 0xF00
CONTEXT, HANDLE = 0x378ECB8, 0x378EC98
MODES = [0x2DC32A4 + 40 * i for i in range(4)]
OTHER_MODES = 0x2994FA0
OUT, SERVICE, TABLE, SESSION = (POOL + i * 4096 for i in range(1, 5))


def replay(main, cave, entry, result=None, *, original=False, retries=1, stale=0):
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
    for page in (0x259000, 0x25A000, 0x1C6B000, 0x2994000, 0x2995000, 0x36F4000):
        m.mem_map(page, 4096)
        m.mem_write(page, bytes(main[page:page + 4096]))
    for page in (CONTEXT & ~4095, STATE & ~4095, ABORT & ~4095, CAVE):
        m.mem_map(page, 4096)
    m.mem_write(CAVE, cave)
    if original:
        for site in (PROBE, OPEN):
            m.mem_write(site, struct.pack("<I", 0xF9400008))
    m.mem_map(POOL, SP - POOL)
    m.reg_write(arm.UC_ARM64_REG_SP, SP)
    m.reg_write(arm.UC_ARM64_REG_LR, END)
    m.reg_write(arm.UC_ARM64_REG_X0, 0 if entry == UPDATE else POOL)
    m.reg_write(arm.UC_ARM64_REG_X1, OUT)
    m.reg_write(arm.UC_ARM64_REG_X19, POOL)
    m.reg_write(arm.UC_ARM64_REG_X20, OUT)
    m.mem_write(OUT, struct.pack("<Q", SESSION) if entry == UPDATE else b"\xff")
    m.mem_write(SESSION + 0x1A30, struct.pack("<I", stale))
    m.mem_write(POOL + 0x2A, b"\x01\x01")
    m.mem_write(POOL + 0x2E, b"\x01")
    m.mem_write(POOL + 0x78, b"sentinel")
    m.mem_write(POOL + 0x2CC, struct.pack("<I", retries))
    calls, modes = [], []
    if result is not None:
        m.mem_write(CONTEXT, struct.pack("<Q", SERVICE))
        m.mem_write(HANDLE, b"test-hdl")
        m.mem_write(SERVICE, struct.pack("<Q", TABLE))
        for offset in (0xC8, 0xD8, 0xB0):
            m.mem_write(TABLE + offset, struct.pack("<Q", CAVE + 0x800 + offset))

    def hook(cpu, pc, size, data):
        if pc in (PROBE, OPEN):
            modes.append(cpu.reg_read(arm.UC_ARM64_REG_X1))
        if pc in (STATE, ABORT):
            cpu.emu_stop()
        if CAVE + 0x800 <= pc < CAVE + 0x900:
            assert result is not None and cpu.reg_read(arm.UC_ARM64_REG_X0) == SERVICE
            assert cpu.reg_read(arm.UC_ARM64_REG_X2) == int.from_bytes(b"test-hdl", "little")
            calls.append(pc - CAVE - 0x800)
            cpu.reg_write(arm.UC_ARM64_REG_X0, result)
            cpu.reg_write(arm.UC_ARM64_REG_PC, cpu.reg_read(arm.UC_ARM64_REG_LR))

    m.hook_add(uc.UC_HOOK_CODE, hook)
    try:
        m.emu_start(entry, 0x25A008 if entry == UPDATE else END, count=512)
    except uc.UcError as exc:
        assert original and exc.errno == uc.UC_ERR_READ_UNMAPPED
        assert m.reg_read(arm.UC_ARM64_REG_PC) == (PROBE if entry == UPDATE else OPEN)
        assert m.reg_read(arm.UC_ARM64_REG_X0) == 0
        if entry == UPDATE:
            assert m.reg_read(arm.UC_ARM64_REG_LR) == 0x259FBC
            assert m.reg_read(arm.UC_ARM64_REG_X8) == HANDLE
        assert modes == MODES[:1]
        return
    assert not original
    pc = m.reg_read(arm.UC_ARM64_REG_PC)
    success = result == 0
    formats = [addr + 160 for addr in MODES] if entry == OTHER_MODES else MODES
    assert modes == (formats[:1] if success or result == 0xDEAD else formats)
    slot = 0xD8 if entry in (UPDATE, ANY_MODE, OTHER_MODES) else 0xC8
    expected = [slot] * len(modes) if result is not None else []
    if success and slot == 0xC8:
        expected.append(0xB0)
    assert calls == expected
    if result == 0xDEAD:
        assert pc == ABORT
        assert m.mem_read(m.reg_read(arm.UC_ARM64_REG_X0), 4) == struct.pack("<I", result)
        return
    assert m.reg_read(arm.UC_ARM64_REG_SP) == SP
    if entry == UPDATE:
        assert pc == 0x25A008 and m.mem_read(POOL + 0x2A, 2) == bytes([success, 0])
        if stale and not success:
            assert not any(m.mem_read(SESSION + 0x1A30, 4))
            assert m.mem_read(POOL + 0x2E, 1)[0] == (stale != 1)
    elif entry in (ANY_MODE, OTHER_MODES):
        assert pc == END and m.reg_read(arm.UC_ARM64_REG_W0) == success
    else:
        assert m.mem_read(POOL + 0x5A, 1)[0] == success
        assert m.mem_read(POOL + 0x78, 8) == (b"test-hdl" if success else b"sentinel")
        if entry == TRY_OPEN:
            assert pc == END and m.reg_read(arm.UC_ARM64_REG_W0) == 1
            assert m.mem_read(OUT, 1)[0] == success
        elif success or retries == 1:
            assert pc == STATE and m.reg_read(arm.UC_ARM64_REG_W1) == (3 if success else 0)
        else:
            assert pc == END
        left = retries - int(entry == TICK and not success)
        assert m.mem_read(POOL + 0x2CC, 4) == struct.pack("<I", left)


def verify_camera(main, cave):
    for entry in (UPDATE, TRY_OPEN):
        replay(main, cave, entry, original=True)
    for entry in (UPDATE, ANY_MODE, OTHER_MODES, TRY_OPEN, TICK):
        for result in (None, 0x7C4, 0, 0xDEAD):
            replay(main, cave, entry, result)
    replay(main, cave, TICK, retries=2)
    for stale in (1, 2):
        replay(main, cave, UPDATE, stale=stale)
    print("PASS both original camera faults, eight modes, stale flags, open, retry, success and fatal results")
