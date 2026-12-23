"""simulate.py MODEL DUMP_A DUMP_B : runs dump.py, build_patch.py, flash.py and verify.py against a SIMULATED drive that starts with your dump.
No device is opened. It tests the scripts' own logic and safety stops; it cannot show how a real drive behaves."""
import contextlib, io, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_patch, dump, flash, slimlg, verify
from slimlg import MODELS, SIZE, load_dumps, patched

class Chip:
    """the drive: flash, upload buffer and boot loader behaviour as read from the disassembly"""
    def __init__(s, name, content, fault='', boot=False, polling='0', users=(), tray='2/3A/02', inquiry=None):
        s.name, s.m, s.f, s.fault, s.boot, s.poll, s.use, s.tray = name, MODELS[name], bytearray(content), fault, boot, polling, list(users), tray
        s.ram = bytearray(0x40000); s.unlocked = False; s.busy = 0; s.last = None; s.dead = False; s.uploads = 0; s.commits = []; s.reads = 0
        s.inq = inquiry or (b'\x05\x80\0\0\0\0\0\0HL-DT-ST' + ('DVDRAM ' + name).ljust(16).encode() + (b'BOOT' if boot else s.m['rev'].encode())).ljust(96, b'\0')
    def raw(s, c, n, out):
        o = c[3] << 16 | c[4] << 8 | c[5] if len(c) > 5 else 0
        if c[0] == 0x12: return s.inq, 0, ''
        if c[0] == 0x00: return b'', 2 if s.tray else 0, s.tray
        if c[0] == 0x03:
            if s.busy: s.busy -= 1; return bytes([0x70, 0, 0, 0, 1, 0, 0] + [0] * 11), 0, ''      # key 0, but still counting
            if s.fault == 'other ending' and s.last == 0: return bytes([0x70, 0, 2, 0, 4, 0, 0, 10, 0, 0, 0, 0, 0x3A, 2, 0, 0, 0, 0]), 0, ''
            if s.fault == 'never finishes' and s.last == 0x80000: return bytes([0x70, 0, 0, 0, 1, 0, 0] + [0] * 11), 0, ''
            return bytes([0x70] + [0] * 17), 0, ''
        if c[0] == 0x3C:
            if s.fault == 'read-back fails' and s.last == 0: return b'', 2, '4/44/00'
            s.reads += 1; x = bytearray(s.f[o:o + n])
            if s.fault == 'unstable read' and s.reads == 70: x[5] ^= 1
            return bytes(x), 0, ''
        assert c[0] == 0x3B and not s.busy, 'command while busy'
        if bytes(c[:6]) == bytes.fromhex('3b066778899a'):
            if s.fault == 'unlock refused': return b'', 2, '5/24/00'
            s.unlocked = True; return b'', 0, ''
        assert s.unlocked, 'flash command while locked'
        if c[1] == 6:
            assert c[7] << 8 | c[8] == len(out) == 0x1000; s.ram[o & 0x3FFFF:(o & 0x3FFFF) + 0x1000] = out; s.uploads += 1
            if s.fault == 'drive vanishes' and o == 0x81000: s.dead = True
            return b'', 0, ''
        assert c[1] == 7; m = s.m; s.commits.append(o); s.last = o; s.busy = 3
        lo, hi = max(o, m['start']), min(o + 0x40000, m['end']); new = bytearray(s.ram[lo - o:hi - o])
        if m['keep'] and lo <= m['keep'][0] < hi: a, b = m['keep']; new[a - lo:b - lo] = s.f[a:b]
        if o == 0xC0000: new[m['marker'] - lo] = 0xFF
        s.f[lo:hi] = new
        if o == 0xC0000 and m['extra']: a, b = m['extra']; s.f[a:b] = s.ram[a - o:b - o]
        if o == 0x40000 and s.fault == 'bad write': s.f[0x6A000] ^= 1
        if o == 0: s.f[m['marker']] = 0x68
        return b'', 0, ''

def drive_for(chip):
    class SimDrive(slimlg.Drive):                   # only the hardware side is replaced; the command filters stay the real ones
        def open(s, dev): s.sr = 'srSIM'
        def check(s):
            if chip.dead: raise OSError('the drive disappeared or moved')
        def raw(s, c, n=0, out=None, to=20): return chip.raw(c, n, out)
        def polling(s): return chip.poll
        def users(s): return chip.use
    return SimDrive

