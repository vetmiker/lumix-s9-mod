"""Offline regression checks. Run directly with Python without -O."""

import hashlib
import struct
from unittest import TestCase

import open_gate as s
from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
)

if not __debug__:
    raise SystemExit("Run these checks without Python optimization")

raises = TestCase().assertRaises
BASE = 0x1166712D0
template, fixups = s.og_heap_module()
_, stock = s.og_heap_layout(s.OG_LINK)
for base in (s.OG_HEAP_MIN, BASE, s.OG_LINK, s.OG_HEAP_END - s.OG_HEAP_BYTES):
    assert s.og_heap_relocate(template, fixups, base) == s.og_heap_layout(base)[0]
for base in (s.OG_HEAP_MIN - 16, BASE + 1, s.OG_HEAP_END - s.OG_HEAP_BYTES + 16):
    with raises(ValueError):
        s.og_heap_relocate(template, fixups, base)
for bad in [[(-4, 1)], [(len(template), 0)], [(1, 0)], [fixups[0]] * 2]:
    with raises(ValueError):
        s.og_heap_relocate(template, bad, BASE)
quality = template[s.OG_LIST : s.OG_LIST + 138 * 12]
# Digest of the filtered and reordered FW 0210 list, including its terminator.
assert (
    hashlib.sha256(quality).hexdigest()
    == "688b40e25dcbea0bf3421bc5431ed69b18df610d1607a94f58c4ad1dc9dcc7dc"
)
rows = list(struct.iter_unpack("<III", quality))
assert [q for q, f, t in rows if (f, t) == (9, 0)][:4] == [0x1DB, 0x1D4, 0x1D8, 0x1E6]
assert not {0x1D7, 0x1DD, 0x1E2, 0x1E0, 0x1E5}.intersection(q for q, _, _ in rows)
print("PASS: relocation bounds and three menu entries in descending order")


class Rehearsal:
    """In-memory adapter with a simulated exclusive lock and fault injection."""

    def __init__(self):
        self.mem = {v: old for v, old, _, _ in stock}
        self.mem[BASE] = s.og_heap_relocate(template, fixups, BASE)
        self.events = []
        self.fail_at = None
        self.ready = True
        self.owner = True
        self.bridge = True
        self.model = ("DC-S9", "0210")

    def read(self, va, n):
        data = self.mem[va]
        assert len(data) == n
        return data

    def write(self, va, data):
        assert va != BASE and self.ready and self.owner
        self.events.append(va)
        self.mem[va] = data
        if len(self.events) == self.fail_at:
            raise OSError("simulated lost acknowledgement")

    def sync(self, va, n):
        assert va in self.mem and len(self.mem[va]) == n

    def identity(self):
        return self.model

    def quiescent(self):
        return self.ready

    def owns_executable(self, base, size):
        if base == s.OG_BRIDGE:
            return self.bridge and size == 48
        return self.owner and base == BASE and size == s.OG_HEAP_BYTES


target = Rehearsal()
tx = s.OpenGateHeap.prepare(target, BASE)
initial = target.mem.copy()
assert tx.apply(target) == "active"
published = target.mem.copy()
sites = target.events.copy()
assert sites[-12:] == [v for v, _, _, label in stock if label in ("alli_add", "prores_add")]
assert len(sites) == 38 and tx.apply(target) == "active" and target.events == sites
assert tx.apply(target, restore=True) == "stock"
assert target.mem == initial and target.events == sites + sites[::-1]
assert tx.apply(target, restore=True) == "stock" and target.events == sites + sites[::-1]
for attr, value in [
    ("model", ("DC-S9", "0200")),
    ("model", ("DC-S5", "0210")),
    ("owner", False),
    ("bridge", False),
    ("mem", {**initial, s.OG_BRIDGE: bytes(48)}),
    ("ready", False),
    ("mem", {**initial, BASE: bytes(len(template))}),
    ("mem", {**initial, sites[0]: published[sites[0]]}),
]:
    target = Rehearsal()
    setattr(target, attr, value)
    with raises(RuntimeError):
        tx.apply(target)
    assert not target.events
for restore in (False, True):
    before = published if restore else initial
    for n in range(1, len(sites) + 1):
        target = Rehearsal()
        target.mem = before.copy()
        target.fail_at = n
        with raises(OSError):
            tx.apply(target, restore=restore)
        assert target.mem == before
print("PASS: publication, restore, idempotence, eight preflight refusals and 76 rollback cases")


def test_bridge_snapshot():
    for original in (bytes(48), bytes(range(48)), b"\xff" * 20 + b"\xfb" + b"\xff" * 27):
        target = Rehearsal()
        target.mem[s.OG_BRIDGE] = original
        session = s.OpenGateHeap.prepare(target, BASE)
        image, edits = s.og_heap_module(original)
        target.mem[BASE] = s.og_heap_relocate(image, edits, BASE)
        assert target.mem[BASE] == session.image
        before = target.mem.copy()
        assert session.apply(target) == "active"
        assert session.apply(target, restore=True) == "stock"
        assert target.mem == before
        target.events.clear()
        target.fail_at = sites.index(s.OG_BRIDGE) + 1
        with raises(OSError):
            session.apply(target)
        assert target.mem == before
    target = Rehearsal()
    target.bridge = False
    with raises(RuntimeError):
        s.OpenGateHeap.prepare(target, BASE)
    assert not target.events

    class ChangingIsland(Rehearsal):
        def read(self, va, n):
            value = super().read(va, n)
            if va == s.OG_BRIDGE:
                self.mem[va] = bytes(n)
            return value

    with raises(RuntimeError):
        s.OpenGateHeap.prepare(ChangingIsland(), BASE)
    print("PASS: session snapshots, exact restore, rollback and unstable island refusal")


