"""slimlg.py : what the other scripts share. The numbers for each model, and SCSI access to ONE drive through Linux /dev/sgN.
Drive.cmd() can only send read commands. Drive.write() is the only place that can change flash, and only flash.py calls it."""
import ctypes, fcntl, glob, hashlib, os, struct, sys, time

SIZE = 0x100000                                     # 1 MiB of flash
MODELS = {
    'GP60NB50': dict(
        rev='1.00', chip='MT1885',
        start=0xE000, end=0xE8000,                  # what the boot loader erases and writes: E000-E7FFF
        sum_end=0xE0000, sum_at=0xE706A,            # image sum: 16-bit little-endian words from start to sum_end
        extra=None, keep=(0xE7000, 0xE706A),         # keep: unit data inside that area, which the boot loader preserves
        region=0xEC000, marker=0xE7FFF,
        main='4483f9b2ea5948e739ef6daaf76758853aaabcd88ed5fd4875aacf229dbc5bce',   # SHA-256 of start..sum_end: LG's program only, no serial number or calibration
        patch={0x6A368: (0x7B, 0x83),               # check byte of the 1 KB block that holds the riplock code
               0x6A456: (0x46, 0x5C), 0x6A457: (0x05, 0x45),   # the riplock byte: 2A -> 2D once unpacked
               0xE706A: (0xE1, 0xFF), 0xE706B: (0x0F, 0x4F)}),  # image sum
    'GP65NB60': dict(
        rev='RF01', chip='MT1887',
        start=0xB000, end=0xEF000,
        sum_end=0xEF000, sum_at=0xF906A,
        extra=(0xF906A, 0xF90C0),                   # also rewritten by the boot loader: image sum and model text
        keep=None, region=0xF8000, marker=0xEEFFF,
        main='68de76dcbc45c451d4c909b8a915aa38be28219aa812d7e1fdd3882bf93bd6d3',
        patch={0x6A171: (0x9C, 0x6E),               # check byte of the 1 KB block
               0x6A2D8: (0x0A, 0x0D), 0x6A2D9: (0x12, 0x52),   # the riplock comparison: 04 -> FF in three places once unpacked
               0xF906A: (0xFF, 0x02), 0xF906B: (0x93, 0xA6)}),  # image sum
}