def run(fn, argv, chip=None):
    clock = [0.0]; o = io.StringIO(); kw = {}
    if chip: kw['Drive'] = drive_for(chip)
    if fn is flash.main: kw.update(sleep=lambda x: clock.__setitem__(0, clock[0] + x), now=lambda: clock[0])
    try:
        with contextlib.redirect_stdout(o): fn(argv, **kw)
        rc = 0
    except SystemExit as e: rc = 1 if e.code else 0
    return rc, (o.getvalue().strip().splitlines() or ['usage'])[-1]

def main(argv):
    if len(argv) != 3 or argv[0] not in MODELS: sys.exit(__doc__)
    name, A, B = argv; m = MODELS[name]; OLD = load_dumps(m, A, B); NEW = patched(m, OLD); fails = 0; n = 0
    T = tempfile.TemporaryDirectory(); f = lambda x: os.path.join(T.name, x)
    def save(x, b):
        with open(f(x), 'wb') as h: h.write(b)
        return f(x)
    def flip(b, *at):
        b = bytearray(b)
        for i in at: b[i] ^= 1
        return bytes(b)
    def result(label, ok, msg):
        nonlocal fails, n
        n += 1; fails += not ok; print('%-4s %-46s %s' % ('ok' if ok else 'FAIL', label, msg.replace(T.name, '')[9:150]))
    def files(label, want, fn, argv):
        rc, msg = run(fn, argv); result(label, rc == want, msg)
    P = f('patched.bin')
    files('build the patched image', 0, build_patch.main, [name, A, B, P]); assert open(P, 'rb').read() == NEW
    files('build: output exists already', 1, build_patch.main, [name, A, B, P])
    files('build: same file given twice', 1, build_patch.main, [name, A, A, f('x')])
    files('build: dumps differ', 1, build_patch.main, [name, A, save('d', flip(OLD, 0x50000)), f('x')])
    for label, b in (('already patched dump', NEW), ('one other byte in the main firmware', flip(OLD, 0x50000)), ('two bytes changed, image sum still right', None),
                     ('no valid marker', flip(OLD, m['marker'])), ('short dump', OLD[:-1])):
        if b is None:                               # +1 on one word and -1 on another: only the SHA-256 can catch this
            b = bytearray(OLD); i, j = [k for k in range(0x50000, 0x51000, 2) if 0 < b[k] < 255][:2]; b[i] += 1; b[j] -= 1; b = bytes(b); assert slimlg.sum_ok(m, b)
        files('build: ' + label, 1, build_patch.main, [name, save('p', b), save('q', b), f('x')])
    other = next(k for k in MODELS if k != name)
    files('build: dump of the other model', 1, build_patch.main, [other, A, B, f('x')])

    for label, want, kw in (('dump', 0, {}), ('dump: unstable read', 1, dict(fault='unstable read')), ('dump: drive in its boot loader', 1, dict(boot=True)),
                            ('dump: other revision', 1, dict(inquiry=(b'\x05\x80\0\0\0\0\0\0HL-DT-ST' + ('DVDRAM ' + name).ljust(16).encode() + b'9.99').ljust(96, b'\0'))),
                            ('dump: other maker', 1, dict(inquiry=(b'\x05\x80\0\0\0\0\0\0OTHER   ' + ('DVDRAM ' + name).ljust(16).encode() + b'1.00').ljust(96, b'\0')))):
        k = Chip(name, OLD, **kw); out = f('o%d' % n); rc, msg = run(dump.main, ['sim', out], k)
        good = rc == want and (rc or all(open(os.path.join(out, x), 'rb').read() == OLD for x in os.listdir(out)) and len(os.listdir(out)) == 2)
        result(label, good and not k.uploads and not k.commits, msg)

    half = bytearray(OLD); half[0x80000:0xC0000] = b'\xff' * 0x40000; half[m['marker']] = 0xFF; half = bytes(half)
    sister = flip(OLD, 0xFA000, m['end'] + 0x20); region = bytearray(OLD); region[m['region'] + 1] ^= 1; region = bytes(region)
    rest = lambda c, img: bytes(img[:m['end']]) + bytes(c[m['end']:]) if not m['extra'] else bytes(img[:m['end']]) + bytes(c[m['end']:m['extra'][0]]) + bytes(img[slice(*m['extra'])]) + bytes(c[m['extra'][1]:])
    pa = ['patch', 'sim', A, B, P]; re = ['restore', 'sim', A, B]; W = ['--write']
    wrong = save('w', flip(NEW, 0x50000))
    cases = (  # label, arguments, flash before, exit code, flash after (None = not checked), chip options, must no write command be sent
        ('patch, check only', pa, OLD, 0, OLD, {}, True),
        ('restore, check only', re, NEW, 0, NEW, {}, True),
        ('patch', pa + W, OLD, 0, NEW, {}, False),
        ("patch, LG's other ending", pa + W, OLD, 0, NEW, dict(fault='other ending'), False),
        ('restore', re + W, NEW, 0, OLD, {}, False),
        ('restore a half-written drive', re + W, half, 0, OLD, dict(boot=True, tray='4/3E/00'), False),
        ('restore after a region change', re + W, rest(region, NEW), 0, region, {}, False),
        ('restore, unit data differs', re + W, sister, 1, sister, {}, True),
        ('restore, unit data differs, allowed', re + W + ['--other-unit-data'], sister, 0, sister, {}, False),
        ('patch: another drive of this model', pa + W, sister, 1, sister, {}, True),
        ('patch: region changed since the dump', pa + W, region, 1, region, {}, True),
        ('patch: already patched', pa + W, NEW, 1, NEW, {}, True),
        ('patch: drive in its boot loader', pa + W, half, 1, half, dict(boot=True), True),
        ('patch: image is not dump + five bytes', pa[:4] + [wrong] + W, OLD, 1, OLD, {}, True),
        ('restore: different boot loader', re + W, flip(OLD, 0x100), 1, None, {}, True),
        ('patch: disc in the drive', pa + W, OLD, 1, OLD, dict(tray=''), True),
        ('patch: kernel polling on', pa + W, OLD, 1, OLD, dict(polling='-1'), True),
        ('patch: another program uses the drive', pa + W, OLD, 1, OLD, dict(users=['123']), True),
        ('patch: unlock refused', pa + W, OLD, 1, OLD, dict(fault='unlock refused'), True),
        ('patch: a bad write is caught', pa + W, OLD, 1, None, dict(fault='bad write'), False),
        ('patch: read-back fails', pa + W, OLD, 1, NEW, dict(fault='read-back fails'), False),
        ('patch: drive vanishes', pa + W, OLD, 1, None, dict(fault='drive vanishes'), False),
        ('patch: a commit never finishes', pa + W, OLD, 1, None, dict(fault='never finishes'), False))
    for label, a, before, want, after, kw, quiet in cases:
        k = Chip(name, before, **kw); rc, msg = run(flash.main, a, k)
        ok = rc == want and (after is None or k.f == after) and k.f[:m['start']] == before[:m['start']]
        if quiet: ok = ok and not k.uploads and not k.commits
        if rc == 0 and not quiet: ok = ok and k.uploads == 256 and k.commits == [0xC0000, 0x80000, 0x40000, 0]
        if not quiet and rc: ok = ok and 'KEEP THE DRIVE POWERED' in msg
        result(label, ok, msg)
    for label, want, before, kw, text in (('verify: original firmware', 0, OLD, {}, 'ORIGINAL'), ('verify: patched firmware', 0, NEW, {}, 'PATCHED'),
                                          ('verify: another drive of this model', 1, sister, {}, 'neither'), ('verify: drive in its boot loader', 1, half, dict(boot=True), 'boot loader')):
        k = Chip(name, before, **kw); rc, msg = run(verify.main, ['sim', A, B], k); result(label, rc == want and text in msg and k.f == before and not k.uploads and not k.commits, msg)
    print('%s: %d of %d cases as expected' % (name, n - fails, n)); T.cleanup(); sys.exit(1 if fails else 0)

if __name__ == '__main__': main(sys.argv[1:])