test_bridge_snapshot()


class Conflict(Rehearsal):
    def write(self, va, data):
        super().write(va, data)
        if len(self.events) == 1:
            # Another writer changes the next site between preflight and its immediate check.
            self.mem[sites[1]] = published[sites[1]]


target = Conflict()
with raises(RuntimeError):
    tx.apply(target)
assert target.events == [sites[0], sites[0]]
assert target.mem == {**initial, sites[1]: published[sites[1]]}


class LostReservation(Rehearsal):
    def write(self, va, data):
        super().write(va, data)
        if len(self.events) == 4:
            self.bridge = False


target = LostReservation()
target.fail_at = 3
with raises(RuntimeError):
    tx.apply(target)
assert target.events == sites[:3] + [sites[2]]
print("PASS: no rollback of foreign edits and no further writes after losing ownership")


def test_hooks(memory):
    """Execute the published instructions against synthetic state, stopping at firmware boundaries."""
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    pages = set()

    def put(a, b):
        for page in range(a & ~4095, a + len(b), 4096):
            if page not in pages:
                u.mem_map(page, 4096)
                pages.add(page)
        u.mem_write(a, b)

    for va, data in memory.items():
        put(va, data)
    out, stack, end = 0x100000, 0x201000, 0x300000
    put(stack - 4096, bytes(4096))
    put(out, bytes(512))
    put(0x11652999A, b"\0")
    put(0x116527E42, b"\x09")

    def run(start, stop, x0, x1):
        for reg, val in [
            (UC_ARM64_REG_SP, stack),
            (UC_ARM64_REG_LR, end),
            (UC_ARM64_REG_X0, x0),
            (UC_ARM64_REG_X1, x1),
        ]:
            u.reg_write(reg, val)
        u.emu_start(start, stop, count=300)
        assert u.reg_read(UC_ARM64_REG_PC) == stop
        return u.reg_read(UC_ARM64_REG_X0)

    aspect = 0x11C99C890
    run(aspect, aspect + 4, 0x1E6, 0)
    for profile in s.OG_PROFILES:
        idx, qid, *_ = profile
        w, h, _, kbps = profile[8:]
        assert run(aspect, end, qid, 0) == 0x200
        put(0x11652892A, struct.pack("<H", qid))
        for site in ([0x11CA8E04C], [0x11CA8E04C, 0x11C784368], [0x11CA8E04C, 0x11C7842C8])[idx - 1]:
            put(out, bytes(4))
            assert run(site, site + 12, 0, out) == h
            assert u.mem_read(out, 4) == struct.pack("<I", w)
        put(out + 0x2C, struct.pack("<HH", w, h))
        for off, val in [(0x30, 22), (0x34, 1), (0x50, 3), (0x5C, 2), (0x180, kbps)]:
            put(out + off, struct.pack("<I", val))
        run(s.SIXK_SITE, 0x11F0455D0, out, 0)
        put(out + 0x180, struct.pack("<I", kbps + 1))
        run(s.SIXK_SITE, 0x11F045364, out, 0)
    print("PASS: ARM64 aspect, geometry, classifier and fallback branches")


test_hooks(published)


def test_fixed():
    image, records = s.fixed_layout()
    assert len(records) == 38 and len(image) == 6864
    assert image[s.OG_LIST - s.OG_REC :] == template[s.OG_LIST : s.OG_PLAN]
    with raises(ValueError):
        s.FixedGate(image)
    before = b"\xfb" + b"\xff" * (len(image) - 1)
    fixed = s.FixedGate(before)
    camera = Rehearsal()
    camera.mem = {addr: old for addr, old, _, _ in fixed.plan}
    initial_state = camera.mem.copy()
    assert fixed.apply(camera) == "active"
    active_state = camera.mem.copy()
    test_hooks(active_state)
    writes = camera.events.copy()
    assert len(writes) == 38 and writes[0] == s.FIXED_BASE
    assert writes[-12:] == [v for v, _, _, name in records if name in ("alli_add", "prores_add")]
    assert fixed.apply(camera) == "active" and camera.events == writes
    assert fixed.apply(camera, restore=True) == "stock"
    assert camera.mem == initial_state and camera.events == writes + writes[::-1]
    for restore, start in [(False, initial_state), (True, active_state)]:
        for n in range(1, len(writes) + 1):
            camera.events.clear()
            camera.fail_at = n
            with raises(OSError):
                fixed.apply(camera, restore=restore)
            assert camera.mem == start
        camera.mem = active_state.copy()
    print("PASS: fixed image, direct branches, pointer order, restore and 76 rollback cases")


test_fixed()