def say(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def stop(why): say('STOP:', why); sys.exit(1)

def image_sum(m, b):
    return sum(struct.unpack_from('<%dH' % ((m['sum_end'] - m['start']) // 2), b, m['start'])) & 0xFFFF
def sum_ok(m, b): return image_sum(m, b) == struct.unpack_from('<H', b, m['sum_at'])[0]

def load_dumps(m, a, b):
    """The user's two dumps of one drive. Refuses unless they are two files, identical, and unmodified firmware of the expected version."""
    if os.path.samefile(a, b): stop('give two separate dumps, not the same file twice')
    x, y = open(a, 'rb').read(), open(b, 'rb').read()
    if len(x) != SIZE: stop('%s is %d bytes, not 1 MiB' % (a, len(x)))
    if x != y: stop('the two dumps differ. Do not flash anything; dump again')
    if x[m['marker']] != 0x68: stop('the valid marker is missing: this dump is not from a healthy drive')
    bad = ['%05X' % i for i, (old, new) in m['patch'].items() if x[i] != old]
    if bad: stop('the original bytes do not match at ' + ', '.join(bad) + ': other firmware, or already patched')
    if not sum_ok(m, x): stop('the image sum in the dump is wrong')
    if hashlib.sha256(x[m['start']:m['sum_end']]).hexdigest() != m['main']: stop('the main firmware is not the version these byte changes were made for')
    return x

def patched(m, b):
    """b with the five bytes changed, and the result checked again."""
    p = bytearray(b)
    for i, (old, new) in m['patch'].items():
        if p[i] != old: stop('original byte at %05X does not match' % i)
        p[i] = new
    p = bytes(p)
    if not sum_ok(m, p): stop('the image sum of the patched image is wrong')
    if [i for i in range(SIZE) if p[i] != b[i]] != sorted(m['patch']): stop('more than the five planned bytes changed')
    return p

class H(ctypes.Structure):                          # sg_io_hdr
    _fields_ = [('iid', ctypes.c_int), ('dir', ctypes.c_int), ('cl', ctypes.c_ubyte), ('mxsb', ctypes.c_ubyte), ('iov', ctypes.c_ushort),
                ('dl', ctypes.c_uint), ('dp', ctypes.c_void_p), ('cp', ctypes.c_void_p), ('sp', ctypes.c_void_p), ('to', ctypes.c_uint),
                ('fl', ctypes.c_uint), ('pid', ctypes.c_int), ('up', ctypes.c_void_p), ('st', ctypes.c_ubyte), ('ms', ctypes.c_ubyte),
                ('mst', ctypes.c_ubyte), ('sbw', ctypes.c_ubyte), ('hs', ctypes.c_ushort), ('ds', ctypes.c_ushort), ('res', ctypes.c_int),
                ('dur', ctypes.c_uint), ('info', ctypes.c_uint)]

class Drive:
    READ = {0x00, 0x03, 0x12, 0x3C}                 # TEST UNIT READY, REQUEST SENSE, INQUIRY, READ BUFFER
    def __init__(s, dev):
        s.open(dev)
        d, st, e = s.cmd([0x12, 0, 0, 0, 96, 0], 96)
        if st or d[8:16] != b'HL-DT-ST': stop('this is not an LG (HL-DT-ST) drive: %r %s' % (d[8:36], e))
        name = [k for k in MODELS if k.encode() in d[16:32]]
        if not name: stop('model not supported: %r' % d[16:32])
        s.name = name[0]; s.m = MODELS[s.name]; s.inq = d; s.boot = d[32:36] == b'BOOT'
        if not s.boot and d[32:36] != s.m['rev'].encode(): stop('firmware revision is %r, these scripts are only for %s' % (d[32:36], s.m['rev']))
    def open(s, dev):
        s.sr = os.path.basename(os.path.realpath(dev))
        g = glob.glob('/sys/block/%s/device/scsi_generic/sg*' % s.sr)
        if not s.sr.startswith('sr') or len(g) != 1: stop('%s is not an optical drive /dev/srN with an sg node (try: modprobe sg)' % dev)
        s.sg = os.path.basename(g[0]); s.where = os.path.realpath('/sys/block/%s/device' % s.sr)
        s.fd = os.open('/dev/' + s.sg, os.O_RDWR | os.O_NONBLOCK)
    def check(s):
        """before every command: the same drive is still behind the same names"""
        if os.path.realpath('/sys/block/%s/device' % s.sr) != s.where or not os.path.isdir('/sys/block/%s/device/scsi_generic/%s' % (s.sr, s.sg)):
            raise OSError('the drive disappeared or moved')
    def raw(s, c, n=0, out=None, to=20):
        L = len(out) if out else n
        cb = (ctypes.c_ubyte * len(c))(*c); b = (ctypes.c_ubyte * max(L, 1))(*(out or b'')); se = (ctypes.c_ubyte * 32)()
        h = H(ord('S'), -2 if out else -3 if n else -1, len(c), 32, 0, L, ctypes.addressof(b), ctypes.addressof(cb), ctypes.addressof(se), to * 1000)
        fcntl.ioctl(s.fd, 0x2285, h); x = bytes(se)
        bad = h.st or h.hs or h.ds & 15
        e = '' if not bad else '%X/%02X/%02X' % (x[2] & 15, x[12], x[13]) if h.st else 'host %d drv %d' % (h.hs, h.ds)
        return bytes(b)[:L - h.res] if n else b'', h.st or (0x100 if bad else 0), e
    def cmd(s, c, n=0):
        if c[0] not in s.READ: raise SystemExit('refused opcode %02X' % c[0])
        s.check(); return s.raw(c, n)
    def write(s, c, out=None):
        if c[0] != 0x3B or c[1] not in (6, 7) or len(c) != 12: raise SystemExit('refused')
        s.check(); return s.raw(c, 0, out, 100)[2]
    def state(s): return s.cmd([0] * 6)[2]          # '' = disc ready, 2/3A/xx = no disc
    def read_all(s, chunk=0x4000, fail=stop):
        o = b''
        for a in range(0, SIZE, chunk):
            x, st, e = s.cmd([0x3C, 6, 0, a >> 16, a >> 8 & 255, a & 255, chunk >> 16, chunk >> 8 & 255, chunk & 255, 0], chunk)
            if st or len(x) != chunk: fail('flash read at %05X: %s' % (a, e or 'short read'))
            o += x
        return o
    def polling(s):
        with open('/sys/block/%s/events_poll_msecs' % s.sr) as f: return f.read().strip()
    def users(s):
        """other programs that have the drive open (sees all of them only when run as root)"""
        out = set()
        for p in glob.glob('/proc/[0-9]*/fd/*'):
            try:
                pid = p.split('/')[2]
                if int(pid) != os.getpid() and os.readlink(p) in ('/dev/' + s.sr, '/dev/' + s.sg): out.add(pid)
            except OSError: pass
        return sorted(out)
