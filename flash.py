"""Patch:    flash.py patch   /dev/srN DUMP_A DUMP_B PATCHED [--write]
Restore:  flash.py restore /dev/srN DUMP_A DUMP_B         [--write]     (writes your original firmware back)

WITHOUT --write it only reads, checks and prints the plan. Run as root, tray empty, nothing else using the drive.
Restore also takes --other-unit-data, see the message it prints when that is needed.

The drive's boot loader does the writing, in four 256 KB sections. C0000 goes first and clears the valid marker, section 0 goes last and
sets it again. The boot loader area is never sent for writing, and the drive keeps its own serial number, calibration and region bytes.
The boot loader does not reliably report write errors, so the read-back at the end is the only proof. KEEP THE DRIVE POWERED until it matches."""
import os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import slimlg
from slimlg import SIZE, load_dumps, patched, say, stop

KEEP = 'KEEP THE DRIVE POWERED, do not unplug it. If it still answers, run: flash.py restore ... --write'

def finished(x, a):
    """LG's updater waits until information bytes, key, ASC and ASCQ are all zero. For section 0 it also accepts information = 00040000 with key, ASC and ASCQ set."""
    k, info, q, r = x[2] & 15, x[3:7], x[12], x[13]
    return (k, q, r) == (0, 0, 0) and not any(info) or a == 0 and info == b'\0\4\0\0' and bool(k and q and r)

def main(argv, Drive=slimlg.Drive, sleep=time.sleep, now=time.time):
    opt = {a for a in argv if a.startswith('--')}; arg = [a for a in argv if a not in opt]
    if not arg or len(arg) != {'patch': 5, 'restore': 4}.get(arg[0]) or opt - {'--write', '--other-unit-data'}: sys.exit(__doc__)
    patch = arg[0] == 'patch'; d = Drive(arg[1]); m = d.m
    bak = load_dumps(m, arg[2], arg[3]); new = patched(m, bak); img = new if patch else bak
    if patch and open(arg[4], 'rb').read() != new: stop('the patched image is not your dump plus exactly the five planned bytes')

    t = d.state(); say(d.name, 'on', d.sr, '| state', t or 'disc ready', '| IN ITS BOOT LOADER' if d.boot else '')
    if not t.startswith('2/3A') and not (d.boot and not patch): stop('take the disc out, close the tray and wait until the drive is idle')
    cur = d.read_all()
    say('flash now:', 'your original dump' if cur == bak else 'the patched image' if cur == new else 'something else')
    if patch and (cur != bak or d.boot): stop('the flash is not the firmware in your dump. Already patched, another drive, or changed since (a region change does that): dump again')
    s, e, r = m['start'], m['end'], m['region']
    if cur[:s] != img[:s]: stop('the boot loader area is not the one in your dump')
    want = bytearray(cur); want[s:e] = img[s:e]                     # what the boot loader writes; the rest stays as it is on the drive
    if m['extra']: want[slice(*m['extra'])] = img[slice(*m['extra'])]
    if m['keep']: want[slice(*m['keep'])] = cur[slice(*m['keep'])]
    unit = [i for i in range(s, SIZE) if want[i] != img[i] and not r <= i < r + 4]
    if unit and '--other-unit-data' not in opt:
        stop('%d bytes of serial number or calibration data (%05X..%05X) differ from your dump. Is this the drive the dump came from? '
             'Restore does not write them back. If you are sure it is the right drive, add --other-unit-data' % (len(unit), unit[0], unit[-1]))

    sec = [(a, sum(struct.unpack_from('>131072H', img, a)) & 0xFFFF) for a in (0xC0000, 0x80000, 0x40000, 0)]
    commit = lambda a, c: [0x3B, 7, 0, a >> 16, a >> 8 & 255, a & 255, 0x10, 0, 0, 0, c >> 8, c & 255]
    say('bytes that will change:', sum(x != y for x, y in zip(want, cur)))
    for a, c in sec: say('  plan: 64 uploads of 1000h at %05X, then %s' % (a, bytes(commit(a, c)).hex(' ')))
    def quiet():
        if d.polling() != '0': return 'the kernel still polls this drive. As root: echo 0 > /sys/block/%s/events_poll_msecs' % d.sr
        if d.users(): return 'another program has the drive open, process ' + ', '.join(d.users())
        return ''
    if '--write' not in opt:
        say('before --write:', quiet() or 'nothing else to do'); say('CHECK ONLY: nothing was written.'); return
    if quiet(): stop(quiet())

    for _ in range(60):                                             # wait while "becoming ready"
        if not d.state().startswith('2/04'): break
        sleep(.5)
    err = d.write([0x3B, 6, 0x67, 0x78, 0x89, 0x9A, 0, 0, 0, 0, 0, 0])
    if err: stop('unlock not accepted, no flash data was sent: ' + err)
    say('unlocked. Do not unplug the drive.'); done = 0
    def broke(why): stop('%s | sections finished: %d of 4. %s' % (why, done, KEEP))
    try:
        for a, c in sec:
            for o in range(a, a + 0x40000, 0x1000):
                err = d.write([0x3B, 6, 0, o >> 16, o >> 8 & 255, o & 255, 0, 0x10, 0, 0, 0, 0], img[o:o + 0x1000])
                if err: broke('upload %05X: %s' % (o, err))
            err = d.write(commit(a, c))
            if err: broke('commit %05X: %s' % (a, err))
            t0 = now()
            while True:
                sleep(.1); x, st, err = d.cmd([3, 0, 0, 0, 18, 0], 18)
                if st == 0 and len(x) >= 14 and finished(x, a): break
                if now() - t0 > 180: broke('commit %05X never finished: %s %s' % (a, x.hex(), err))
            done += 1; say('section %05X done in %.1f s' % (a, now() - t0))
        d.cmd([3, 0, 0, 0, 18, 0x80], 18)                           # LG's closing command
        for _ in range(60):
            if d.state().startswith(('2/3A', '6/28', '6/29')): break
            sleep(.5)
        for _ in range(4): d.state(); sleep(.5)
        got = d.read_all(fail=broke)
    except Exception as x: broke('%s: %s' % (type(x).__name__, x))  # SystemExit passes through
    bad = [i for i in range(SIZE) if got[i] != want[i]]
    if bad: broke('read back: %d bytes differ, %05X..%05X' % (len(bad), bad[0], bad[-1]))
    say('read back: MATCHES. Now unplug the drive, plug it back in and test it.')

if __name__ == '__main__': main(sys.argv[1:])
