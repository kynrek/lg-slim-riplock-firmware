"""build_patch.py MODEL DUMP_A DUMP_B OUT : makes the patched image from YOUR two dumps of ONE drive. Works on files only, touches no drive.
MODEL is GP60NB50 or GP65NB60. The result belongs to that one drive: never flash it onto another."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from slimlg import MODELS, load_dumps, patched, say, stop

def main(argv):
    if len(argv) != 4 or argv[0] not in MODELS: sys.exit(__doc__)
    m = MODELS[argv[0]]; b = load_dumps(m, argv[1], argv[2]); p = patched(m, b)
    if os.path.exists(argv[3]): stop(argv[3] + ' already exists')
    with open(argv[3], 'xb') as f: f.write(p)
    for i in sorted(m['patch']): say('%05X  %02X -> %02X' % (i, b[i], p[i]))
    say('saved', argv[3])

if __name__ == '__main__': main(sys.argv[1:])
