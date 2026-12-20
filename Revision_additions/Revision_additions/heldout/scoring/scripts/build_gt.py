#!/usr/bin/env python3
"""Build the held-out ground-truth sheets used for scoring from the first author's reconciled sheets.

  python3 -I build_gt.py SRC_DIR OUT_ROOT

SRC_DIR  : the 15 uploaded workbooks (01_H01.xlsx .. 15_H15.xlsx), sheet "Reconciled"
OUT_ROOT : receives three folders of 4-column sheets (Element, Name, Related, Details):
  as_uploaded/   columns A-D exactly as uploaded (Review status column, Pending review sheet and
                 the H06 row-34 fill-right copies beyond column E dropped; nothing else changed)
  primary/       as_uploaded plus the first author's corrections of 2026-12-20 (FIXES and ADD below)
  sens_conditions/ primary plus the two extend conditions that the main-study convention
                 (D22, D61: a note attached to an extend also yields an Extend condition row) implies
Only columns A-C are used by the scorer; Details (column D) is copied for the record only.
"""
import openpyxl, os, re, sys, glob

FIXES = {
    # (diagram, row): (new row, reason)
    ("H12", 45): (("Directed association", "Project Manager", "appoint the Project Manager",
                   "Arrow points to the actor (as uploaded: B = appoint the Project Manager, C = Project Manager)"),
                  "Column order swapped to actor | use case, the convention of the 78 consensus sheets and of the scorer; arrow direction kept in Details"),
    ("H15", 21): (None, "the first author 2026-12-20: typo row; correct sequence is 'Extend condition None' then 'Actor generalization NURSE → USER', so the row is deleted"),
}
ADD = {  # rows added (the first author 2026-12-20)
    "H08": [("System boundary", "No", None, "Added 2026-12-20: the first author confirmed H08 has no system boundary (outer rectangle encloses the actor)")],
}
SENS_ADD = {
    "H02": [("Extend condition", "If grain is out of spec", "Plan production → Replan production",
             "Sensitivity only: note attached to the extend (both annotators: 'also coded as condition')")],
    "H06": [("Extend condition", "{Member Type=Gold Member}", "Handle Gold Memberships → Renew Loan",
             "Sensitivity only: 'Cond.:' line of the note attached to the extend (D61 convention)")],
}


def read(f):
    ws = openpyxl.load_workbook(f)["Reconciled"]
    out = []
    for i, r in enumerate(ws.iter_rows(min_row=2, max_col=4, values_only=True), 2):
        if r[0]:
            out.append((i, tuple(r)))
    return out


def write(rows, path):
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Ground truth"
    ws.append(["Element", "Name / Base / Parent / Actor", "Related element", "Details"])
    for r in rows:
        ws.append(list(r))
    wb.save(path)


def main(src, root):
    for sub in ("as_uploaded", "primary", "sens_conditions"):
        os.makedirs(os.path.join(root, sub), exist_ok=True)
    for f in sorted(glob.glob(os.path.join(src, "*.xlsx"))):
        did = re.search(r"(H\d\d)", os.path.basename(f)).group(1)
        rows = read(f)
        write([r for _, r in rows], os.path.join(root, "as_uploaded", did + ".xlsx"))
        prim = []
        for i, r in rows:
            if (did, i) in FIXES:
                new = FIXES[(did, i)][0]; print("fix", did, i, "->", new and new[:3])
                if new: prim.append(new)
            else:
                prim.append(r)
        prim = ADD.get(did, []) + prim
        write(prim, os.path.join(root, "primary", did + ".xlsx"))
        sens = list(prim)
        if did in SENS_ADD:
            sens = [r for r in sens if not (r[0] == "Extend condition" and r[1] == "None")] + SENS_ADD[did]
        write(sens, os.path.join(root, "sens_conditions", did + ".xlsx"))


if __name__ == "__main__":
    main(*sys.argv[1:3])
