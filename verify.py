"""verify.py /dev/srN DUMP_A DUMP_B : says which firmware the drive has now, compared with YOUR two dumps of it: original, patched or something else.
Only sends read commands. Use it after a flash, once the drive has been unplugged and plugged back in. Exit code 0 = original or patched."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slimlg
from slimlg import SIZE, load_dumps, patched, say, stop

def main(argv, Drive=slimlg.Drive):
    if len(argv) != 3: sys.exit(__doc__)
    d = Drive(argv[0]); old = load_dumps(d.m, argv[1], argv[2]); new = patched(d.m, old)
    if d.boot: stop('the drive is in its boot loader: the last flash did not finish. KEEP THE DRIVE POWERED and see "Going back" in the README')
    cur = d.read_all()
    if cur == old: say(d.name, 'has your ORIGINAL firmware'); return
    if cur == new: say(d.name, 'has the PATCHED firmware, byte for byte as planned'); return
    p = [i for i in range(SIZE) if cur[i] != new[i]]; o = [i for i in range(SIZE) if cur[i] != old[i]]
    stop('neither: %d bytes differ from the patched image (%05X..%05X), %d from your original. Another drive of this model, or the region was changed since the dump?'
         % (len(p), p[0], p[-1], len(o)))

if __name__ == '__main__': main(sys.argv[1:])
