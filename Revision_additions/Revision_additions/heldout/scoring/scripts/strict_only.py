"""List errors that occur under strict matching but not under lenient (primary GT).
python3 -I strict_only.py GT_PRIMARY REPLIES OUT.txt"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ucd_tools
from ucd_tools import TYPES, FUZZY, keyset, reply_to_rows
import heldout_stats as hs
gt = hs.load_gt(sys.argv[1]); rep = sys.argv[2]; lines = []
orig = ucd_tools.norm_l
for mod, name in hs.MODELS:
    for did in sorted(gt):
        for run in (1, 2, 3):
            d = json.load(open(os.path.join(rep, mod, f"run{run}", did + ".json")))
            g = keyset(gt[did], False, "gt"); pr = keyset(reply_to_rows(d), False, "pred")
            ucd_tools.norm_l = lambda s, side, name_like=True: orig(s, "pred", name_like)
            gl = keyset(gt[did], True, "gt"); pl = keyset(reply_to_rows(d), True, "pred")
            ucd_tools.norm_l = orig
            for t in TYPES:
                fs, ex = hs.match_flags(g[t], pr[t], t in FUZZY, False)
                fl, exl = hs.match_flags(gl[t], pl[t], t in FUZZY, True)
                if (len(fs) - sum(fs)) + len(ex) > (len(fl) - sum(fl)) + len(exl):
                    miss = [" | ".join(k) for k, h in zip(g[t], fs) if not h]
                    lines.append(f"{name}\t{did}\trun{run}\t{t}\tMISSING {miss}\tEXTRA {[' | '.join(k) for k in ex]}")
open(sys.argv[3], "w").write("\n".join(lines) + "\n"); print("\n".join(lines))
