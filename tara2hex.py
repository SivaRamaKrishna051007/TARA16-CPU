#!/usr/bin/env python3
"""
tara2hex.py - convert a TARA assembly / emulator dump into a hex file.

Usage:
    python tara2hex.py prog.tara                 # -> prog.hex (Logisim "v2.0 raw", one 16-bit word per line)
    python tara2hex.py prog.tara -o rom.hex -l   # also print an address / word / source listing
    python tara2hex.py prog.tara -f plain        # bare words, no header
    python tara2hex.py prog.tara -f bytes        # one byte per line (big-endian by default; add --little)
    cat prog.tara | python tara2hex.py - -o -    # stdin -> stdout
    python tara2hex.py prog.tara --split         # -> prog_low.hex + prog_high.hex (00 pad between bytes)
    python tara2hex.py --selftest                # check encoder against known-good words

Input accepted:
  * plain assembly (';' or '//' comments, 'label:' lines, decimal/0x/0b immediates)
  * lines copied from the Execution Log or Machine Code view, e.g.
        [ 3] PC=0x0006  BZ    R4, done   (not taken)
        0x0006: BZ R4, done
    (the '[n]', 'PC=0x....', 'addr:' prefix and the '-> R1=...' suffix are stripped)

Encoding (from the CS2300 ISA page / TARA Studio manual):
    bits [15:11] = 5-bit opcode
    F0  op | 00000000000                     NOP HLT RET
    F1  op | rd | rsA | rsB | 00             ADD SUB MUL AND OR XOR SLT
    F2  op | rd | rs  | 00000               MOV NOT
    F3  op | rd | imm8                       LIL LIH ADDI SHL SHR
    F4  op | rdata | rbase | off5            LDW STW LDB STB
    F5  op | rtest | rel8                    BZ BN
    F6  op | rel11                           JMP CALL
    F7  op | rstk | 00000000                 PUSH POP
Branch/jump displacement is in WORDS, relative to the address of the NEXT
instruction:  rel = (target - (pc + 2)) / 2   (verified against the Fibonacci
words printed in the TARA FPGA manual - see --selftest).
A numeric operand on BZ/BN/JMP/CALL is used as the raw rel field.
"""
import argparse
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------- opcode table
# 0-3, 9-20, 22 were confirmed against assembled words in the TARA FPGA manual
# (LIL=3, MOV=2, HLT=1, ADD=9, ADDI=11, BZ=20, JMP=22) and the ALU table on the
# lab page (ADD 9 ... SLT 19, MUL 12).  The rest follow the instruction-table
# order of the TARA Studio manual.  Cross-check any word with the website's
# "Instruction encoder" tool; if one differs, just edit it here.
OPCODES = {
    "NOP": 0, "HLT": 1, "MOV": 2, "LIL": 3, "LIH": 4,
    "LDW": 5, "STW": 6, "LDB": 7, "STB": 8,
    "ADD": 9, "SUB": 10, "ADDI": 11, "MUL": 12,
    "AND": 13, "OR": 14, "XOR": 15, "NOT": 16,
    "SHL": 17, "SHR": 18, "SLT": 19,
    "BZ": 20, "BN": 21, "JMP": 22, "CALL": 23, "RET": 24,
    "PUSH": 25, "POP": 26,
}

FORMAT = {}
for fmt, names in {
    0: "NOP HLT RET", 1: "ADD SUB MUL AND OR XOR SLT", 2: "MOV NOT",
    3: "LIL LIH ADDI SHL SHR", 4: "LDW STW LDB STB", 5: "BZ BN",
    6: "JMP CALL", 7: "PUSH POP",
}.items():
    for n in names.split():
        FORMAT[n] = fmt


class AsmError(Exception):
    pass


# ---------------------------------------------------------------- helpers
def parse_int(tok):
    tok = tok.strip()
    try:
        return int(tok, 0)
    except ValueError:
        try:
            return int(tok, 10)  # e.g. "007"
        except ValueError:
            raise AsmError(f"bad number '{tok}'")


def parse_reg(tok):
    m = re.fullmatch(r"[Rr]([0-7])", tok.strip())
    if not m:
        raise AsmError(f"bad register '{tok.strip()}' (use R0-R7)")
    return int(m.group(1))


def check_range(val, lo, hi, what):
    if not lo <= val <= hi:
        raise AsmError(f"{what} {val} out of range [{lo}, {hi}]")
    return val


