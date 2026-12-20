import json,sys,csv
a=json.load(open(sys.argv[1]));b=json.load(open(sys.argv[2]));out=sys.argv[3]
M=["Claude","ChatGPT","Gemini"]
T=[t for t in a["pooled"]["strict"]["Claude"] if not t.startswith("_")]
f=lambda x:"—" if x is None else f"{x:.3f}"
rows=[]
for mode in ("strict","lenient"):
  for t in T+["_micro_F1","_mean_F1"]:
    r=[mode,t.replace("_mean_F1","Macro F1 (mean over types)").replace("_micro_F1","Micro F1"),a["diagrams_with_type"].get(t,""),b["diagrams_with_type"].get(t,"")]
    for m in M:
      def get(S):
        p=S["pooled"][mode][m]
        if t=="_micro_F1": v=p["_micro"]["F1"]; n=""
        elif t=="_mean_F1": v=p["_mean_F1"]; n=""
        else: v=p[t]["F1"]; n=f'{p[t]["tp"]}/{p[t]["n_gt"]}/{p[t]["n_pred"]}'
        ci=S["bootstrap"][mode][m].get(t); 
        return v,n,ci
      v1,n1,c1=get(a);v2,n2,c2=get(b)
      d=None if v1 is None or v2 is None else v2-v1
      r+= [f(v1),"" if not c1 else f"[{f(c1[0])}, {f(c1[1])}]",n1,f(v2),"" if not c2 else f"[{f(c2[0])}, {f(c2[1])}]",n2,"—" if d is None else f"{d:+.3f}"]
    rows.append(r)
hdr=["mode","element type","diagrams (78)","diagrams (72)"]
for m in M: hdr+=[f"{m} F1 78",f"{m} CI 78",f"{m} tp/gt/pred 78",f"{m} F1 72",f"{m} CI 72",f"{m} tp/gt/pred 72",f"{m} diff (72-78)"]
with open(out+"/f1_by_type_78_vs_72.csv","w",newline="") as fh:
  w=csv.writer(fh);w.writerow(hdr);w.writerows(rows)
# tests
with open(out+"/tests_78_vs_72.csv","w",newline="") as fh:
  w=csv.writer(fh);w.writerow(["mode","pair","set","micro_diff","p_micro","p_micro_holm","macro_diff","p_macro","p_macro_holm","boot_CI_micro_diff","boot_CI_macro_diff"])
  for mode in ("strict","lenient"):
    for pair in a["permutation"][mode]:
      for nm,S in (("78",a),("72",b)):
        v=S["permutation"][mode][pair];k=pair.replace(" vs ","-")
        cm=S["paired_diff"][mode][k+"_micro_F1"];cM=S["paired_diff"][mode][k+"_mean_F1"]
        w.writerow([mode,pair,nm,f"{v['micro_diff']:+.4f}",f"{v['p_micro']:.4f}",f"{v['p_micro_holm']:.4f}",f"{v['macro_diff']:+.4f}",f"{v['p_macro']:.4f}",f"{v['p_macro_holm']:.4f}",f"[{cm[0]:+.4f}, {cm[1]:+.4f}]",f"[{cM[0]:+.4f}, {cM[1]:+.4f}]"])
with open(out+"/other_78_vs_72.csv","w",newline="") as fh:
  w=csv.writer(fh);w.writerow(["model","measure","78","72"])
  for m in M:
    for mode in ("strict","lenient"):
      w.writerow([m,f"errors ({mode})",a["pooled"][mode][m]["_errors"],b["pooled"][mode][m]["_errors"]])
    ca,cb=a["concentration"][m],b["concentration"][m]
    for k in ("diagrams_with_errors","error_free","top5_share"):
      w.writerow([m,k,round(ca[k],3),round(cb[k],3)])
    for k in ("rho","p"): w.writerow([m,"spearman_"+k,round(a["spearman"][m][k],3),round(b["spearman"][m][k],3)])
    for k in ("kappa","unanimous_share"): w.writerow([m,"fleiss_"+k,round(a["fleiss"][m][k],3),round(b["fleiss"][m][k],3)])
