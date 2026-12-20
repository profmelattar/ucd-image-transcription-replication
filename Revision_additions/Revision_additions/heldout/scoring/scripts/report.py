#!/usr/bin/env python3
"""Tables for the held-out report. python3 -I report.py SCORING_DIR GT_PRIMARY REPLIES MAIN78_STATS RESCORE72_STATS
Writes SCORING_DIR/tables/*.csv and heldout_scoring_tables.xlsx."""
import sys, os, json, csv, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ucd_tools
from ucd_tools import TYPES, FUZZY, keyset, reply_to_rows
import heldout_stats as hs

sc, gtdir, rep, s78, s72 = sys.argv[1:6]
out = os.path.join(sc, "tables"); os.makedirs(out, exist_ok=True)
P = json.load(open(os.path.join(sc, "primary", "stats.json")))
A = json.load(open(s78)); B = json.load(open(s72))
M = ["Claude", "ChatGPT", "Gemini"]; MOD = dict(hs.MODELS)
f3 = lambda v: "" if v is None else f"{v:.3f}"

# 1. per type
with open(os.path.join(out, "1_per_type_PRF1.csv"), "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["mode", "element type", "diagrams with type"] + [f"{m} {k}" for m in M for k in ("P", "R", "F1", "F1 95% CI", "tp/gt/pred")])
    for mode in ("strict", "lenient"):
        for t in TYPES:
            r = [mode, t, P["diagrams_with_type"][t]]
            for m in M:
                x = P["pooled"][mode][m][t]; ci = P["bootstrap"][mode][m][t]
                r += [f3(x["P"]), f3(x["R"]), f3(x["F1"]), "" if not ci else f"[{ci[0]:.3f}, {ci[1]:.3f}]", f'{x["tp"]}/{x["n_gt"]}/{x["n_pred"]}']
            w.writerow(r)
        for key, lab in (("_micro", "Micro"), ("_mean_F1", "Macro F1 (types present)")):
            r = [mode, lab, ""]
            for m in M:
                x = P["pooled"][mode][m]
                if key == "_micro":
                    ci = P["bootstrap"][mode][m]["_micro_F1"]
                    r += [f3(x["_micro"]["P"]), f3(x["_micro"]["R"]), f3(x["_micro"]["F1"]), f"[{ci[0]:.3f}, {ci[1]:.3f}]", ""]
                else:
                    ci = P["bootstrap"][mode][m]["_mean_F1"]
                    r += ["", "", f3(x["_mean_F1"]), f"[{ci[0]:.3f}, {ci[1]:.3f}]", ""]
            w.writerow(r)

# 2. per run
with open(os.path.join(out, "2_per_run_micro.csv"), "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["mode", "model", "run1 micro-F1", "run2", "run3", "mean", "SD", "errors run1", "run2", "run3"])
    for mode in ("strict", "lenient"):
        for m in M:
            v = [P["per_run"][mode][m][str(r)]["_micro"]["F1"] for r in (1, 2, 3)]
            e = [P["per_run"][mode][m][str(r)]["_errors"] for r in (1, 2, 3)]
            w.writerow([mode, m] + [f3(x) for x in v] + [f3(sum(v) / 3), f"{statistics.stdev(v):.4f}"] + e)

# 3. per diagram (recomputed with the same matching, lenient = noparen like primary)
orig = ucd_tools.norm_l
gt = hs.load_gt(gtdir)
rows = []
for mod, name in hs.MODELS:
    for did in sorted(gt):
        for mode in ("strict", "lenient"):
            if mode == "lenient":
                ucd_tools.norm_l = lambda s, side, name_like=True: orig(s, "pred", name_like)
            else:
                ucd_tools.norm_l = orig
            tp = ng = npd = 0
            for run in (1, 2, 3):
                d = json.load(open(os.path.join(rep, mod, f"run{run}", did + ".json")))
                g = keyset(gt[did], mode == "lenient", "gt"); pr = keyset(reply_to_rows(d), mode == "lenient", "pred")
                for t in TYPES:
                    fl, ex = hs.match_flags(g[t], pr[t], t in FUZZY, mode == "lenient")
                    tp += sum(fl); ng += len(g[t]); npd += len(pr[t])
            rows.append((name, did, mode, tp, ng, npd))
ucd_tools.norm_l = orig
per = {}
for name, did, mode, tp, ng, npd in rows:
    per[(name, did, mode)] = (tp, ng, npd)
with open(os.path.join(out, "3_per_diagram.csv"), "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["diagram", "GT elements"] + [f"{m} {k}" for m in M for k in ("strict F1", "lenient F1", "lenient errors (3 runs)")])
    for did in sorted(gt):
        ng = per[("Claude", did, "lenient")][1] // 3
        r = [did, ng]
        for m in M:
            for mode in ("strict", "lenient"):
                tp, n, p = per[(m, did, mode)]; r.append(f3(2 * tp / (n + p)))
            tp, n, p = per[(m, did, "lenient")]; r.append(n + p - 2 * tp)
        w.writerow(r)

# 4. comparison with 78 and 72
with open(os.path.join(out, "4_compare_78_72_heldout.csv"), "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["mode", "measure", "model", "78 (all)", "78 CI", "72 (non-pilot)", "72 CI", "held-out 15", "held-out CI", "held-out minus 72"])
    for mode in ("strict", "lenient"):
        for t in ["_micro_F1"] + TYPES:
            for m in M:
                vals = []
                for S in (A, B, P):
                    if t == "_micro_F1":
                        v = S["pooled"][mode][m]["_micro"]["F1"]
                    else:
                        v = S["pooled"][mode][m][t]["F1"]
                    ci = S["bootstrap"][mode][m].get(t)
                    vals += [v, ci]
                if vals[4] is None and vals[0] is None: continue
                d = None if vals[4] is None or vals[2] is None else vals[4] - vals[2]
                w.writerow([mode, "Micro F1" if t == "_micro_F1" else t, m,
                            f3(vals[0]), "" if not vals[1] else f"[{vals[1][0]:.3f}, {vals[1][1]:.3f}]",
                            f3(vals[2]), "" if not vals[3] else f"[{vals[3][0]:.3f}, {vals[3][1]:.3f}]",
                            f3(vals[4]), "" if not vals[5] else f"[{vals[5][0]:.3f}, {vals[5][1]:.3f}]",
                            "" if d is None else f"{d:+.3f}"])

# 5. tests and other measures
with open(os.path.join(out, "5_tests_and_other.csv"), "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["block", "mode", "item", "value"])
    for mode in ("strict", "lenient"):
        for pair, v in P["permutation"][mode].items():
            for k in ("micro_diff", "p_micro", "p_micro_holm", "macro_diff", "p_macro", "p_macro_holm"):
                w.writerow(["permutation", mode, f"{pair} {k}", f"{v[k]:.4f}"])
    for m in M:
        for k, v in P["concentration"][m].items():
            w.writerow(["concentration (lenient)", "", f"{m} {k}", v if not isinstance(v, float) else f"{v:.3f}"])
        for k in ("kappa", "unanimous_share", "items"):
            v = P["fleiss"][m][k]; w.writerow(["run-to-run Fleiss", "lenient", f"{m} {k}", v if isinstance(v, int) else f"{v:.3f}"])
        rr = P["run_to_run"][m]["total"]; tot = sum(rr.values())
        w.writerow(["run-to-run", "lenient", f"{m} GT elements found in all 3 runs", f"{rr['all3']}/{tot} = {rr['all3']/tot:.3f}"])
        w.writerow(["spearman size vs errors", "lenient", m, f"rho {P['spearman'][m]['rho']:.3f}, p {P['spearman'][m]['p']:.3f}"])

# 6. sensitivity
with open(os.path.join(out, "6_sensitivity.csv"), "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["variant", "mode", "model", "micro P", "micro R", "micro F1", "CI", "macro F1", "errors"])
    for v, lab in (("primary", "Primary: GT with the first author's 2026-12-20 corrections, lenient keeps GT parentheses"),
                   ("sens_scorer_unchanged", "Corrected GT, main-study lenient rule unchanged"),
                   ("sens_h08_excluded", "Corrected GT but H08 boundary excluded (reading: no boundary row)"),
                   ("sens_as_uploaded", "GT exactly as uploaded, scorer unchanged")):
        S = json.load(open(os.path.join(sc, v, "stats.json")))
        for mode in ("strict", "lenient"):
            for m in M:
                x = S["pooled"][mode][m]; ci = S["bootstrap"][mode][m]["_micro_F1"]
                w.writerow([lab, mode, m, f3(x["_micro"]["P"]), f3(x["_micro"]["R"]), f3(x["_micro"]["F1"]), f"[{ci[0]:.3f}, {ci[1]:.3f}]", f3(x["_mean_F1"]), x["_errors"]])

# xlsx of all tables
import openpyxl
wb = openpyxl.Workbook(); wb.remove(wb.active)
for fn in sorted(os.listdir(out)):
    if not fn.endswith(".csv"): continue
    ws = wb.create_sheet(fn[:-4][:31])
    for r in csv.reader(open(os.path.join(out, fn))):
        ws.append([float(c) if c.replace('.', '', 1).replace('-', '', 1).isdigit() and c.count('.') <= 1 else c for c in r])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 16
    ws.column_dimensions["B"].width = 28
wb.save(os.path.join(sc, "heldout_scoring_tables.xlsx"))
print("ok")