def clean_line(line):
    """Strip comments and emulator-log decorations; return '' if nothing left."""
    line = re.sub(r"(;|//).*$", "", line)
    line = re.sub(r"^\s*\[\s*\d+\s*\]\s*", "", line)          # [ 3]
    line = re.sub(r"^\s*PC\s*=\s*0x[0-9A-Fa-f]+\s*", "", line)  # PC=0x0006
    line = re.sub(r"^\s*0x[0-9A-Fa-f]+\s*:\s*", "", line)       # 0x0006:
    line = re.sub(r"\s*->.*$", "", line)                        # -> R1=0x0019
    line = re.sub(r"\((not )?taken\)\s*$", "", line, flags=re.I)
    return line.strip()


def split_operands(rest):
    return [o.strip() for o in rest.split(",")] if rest.strip() else []


# ---------------------------------------------------------------- encoder
def encode(mnem, ops, pc, labels):
    op = OPCODES[mnem]
    fmt = FORMAT[mnem]
    word = op << 11

    def need(n):
        if len(ops) != n:
            raise AsmError(f"{mnem} expects {n} operand(s), got {len(ops)}")

    if fmt == 0:
        need(0)
    elif fmt == 1:
        need(3)
        word |= parse_reg(ops[0]) << 8 | parse_reg(ops[1]) << 5 | parse_reg(ops[2]) << 2
    elif fmt == 2:
        need(2)
        word |= parse_reg(ops[0]) << 8 | parse_reg(ops[1]) << 5
    elif fmt == 3:
        need(2)
        rd = parse_reg(ops[0])
        imm = parse_int(ops[1])
        if mnem in ("SHL", "SHR"):
            check_range(imm, 0, 31, "shift amount")
        else:
            check_range(imm, -128, 255, "imm8")
        word |= rd << 8 | (imm & 0xFF)
    elif fmt == 4:
        need(2)
        m = re.fullmatch(r"(.*)\(\s*([Rr][0-7])\s*\)", ops[1])
        if not m:
            raise AsmError(f"bad memory operand '{ops[1]}' (use off(Rb), e.g. 4(R1))")
        off = parse_int(m.group(1)) if m.group(1).strip() else 0
        check_range(off, -16, 15, "off5")
        word |= parse_reg(ops[0]) << 8 | parse_reg(m.group(2)) << 5 | (off & 0x1F)
    elif fmt == 5:
        need(2)
        rel = branch_rel(ops[1], pc, labels, -128, 127, "rel8")
        word |= parse_reg(ops[0]) << 8 | (rel & 0xFF)
    elif fmt == 6:
        need(1)
        rel = branch_rel(ops[0], pc, labels, -1024, 1023, "rel11")
        word |= rel & 0x7FF
    elif fmt == 7:
        need(1)
        word |= parse_reg(ops[0]) << 8
    return word


def branch_rel(tok, pc, labels, lo, hi, what):
    tok = tok.strip()
    if re.fullmatch(r"[A-Za-z_.][\w.]*", tok):
        if tok not in labels:
            raise AsmError(f"undefined label '{tok}'")
        delta = labels[tok] - (pc + 2)
        if delta % 2:
            raise AsmError(f"label '{tok}' is not word-aligned")
        rel = delta // 2
    else:
        rel = parse_int(tok)
    return check_range(rel, lo, hi, what)


# ---------------------------------------------------------------- assembler
def assemble(text):
    """Return list of (address, word, source_text)."""
    items = []        # (lineno, mnem, ops, raw)
    labels = {}
    pc = 0
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = clean_line(raw)
        while True:   # allow 'a: b: INSTR'
            m = re.match(r"^([A-Za-z_.][\w.]*)\s*:\s*(.*)$", line)
            if not m:
                break
            name = m.group(1)
            if name in labels:
                raise AsmError(f"line {lineno}: duplicate label '{name}'")
            labels[name] = pc
            line = m.group(2).strip()
        if not line:
            continue
        parts = line.split(None, 1)
        mnem = parts[0].upper()
        if mnem not in OPCODES:
            raise AsmError(f"line {lineno}: unknown mnemonic '{parts[0]}'")
        items.append((lineno, mnem, split_operands(parts[1] if len(parts) > 1 else ""), line, pc))
        pc += 2

    out = []
    for lineno, mnem, ops, src, addr in items:
        try:
            out.append((addr, encode(mnem, ops, addr, labels), src))
        except AsmError as e:
            raise AsmError(f"line {lineno}: {e}  [{src}]")
    return out


