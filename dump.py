"""dump.py /dev/srN OUTDIR : reads the drive's whole 1 MiB flash twice, with different block sizes, compares, and saves both dumps.
Only sends read commands. Never overwrites a file."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slimlg
from slimlg import say, stop

def main(argv, Drive=slimlg.Drive):
    if len(argv) != 2: sys.exit(__doc__)
    d = Drive(argv[0]); out = argv[1]
    if d.boot: stop('the drive is in its boot loader; this would not be a healthy dump')
    say(d.name, d.m['rev'], 'on', argv[0])
    p = [os.path.join(out, '%s_dump_%s.bin' % (d.name, k)) for k in 'ab']
    if any(os.path.exists(x) for x in p): stop('a dump already exists in %s; use another folder' % out)
    a = d.read_all(0x4000); b = d.read_all(0x2000)
    if a != b: stop('the two reads differ; nothing saved')
    os.makedirs(out, exist_ok=True)
    for x, y in zip(p, (a, b)):
        with open(x, 'xb') as f: f.write(y)
        say('saved', x)
    say('both reads are identical. Keep a copy somewhere safe: it is the only copy of this drive\'s serial number and calibration.')

if __name__ == '__main__': main(sys.argv[1:])
