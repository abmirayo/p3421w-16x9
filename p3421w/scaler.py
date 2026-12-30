"""Change the existing HDMI aspect selector and test the decoded instructions.

This limited AEON model runs only on Python values. It follows the selector
and rectangle path, never executing native code or accessing the display.
Instruction reference: https://github.com/shinyquagsire23/ghidra-aeon
"""

import struct

BASE = 0x23C040
SELECTOR = 0x5B189
SCALER = 0x59B1E
INPUTS = ("USB-C", "DisplayPort", "HDMI")
PANEL = (3440, 1440)
SOURCES = (
    (2560, 1440),
    (1920, 1080),
    (1280, 720),
    (1024, 768),
    (1280, 1024),
    (3440, 1440),
    (2560, 1080),
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def edit(code):
    """Reuse the source-fit path when both preset and input have index 2."""
    start = SELECTOR
    common = start + 94
    check(target(code, start + 79) == SCALER, "Unexpected scaler call")

    # r6 is the input, r5 the preset and r7 the indexed settings pointer.
    # Reuse the PBP rectangle pointer moves and scaler call. Move the PBP
    # mode load before its pointer moves so the single-input path skips it.
    def unless_two(pc, register):
        delta = common - pc
        check(0 < delta < 128, "Conditional branch out of range")
        return ((8 << 18) | (register << 13) | (2 << 10) | (delta << 2) | 2).to_bytes(
            3, "big"
        )

    load = code[start + 75 : start + 79]
    moves = code[start + 71 : start + 75]
    source_fit = code[start + 96 : start + 98]
    jump = (0x9000 | (common - (start + 83))).to_bytes(2, "big")
    trial = bytearray(code)
    trial[start + 71 : start + 85] = (
        load + unless_two(start + 75, 5) + unless_two(start + 78, 6) + source_fit + jump
    )
    trial[start + 92 : start + 98] = source_fit + moves
    check(
        len(trial) == len(code) and sum(a != b for a, b in zip(code, trial)) == 19,
        "Expected exactly 19 byte differences in the decoded program",
    )
    return bytes(trial)


def signed(n, bits):
    return (n + (1 << (bits - 1))) % (1 << bits) - (1 << (bits - 1))


def rectangle(code, entry, base, source, mode, panel=(3440, 1440)):
    # Simulate only two rectangle structs and a read-only seven-entry table.
    r = [0] * 32
    r[3:6] = [0x100, 0x200, mode]
    mem = dict(zip(range(0x100, 0x108, 2), (0, 0, *source)))
    mem.update(zip(range(0x200, 0x208, 2), (0, 0, *panel)))
    pc = entry
    for _ in range(90):
        if not entry <= pc < entry + 222:
            raise ValueError("Unexpected control flow")
        op = code[pc] >> 2
        size = 3 if op < 32 else 2 if op < 40 else 4
        v = int.from_bytes(code[pc : pc + size], "big")
        dst = (v >> (size * 8 - 11)) & 31
        a = (v >> (size * 8 - 16)) & 31
        b = (v >> 3) & 31
        nxt = pc + size
        if v == 0x8529:
            return tuple(mem[p] for p in range(0x200, 0x208, 2))
        if op == 2:
            r[dst] = mem[r[a] + (signed(v, 8) & ~1)]
        elif op == 3 and v & 1:
            addr = r[a] + (signed(v, 8) & ~1)
            if addr not in (0x200, 0x202, 0x204, 0x206):
                raise ValueError("Unexpected store")
            mem[addr] = r[dst] & 65535
        elif op == 3 and v & 3 == 2:
            addr = r[a] + (signed(v, 8) & ~3) - base
            if not 0 <= addr <= len(code) - 4:
                raise ValueError("Bad table address")
            r[dst] = struct.unpack_from("<I", code, addr)[0]
        elif op == 16 and v & 7 == 1:
            r[dst] = r[a] // r[b]
        elif op == 16 and v & 7 == 3:
            r[dst] = r[a] * r[b]
        elif op == 16 and v & 7 == 5:
            r[dst] = r[a] - r[b]
        elif op == 17 and v & 7 == 4:
            r[dst] = r[a] & r[b]
        elif op == 19 and v & 7 in (0, 1):
            r[dst] = r[a] >> b if v & 1 else r[a] << b
        elif op == 20:
            r[dst] = r[a] | (v & 255)
        elif op == 23 and v & 255 == 4:
            r[dst] = r[a] & 65535
        elif op == 33 and a == 9:
            nxt = r[dst] - base
        elif op == 34:
            r[dst] = r[a]
        elif op == 35:
            r[dst] += r[a]
        elif op == 36:
            nxt = pc + signed(v, 10)
        elif op == 38:
            r[dst] = signed(v, 5)
        elif op == 48 and v & 31 == 1:
            r[dst] = ((v >> 5) & 65535) << 16
        elif op == 50:
            r[dst] = r[a] | (v & 65535)
        elif op in (52, 53) and v & 7 in (1, 5):
            rhs = a if op == 52 else r[a]
            if (r[dst] > rhs) == ((v & 7) == 5):
                nxt = pc + signed(v >> 3, 13)
        elif op == 63:
            r[dst] = r[a] + signed(v, 16)
        else:
            raise ValueError(f"Unknown instruction at {pc:x}")
        r[dst] &= 0xFFFFFFFF
        r[0] = 0
        pc = nxt
    raise ValueError("Step limit")


def target(code, pc):
    branch = int.from_bytes(code[pc : pc + 4], "big")
    if branch >> 26 != 57 or branch & 1:
        return None
    return pc + signed(branch >> 1, 25)


def dispatch(code, start, layout, saved, dual_fit, source=1):
    """Interpret the layout branch and register setup up to the scaler call.

    Model the source, destination and settings as separate symbolic addresses.
    No values here target live device memory.
    """
    r = [0] * 32
    r[3], r[10], r[11], r[18] = 0x10000, 0, 0x20000, 0x30000
    # Only populate the selected input's setting. A wrong index must fail.
    mem = {
        r[3] + 0x1794: layout,
        r[3] + 0x1795: 0,
        r[3] + 0x1796: source,
        r[3] + 0x1783 + source: saved,
        r[3] + 0x1818: int(dual_fit),
    }
    pc = start
    for _ in range(24):
        if pc == start + 10:
            return None
        if not start <= pc <= start + 110:
            raise ValueError("Unexpected branch outside the layout selector")
        op = code[pc] >> 2
        size = 3 if op < 32 else 2 if op < 40 else 4
        v = int.from_bytes(code[pc : pc + size], "big")
        dst, a = (v >> (size * 8 - 11)) & 31, (v >> (size * 8 - 16)) & 31
        nxt = pc + size
        if op == 60:
            r[dst] = mem[r[a] + signed(v, 16)]
        elif op == 8 and v & 3 in (0, 2):
            if (r[dst] == ((v >> 10) & 7)) == (v & 3 == 0):
                nxt = pc + signed(v >> 2, 8)
        elif op == 36:
            nxt = pc + signed(v, 10)
        elif op == 35:
            r[dst] += r[a]
        elif op == 34:
            r[dst] = r[a]
        elif op == 38:
            r[dst] = signed(v, 5)
        elif op == 19 and v & 7 == 0:
            r[dst] = r[a] << ((v >> 3) & 31)
        elif op == 57 and v & 1 == 0:
            if (r[3], r[4]) != (0x20000, 0x30000):
                raise ValueError("Unexpected rectangle pointers")
            return pc, target(code, pc), r[5]
        else:
            raise ValueError(f"Unexpected layout instruction at {pc:x}")
        pc = nxt
    raise ValueError("Layout step limit")


def fit(src):
    """Independent integer reference with the observed alignment restrictions."""
    w, h = src
    pw, ph = PANEL
    ow = min(pw, ph * w // h) & ~1
    oh = min(ph, pw * h // w) & ~1
    return ((pw - ow) // 2 & ~3, (ph - oh) // 2, ow & ~3, oh)


def check_return(code, pc, start):
    # Each scaler call must rejoin the common post-processing code.
    branch = int.from_bytes(code[pc + 4 : pc + 6], "big")
    check(
        branch >> 10 == 36 and pc + 4 + signed(branch, 10) == start + 10, "return path"
    )


def compare(stock, trial):
    """Compare 378 rectangle cases and separately check nine PIP branches."""
    start, base = SELECTOR, BASE
    entry = target(stock, start + 79)
    check(entry == SCALER, "scaler entry")
    total = changed = skipped = 0
    for source, name in enumerate(INPUTS):
        for layout, dual_fit in ((0, False), (1, False), (2, False), (2, True)):
            for saved in (0, 1, 2):
                old = dispatch(stock, start, layout, saved, dual_fit, source)
                new = dispatch(trial, start, layout, saved, dual_fit, source)
                if layout == 1:
                    check(old is None and new is None, "PIP began using selector")
                    skipped += 1
                    continue
                wanted = layout == 0 and name == "HDMI" and saved == 2
                original = saved if layout == 0 else 5 if dual_fit else 6
                check(old[1:] == (entry, original), "unexpected stock path")
                check(
                    new[1:] == (entry, 5 if wanted else original),
                    "incorrect input selection",
                )
                check_return(stock, old[0], start)
                check_return(trial, new[0], start)
                if layout == 2:
                    check(old == new, "PBP call changed")
                panel = PANEL if layout == 0 else (1720, 1440)
                for src in SOURCES:
                    for pct in (100, 97):
                        cropped = tuple((v * pct // 100) & ~1 for v in src)
                        before = rectangle(stock, entry, base, cropped, old[2], panel)
                        after = rectangle(trial, entry, base, cropped, new[2], panel)
                        if wanted:
                            check(
                                before == (820, 0, 1800, 1440)
                                and after == fit(cropped),
                                "wrong source fit",
                            )
                            if pct == 100 and src in ((2560, 1440), (1920, 1080)):
                                check(after == (440, 0, 2560, 1440), "PS5 target")
                            changed += 1
                        else:
                            check(before == after, "unrequested change")
                        total += 1
    return total, changed, skipped
