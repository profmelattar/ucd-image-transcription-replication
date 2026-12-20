#!/usr/bin/env python3
"""Prompt-variant comparison: frozen v1.0 vs v1.0+M (v1.0 plus a UML metamodel excerpt).

  python compare_variant.py GT_DIR V10_DIR VARIANT_DIR OUT_DIR [B]

GT_DIR       the 78 consensus ground-truth sheets (Final Ground Truth v4)
V10_DIR      replies of the main run with prompt v1.0:  V10_DIR/<provider>/run<k>/Dnn.json
VARIANT_DIR  replies with prompt v1.0+M, same layout (written by batch_run.py, default variant_out)
OUT_DIR      receives variant_f1_by_type.csv, variant_tests.csv, variant_summary.json, variant_report.md
B            resamples for bootstrap and permutation (default 10000)

Matching, keys, strict and lenient modes and F1 = 2tp/(gt+pred) pooled over the 3 runs are those of
the main study (ucd_tools.py and paper_stats.match_flags, unchanged; this file imports them).
Sets: all 78 diagrams and the 72 non-pilot diagrams (pilot = D03 D12 D27 D38 D48 D61).
Per model and set: per-type F1 for both prompts and the difference (v1.0+M minus v1.0) with a 95%
diagram-bootstrap interval (paired: each resampled diagram carries both prompts' three runs);
micro- and macro-F1 differences with a paired sign-flip permutation test per diagram (prompt labels
swapped within a diagram), Holm-corrected over the three models within each mode and set.
Also: usable / fenced counts per prompt from run_log.csv when present. Seed 20261107.
"""
import csv, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ucd_tools import TYPES, FUZZY, keyset, reply_to_rows, load_gt  # noqa: E402
from paper_stats import match_flags, prf, MODELS, PILOT  # noqa: E402

PROMPTS = ("v1.0", "v1.0+M")


def counts_for(gt, rep_dir, dids):
    """c[mode][model][did][type] = [tp, n_gt, n_pred] summed over the 3 runs; missing replies listed."""
    c = {m: {mod: {d: {t: [0, 0, 0] for t in TYPES} for d in dids} for mod, _ in MODELS} for m in ("strict", "lenient")}
    missing = []
    for mod, _ in MODELS:
        for run in (1, 2, 3):
            for did in dids:
                f = os.path.join(rep_dir, mod, f"run{run}", did + ".json")
                if not os.path.exists(f):
                    missing.append(f"{mod}/run{run}/{did}")
                    d = {}  # a missing reply counts as an empty transcription (all ground truth missed)
                else:
                    d = json.load(open(f, encoding="utf-8"))
                for mode in ("strict", "lenient"):
                    le = mode == "lenient"
                    g = keyset(gt[did], le, "gt"); pr = keyset(reply_to_rows(d), le, "pred")
                    for t in TYPES:
                        flags, _ = match_flags(g[t], pr[t], t in FUZZY, le)
                        x = c[mode][mod][did][t]
                        x[0] += sum(flags); x[1] += len(g[t]); x[2] += len(pr[t])
    return c, missing


def pool(cs):
    tot = {t: [0, 0, 0] for t in TYPES}
    for c in cs:
        for t in TYPES:
            x = c[t]; y = tot[t]; y[0] += x[0]; y[1] += x[1]; y[2] += x[2]
    return tot


def scores(tot):
    f = {t: prf(*tot[t])[2] for t in TYPES}
    fs = [v for v in f.values() if v is not None]
    tp = sum(v[0] for v in tot.values()); ng = sum(v[1] for v in tot.values()); npd = sum(v[2] for v in tot.values())
    f["_micro_F1"] = 2 * tp / (ng + npd) if ng + npd else None
    f["_macro_F1"] = sum(fs) / len(fs) if fs else None
    f["_errors"] = (ng - tp) + (npd - tp)
    return f


def ci(v):
    v = sorted(x for x in v if x is not None)
    return [v[int(0.025 * (len(v) - 1))], v[int(0.975 * (len(v) - 1))]] if v else None