# ---------------------------------------------------------------- output
def render(words, fmt, little):
    lines = []
    if fmt == "logisim":
        lines.append("v2.0 raw")
    if fmt in ("logisim", "plain"):
        lines += [f"{w:04x}" for w in words]
    else:  # bytes
        for w in words:
            hi, lo = (w >> 8) & 0xFF, w & 0xFF
            lines += [f"{lo:02x}", f"{hi:02x}"] if little else [f"{hi:02x}", f"{lo:02x}"]
    return "\n".join(lines) + "\n"


def render_split(words, fmt):
    """Two files: low bytes and high bytes, with a 00 pad between every two bytes
    (e.g. low bytes CD AB 00 -> CD 00 AB 00 00)."""
    def build(vals):
        seq = []
        for i, v in enumerate(vals):
            if i:
                seq.append(0)
            seq.append(v)
        head = ["v3.0 raw"] if fmt == "logisim" else []
        return "\n".join(head + [f"{b:02x}" for b in seq]) + "\n"
    return build([w & 0xFF for w in words]), build([(w >> 8) & 0xFF for w in words])


# ---------------------------------------------------------------- self-test
SELFTEST_ASM = """
        LIL  R2, 0
        LIL  R3, 1
        LIL  R5, 10
loop:   BZ   R5, done
        ADD  R4, R2, R3
        MOV  R2, R3
        MOV  R3, R4
        ADDI R5, -1
        JMP  loop
done:   MOV  R6, R2
        HLT
"""
# Words printed in the TARA FPGA manual's Fibonacci walkthrough
SELFTEST_EXPECT = [0x1A00, 0x1B01, 0x1D0A, 0xA505, 0x4C4C, 0x1260,
                   0x1380, 0x5DFF, 0xB7FA, 0x1640, 0x0800]


def selftest():
    got = [w for _, w, _ in assemble(SELFTEST_ASM)]
    ok = got == SELFTEST_EXPECT
    print("selftest:", "PASS" if ok else "FAIL")
    if not ok:
        for i, (g, e) in enumerate(zip(got, SELFTEST_EXPECT)):
            print(f"  {i*2:#05x}: got {g:04X} expected {e:04X}{'' if g == e else '  <-- mismatch'}")
    return 0 if ok else 1


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="TARA assembly/dump -> hex")
    ap.add_argument("input", nargs="?", help="assembly/dump file, or - for stdin")
    ap.add_argument("-o", "--output", help="output file (default: <input>.hex, '-' = stdout)")
    ap.add_argument("-f", "--format", choices=["logisim", "plain", "bytes"], default="logisim",
                    help="logisim = 'v2.0 raw' + 16-bit words (default); plain = bare words; "
                         "bytes = one byte per line")
    ap.add_argument("--little", action="store_true", help="with -f bytes: low byte first")
    ap.add_argument("--split", action="store_true",
                    help="write TWO files <name>_low.hex and <name>_high.hex (low/high byte of each "
                         "word) with a 00 pad between every two bytes")
    ap.add_argument("-l", "--listing", action="store_true", help="print addr/word/source listing")
    ap.add_argument("--selftest", action="store_true", help="verify encoder against known words")
    a = ap.parse_args()

    if a.selftest:
        sys.exit(selftest())
    if not a.input:
        ap.error("input file required (or - for stdin)")

    text = sys.stdin.read() if a.input == "-" else Path(a.input).read_text()
    try:
        prog = assemble(text)
    except AsmError as e:
        sys.exit(f"error: {e}")

    if a.listing:
        for addr, w, src in prog:
            print(f"{addr:04x}: {w:04x}  {src}", file=sys.stderr if a.output == "-" else sys.stdout)

    if a.split:
        if a.output == "-" or a.input == "-":
            sys.exit("error: --split needs real file names (use -o name.hex)")
        base = Path(a.output) if a.output else Path(a.input).with_suffix(".hex")
        fmt = "plain" if a.format == "plain" else "logisim"
        low, high = render_split([w for _, w, _ in prog], fmt)
        lo_p = base.with_name(base.stem + "_low" + base.suffix)
        hi_p = base.with_name(base.stem + "_high" + base.suffix)
        lo_p.write_text(low)
        hi_p.write_text(high)
        print(f"wrote {lo_p} and {hi_p}", file=sys.stderr)
        return

    hexout = render([w for _, w, _ in prog], a.format, a.little)
    if a.output == "-" or (a.input == "-" and not a.output):
        sys.stdout.write(hexout)
    else:
        dest = Path(a.output) if a.output else Path(a.input).with_suffix(".hex")
        dest.write_text(hexout)
        print(f"wrote {len(prog)} words -> {dest}", file=sys.stderr)


if __name__ == "__main__":
    main()