def holm(res, key):
    items = sorted(res, key=lambda r: r[key]); m = len(items); prev = 0
    for i, r in enumerate(items):
        prev = min(1.0, max(prev, (m - i) * r[key])); r[key + "_holm"] = prev


def runlog(rep_dir):
    out = {}
    for mod, _ in MODELS:
        f = os.path.join(rep_dir, mod, "run_log.csv")
        if not os.path.exists(f):
            continue
        last = {}
        for r in csv.DictReader(open(f, encoding="utf-8")):
            last[r["custom_id"]] = r  # a later re-submission replaces an earlier row
        rows = list(last.values())
        out[mod] = dict(rows=len(rows), usable=sum(r["valid_json"] == "True" for r in rows),
                        fenced=sum(r["fenced"] == "True" for r in rows),
                        input_tokens=sum(int(r["input_tokens"] or 0) for r in rows),
                        output_tokens=sum(int(r["output_tokens"] or 0) for r in rows),
                        models_returned=sorted({r["model_returned"] for r in rows if r["model_returned"]}))
    return out


def main(gt_dir, v10, var, out, B=10000):
    os.makedirs(out, exist_ok=True)
    gt = load_gt(gt_dir); dids = sorted(gt)
    if len(dids) != 78:
        print(f"Warning: {len(dids)} ground-truth sheets found, expected 78.")
    C = {}; miss = {}
    C["v1.0"], miss["v1.0"] = counts_for(gt, v10, dids)
    C["v1.0+M"], miss["v1.0+M"] = counts_for(gt, var, dids)
    for p in PROMPTS:
        if miss[p]:
            print(f"{p}: {len(miss[p])} replies missing (scored as empty): {', '.join(miss[p][:10])}{' ...' if len(miss[p]) > 10 else ''}")
    sets = {"78": dids, "72": [d for d in dids if d not in PILOT]}
    rng = random.Random(20261107)
    S = {"missing": miss, "run_logs": {p: runlog(d) for p, d in zip(PROMPTS, (v10, var))}, "sets": {}}
    rows, tests = [], []
    for sname, ds in sets.items():
        S["sets"][sname] = {}
        for mode in ("strict", "lenient"):
            S["sets"][sname][mode] = {}
            res_mode = []
            for mod, name in MODELS:
                A = [C["v1.0"][mode][mod][d] for d in ds]; Bm = [C["v1.0+M"][mode][mod][d] for d in ds]
                sa, sb = scores(pool(A)), scores(pool(Bm))
                ta, tb = pool(A), pool(Bm)
                # paired bootstrap of the differences
                boot = {k: [] for k in TYPES + ["_micro_F1", "_macro_F1"]}
                idx = range(len(ds))
                for _ in range(B):
                    pick = [rng.choice(idx) for _ in idx]
                    xa = scores(pool([A[i] for i in pick])); xb = scores(pool([Bm[i] for i in pick]))
                    for k in boot:
                        boot[k].append(None if xa[k] is None or xb[k] is None else xb[k] - xa[k])
                # paired sign-flip permutation on micro and macro F1
                obs = [sb["_micro_F1"] - sa["_micro_F1"], sb["_macro_F1"] - sa["_macro_F1"]]
                ge = [0, 0]
                for _ in range(B):
                    xa, xb = [], []
                    for u, v in zip(A, Bm):
                        if rng.random() < 0.5: u, v = v, u
                        xa.append(u); xb.append(v)
                    pa, pb = scores(pool(xa)), scores(pool(xb))
                    if abs(pb["_micro_F1"] - pa["_micro_F1"]) >= abs(obs[0]) - 1e-12: ge[0] += 1
                    if abs(pb["_macro_F1"] - pa["_macro_F1"]) >= abs(obs[1]) - 1e-12: ge[1] += 1
                r = dict(set=sname, mode=mode, model=name, micro_v10=sa["_micro_F1"], micro_v10M=sb["_micro_F1"],
                         micro_diff=obs[0], micro_diff_CI=ci(boot["_micro_F1"]), p_micro=(ge[0] + 1) / (B + 1),
                         macro_v10=sa["_macro_F1"], macro_v10M=sb["_macro_F1"], macro_diff=obs[1],
                         macro_diff_CI=ci(boot["_macro_F1"]), p_macro=(ge[1] + 1) / (B + 1),
                         errors_v10=sa["_errors"], errors_v10M=sb["_errors"])
                res_mode.append(r)
                S["sets"][sname][mode][name] = {"v1.0": sa, "v1.0+M": sb, "diff_CI": {k: ci(v) for k, v in boot.items()}}
                for t in TYPES:
                    fa, fb = sa[t], sb[t]
                    rows.append([sname, mode, name, t, *(f"{x}" for x in ta[t]), "" if fa is None else f"{fa:.3f}",
                                 *(f"{x}" for x in tb[t]), "" if fb is None else f"{fb:.3f}",
                                 "" if fa is None or fb is None else f"{fb - fa:+.3f}",
                                 "" if not ci(boot[t]) else "[{:+.3f}, {:+.3f}]".format(*ci(boot[t]))])
            holm(res_mode, "p_micro"); holm(res_mode, "p_macro")
            tests += res_mode
    with open(os.path.join(out, "variant_f1_by_type.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["set", "mode", "model", "element type", "v1.0 tp", "v1.0 gt", "v1.0 pred", "v1.0 F1",
                    "v1.0+M tp", "v1.0+M gt", "v1.0+M pred", "v1.0+M F1", "diff F1", "diff 95% CI"])
        w.writerows(rows)
    keys = list(tests[0].keys())
    with open(os.path.join(out, "variant_tests.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(keys)
        for r in tests:
            w.writerow([("[{:+.4f}, {:+.4f}]".format(*r[k]) if isinstance(r[k], list) else
                         f"{r[k]:.4f}" if isinstance(r[k], float) else r[k]) for k in keys])
    S["tests"] = tests
    json.dump(S, open(os.path.join(out, "variant_summary.json"), "w", encoding="utf-8"), indent=1)
    # short markdown report
    L = ["# Prompt variant v1.0+M vs frozen v1.0", "",
         "Difference = v1.0+M minus v1.0, F1 pooled over 3 runs. CI = paired diagram bootstrap; p = paired sign-flip permutation, Holm over the 3 models.", ""]
    for sname in ("78", "72"):
        for mode in ("strict", "lenient"):
            L += [f"## {sname} diagrams, {mode}", "", "| Model | micro v1.0 | micro v1.0+M | diff [95% CI] | p (Holm) | macro v1.0 | macro v1.0+M | diff [95% CI] | p (Holm) |", "|---|---|---|---|---|---|---|---|---|"]
            for r in tests:
                if r["set"] == sname and r["mode"] == mode:
                    c1, c2 = r["micro_diff_CI"], r["macro_diff_CI"]
                    L.append(f"| {r['model']} | {r['micro_v10']:.3f} | {r['micro_v10M']:.3f} | {r['micro_diff']:+.3f} [{c1[0]:+.3f}, {c1[1]:+.3f}] | {r['p_micro_holm']:.3f} | "
                             f"{r['macro_v10']:.3f} | {r['macro_v10M']:.3f} | {r['macro_diff']:+.3f} [{c2[0]:+.3f}, {c2[1]:+.3f}] | {r['p_macro_holm']:.3f} |")
            L.append("")
    L += ["## Replies", ""]
    for p in PROMPTS:
        for mod, info in S["run_logs"][p].items():
            L.append(f"- {p} {mod}: {info['usable']}/{info['rows']} usable, {info['fenced']} fenced, tokens in/out {info['input_tokens']:,}/{info['output_tokens']:,}, model {', '.join(info['models_returned'])}")
        if miss[p]:
            L.append(f"- {p}: {len(miss[p])} replies missing, scored as empty")
    open(os.path.join(out, "variant_report.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 4:
        sys.exit(__doc__)
    main(a[0], a[1], a[2], a[3], int(a[4]) if len(a) > 4 else 10000)
