#!/usr/bin/env python3
"""UML 2.5.1 XMI export and round-trip check for the UC diagram transcription study.

Converts the frozen transcription format (prompt v1.0 JSON, or a ground-truth sheet in the
annotation layout) into a UML 2.5.1 model serialised as XMI, parses the XMI back into the
same JSON format, and compares the result with the input using the study's own scorer
(ucd_tools.reply_to_rows + keyset, strict mode). No API calls are made.

  sheet2json GT_DIR OUT_DIR                  ground-truth sheets -> structured JSON (+ issues)
  toxmi      IN.json OUT.xmi [omg|eclipse]   one transcription -> XMI
  fromxmi    IN.xmi OUT.json                 XMI -> transcription JSON
  validate   IN.xmi                          referential and metamodel checks
  roundtrip  GT_DIR BATCH_OUT OUT_DIR        full experiment: GT sheets and all model replies

Run with: python3 -I ucd_xmi.py ...   (needs openpyxl; ucd_tools.py is loaded from ../../tools)

Mapping (transcription type -> UML 2.5.1 metaclass)
  system boundary        uml:Component named after the label (no name when unlabelled)
  actor                  uml:Actor
  use case               uml:UseCase (isAbstract for abstract use cases)
  extension point        uml:ExtensionPoint owned by the base use case
  include                uml:Include owned by the base use case (addition = included)
  extend                 uml:Extend owned by the extending use case (extendedCase = base,
                         extensionLocation = extension points, condition = uml:Constraint
                         with a uml:OpaqueExpression holding the text verbatim)
  UC / actor generaliz.  uml:Generalization owned by the child (general = parent)
  association            binary uml:Association with two owned ends typed by the actor and
                         the use case; arrowheads -> navigableOwnedEnd; multiplicities ->
                         lowerValue / upperValue
  note                   uml:Comment (body = text, annotatedElement = attached element)
  other dependency       uml:Dependency (client = from, supplier = to, name = label)
  other relationship     uml:Dependency marked kind=other_relationship (no UML counterpart)
  other (hyperlink)      uml:Comment marked kind=other (no UML counterpart)
Markings that UML has no place for go in xmi:Extension (OMG) or eAnnotations (Eclipse) with
extender/source "ucd-transcription"; a UML tool ignores them.
"""
import collections, csv, glob, json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "tools")))
from ucd_tools import TYPES, ARROW, reply_to_rows, keyset, load_gt  # noqa: E402

EXT = "ucd-transcription"
FLAVOURS = {
    "omg": dict(xmi="http://www.omg.org/spec/XMI/20131001", uml="http://www.omg.org/spec/UML/20161101"),
    "eclipse": dict(xmi="http://www.omg.org/XMI", uml="http://www.eclipse.org/uml2/5.0.0/UML"),
}
KEYS = ["system_boundaries", "actors", "use_cases", "includes", "extends", "use_case_generalizations",
        "actor_generalizations", "associations", "notes", "other_relationships", "other_dependencies", "other"]


def _s(x):
    return "" if x is None else str(x).strip()


def empty_reply():
    return {k: [] for k in KEYS}


# ====================================================================== ground-truth sheet -> JSON
Q = r"[“\"«]([^”\"»]*)[”\"»]"


def _split(rel):
    p = _s(rel).split(ARROW.strip())
    return (p[0].strip(), ARROW.strip().join(p[1:]).strip()) if len(p) >= 2 else (_s(rel), "")


def _mults(det, actor, uc):
    """Multiplicities from free-text Details, e.g. 'Multiplicity 1 at the Customer end and 0..1 at the use case end'."""
    ma = mu = None
    for m in re.finditer(r"(?:[Mm]ultiplicity\s+)?[“\"]?([0-9][0-9.]*(?:\.\.(?:[0-9]+|\*))?|\*)[”\"]?\s+at the (.+?) end", det):
        val, end = m.group(1), m.group(2).strip()
        if end.casefold() in ("actor", actor.casefold()):
            ma = val
        elif end.casefold() in ("use case", uc.casefold()):
            mu = val
    return ma, mu


def sheet_to_reply(rows):
    """Consensus sheet rows -> (reply dict in the prompt v1.0 format, list of issues).
    Fields the sheet keeps only in the free-text Details column (boundary label, arrow direction,
    multiplicities, which extend uses an extension point) are parsed with fixed patterns; every
    row whose Details could not be parsed is listed as an issue."""
    d, issues = empty_reply(), []
    ucs, abstract, eps, ep_use, conds = {}, [], [], {}, {}
    for t, b, c, det in rows:
        b, c, det = _s(b), _s(c), _s(det)
        if t != "System boundary" and b.casefold() == "none":
            continue
        if t == "System boundary":
            if b.casefold() == "yes":
                m = re.match(r"(?:Named|Labelled|Labeled|Titled)\s+" + Q, det)
                if not m and not det.startswith("Unnamed"):
                    issues.append(f"boundary label not parsed from Details: {det!r}")
                d["system_boundaries"].append({"label": m.group(1) if m else None, "details": None})
        elif t == "Actor":
            d["actors"].append({"name": b, "details": None})
        elif t == "Use case":
            u = {"name": b, "abstract": False, "extension_points": [], "details": None}
            d["use_cases"].append(u); ucs.setdefault(b, u)
        elif t == "Abstract use case":
            abstract.append(b)
        elif t == "Include":
            x, y = _split(b); d["includes"].append({"base": x, "included": y, "details": None})
        elif t == "Extend":
            x, y = _split(b)
            d["extends"].append({"extending": x, "base": y, "extension_points": [], "condition": None, "details": None})
        elif t == "Extension point":
            eps.append((b, c))
            m = re.match(r"Used by (.+)$", det)
            if m:
                ep_use.setdefault(_split(m.group(1).strip()), []).append(b)
        elif t == "Extend condition":
            conds[c] = b
        elif t in ("UC generalization", "Actor generalization"):
            x, y = _split(b)
            d["use_case_generalizations" if t[0] == "U" else "actor_generalizations"].append(
                {"child": x, "parent": y, "details": None})
        elif t in ("Bidirectional association", "Directed association"):
            pts = None
            if t == "Directed association":
                m = re.search(r"[Aa]rrow points to the (use case|actor)", det)
                if m:
                    pts = m.group(1).replace(" ", "_")
                else:
                    issues.append(f"direction not parsed for {b} - {c}: {det!r}")
            elif re.search(r"[Aa]rrowheads at both ends", det):
                pts = "both"
            ma, mu = _mults(det, b, c)
            if re.search(r"[Mm]ultiplicit|\d", det) and not (ma or mu) and "no multiplicity" not in det.casefold():
                issues.append(f"multiplicity not parsed for {b} - {c}: {det!r}")
            lab = re.search(r"[Ll]abelled\s+" + Q, det)
            d["associations"].append({"actor": b, "use_case": c, "arrow_points_to": pts,
                                      "multiplicity_at_actor": ma, "multiplicity_at_use_case": mu,
                                      "label": lab.group(1) if lab else None, "details": None})
        elif t == "Note":
            att = None if (not c or c.startswith("Not attached")) else c
            d["notes"].append({"text": b, "attached_to": att, "details": None})
        elif t == "Other relationship":
            x, y = _split(b); d["other_relationships"].append({"from": x, "to": y, "details": None})
        elif t == "Other dependency":
            x, y = _split(b)
            m = re.search(r"[Ll]abell?ed\s+(«[^»]*»|<<[^>]*>>|" + Q + ")", det)
            d["other_dependencies"].append({"from": x, "to": y, "label": m.group(1) if m else None, "details": None})
        elif t == "Other":
            d["other"].append({"description": b, "attached_to": None if c.startswith("Not attached") else c})
    for n in abstract:
        if n in ucs:
            ucs[n]["abstract"] = True
        else:
            issues.append(f"abstract use case {n!r} is not listed as a use case")
            d["use_cases"].append({"name": n, "abstract": True, "extension_points": [], "details": None})
    for e, base in eps:
        if base in ucs:
            ucs[base]["extension_points"].append(e)
        else:
            issues.append(f"extension point {e!r}: base {base!r} is not a listed use case")
    for x in d["extends"]:
        key = (x["extending"], x["base"])
        x["extension_points"] = ep_use.get(key, [])
        rel = x["extending"] + ARROW + x["base"]
        if rel in conds:
            x["condition"] = conds.pop(rel)
    for rel, cnd in conds.items():
        issues.append(f"condition {cnd!r}: extend {rel!r} not found")
    return d, issues


# ====================================================================== JSON -> XMI
class Builder:
    def __init__(self, did, flavour):
        self.ns = FLAVOURS[flavour]; self.fl = flavour; self.did = did
        self.n = collections.Counter(); self.issues = []
        ET.register_namespace("xmi", self.ns["xmi"]); ET.register_namespace("uml", self.ns["uml"])

    def q(self, p, tag):
        return f"{{{self.ns[p]}}}{tag}"

    def id(self, kind):
        self.n[kind] += 1
        return f"{self.did}_{kind}{self.n[kind]}"

    def el(self, parent, tag, xtype, kind, **attrs):
        e = ET.SubElement(parent, tag, {self.q("xmi", "type"): "uml:" + xtype, self.q("xmi", "id"): self.id(kind)})
        for k, v in attrs.items():
            if v is not None:
                e.set(k, v)
        return e

    def mark(self, e, **kv):
        """Non-UML marking: xmi:Extension (OMG) or eAnnotations (Eclipse)."""
        if self.fl == "omg":
            x = ET.SubElement(e, self.q("xmi", "Extension"), {"extender": EXT})
            ET.SubElement(x, "ucd", {k: str(v) for k, v in kv.items()})
        else:
            a = ET.SubElement(e, "eAnnotations", {self.q("xmi", "id"): self.id("ann"), "source": EXT})
            for k, v in kv.items():
                ET.SubElement(a, "details", {self.q("xmi", "id"): self.id("det"), "key": k, "value": str(v)})


def _mult(s):
    """'1', '0..1', '1..*', '*' -> (lower, upper) or None if the text is not a UML multiplicity."""
    s = _s(s)
    if s == "*":
        return "0", "*"
    m = re.fullmatch(r"(\d+)(?:\.\.(\d+|\*))?", s)
    return (m.group(1), m.group(2) or m.group(1)) if m else None


def reply_to_xmi(d, did="D00", flavour="omg"):
    """Return (xml string, stats dict). Names are resolved to elements; a name used in a
    relationship but not declared as an actor/use case becomes an element marked implicit."""
    B = Builder(did, flavour); q = B.q
    st = collections.Counter()
    model_attrs = {q("xmi", "id"): did, "name": did}
    if flavour == "omg":
        root = ET.Element(q("xmi", "XMI"))
        model = ET.SubElement(root, q("uml", "Model"), {q("xmi", "type"): "uml:Model", **model_attrs})
    else:
        root = model = ET.Element(q("uml", "Model"), {q("xmi", "version"): "20131001", **model_attrs})
    g = lambda k: d.get(k) or []
    actors, ucs, any_ = collections.defaultdict(list), collections.defaultdict(list), {}

    for b in g("system_boundaries"):
        B.el(model, "packagedElement", "Component", "S", name=_s(b.get("label")) or None)
        if not _s(b.get("label")):
            st["unnamed boundary"] += 1
    for a in g("actors"):
        n = _s(a.get("name")); e = B.el(model, "packagedElement", "Actor", "A", name=n)
        actors[n].append(e)
        if not n:
            st["unnamed actor (violates Actor::must_have_name)"] += 1
    for u in g("use_cases"):
        n = _s(u.get("name"))
        e = B.el(model, "packagedElement", "UseCase", "U", name=n, isAbstract="true" if u.get("abstract") else None)
        ucs[n].append(e)
        if not n:
            st["unnamed use case (violates UseCase::must_have_name)"] += 1
        for x in u.get("extension_points") or []:
            B.el(e, "extensionPoint", "ExtensionPoint", "EP", name=_s(x))
    for pool in (actors, ucs):
        for n, es in pool.items():
            if len(es) > 1:
                st["duplicate name (references ambiguous)"] += len(es) - 1

    def get(name, pref):
        """Resolve a name; pref is 'A' or 'U'. Creates a marked implicit element if missing."""
        name = _s(name)
        first, second = (actors, ucs) if pref == "A" else (ucs, actors)
        if first.get(name):
            return first[name][0]
        if second.get(name):
            st["reference resolved to the other kind"] += 1
            return second[name][0]
        st["dangling reference (implicit element created)"] += 1
        xt = "Actor" if pref == "A" else "UseCase"
        e = B.el(model, "packagedElement", xt, pref, name=name)
        B.mark(e, kind="implicit")
        first[name].append(e)
        return e

    for x in g("includes"):
        base, inc = get(x.get("base"), "U"), get(x.get("included"), "U")
        B.el(base, "include", "Include", "I", addition=inc.get(q("xmi", "id")))
    for x in g("extends"):
        ext, base = get(x.get("extending"), "U"), get(x.get("base"), "U")
        locs = []
        for p in x.get("extension_points") or []:
            p = _s(p)
            hit = next((e for e in base.findall("extensionPoint") if e.get("name") == p and p), None)
            if hit is None:  # named on the arrow only: the metamodel needs it owned by the base
                hit = B.el(base, "extensionPoint", "ExtensionPoint", "EP", name=p)
                B.mark(hit, kind="from_extend")
                st["extension point added to base"] += 1
            locs.append(hit.get(q("xmi", "id")))
        if not locs:  # UML 2.5.1 requires extensionLocation [1..*] and ExtensionPoint::must_have_name:
            # add a deterministically named, marked point (name not drawn in the diagram)
            hit = B.el(base, "extensionPoint", "ExtensionPoint", "EP",
                       name="Extension by " + (_s(x.get("extending")) or "unnamed use case"))
            B.mark(hit, kind="synthesized")
            locs.append(hit.get(q("xmi", "id")))
            st["extend without extension point (named point synthesized)"] += 1
        e = B.el(ext, "extend", "Extend", "X", extendedCase=base.get(q("xmi", "id")),
                 extensionLocation=" ".join(locs))
        if _s(x.get("condition")):
            c = B.el(e, "condition", "Constraint", "C")
            ET.SubElement(B.el(c, "specification", "OpaqueExpression", "O"), "body").text = _s(x.get("condition"))
        any_[_s(x.get("extending")) + ARROW + _s(x.get("base"))] = e
    for k, pref in (("use_case_generalizations", "U"), ("actor_generalizations", "A")):
        for x in g(k):
            ch, pa = get(x.get("child"), pref), get(x.get("parent"), pref)
            B.el(ch, "generalization", "Generalization", "G", general=pa.get(q("xmi", "id")))
    for x in g("associations"):
        a, u = get(x.get("actor"), "A"), get(x.get("use_case"), "U")
        if a.get(q("xmi", "type")) != "uml:Actor" or u.get(q("xmi", "type")) != "uml:UseCase":
            st["association not actor-to-use-case"] += 1
        asc = B.el(model, "packagedElement", "Association", "AS", name=_s(x.get("label")) or None)
        ends = []
        for who, mkey in ((a, "multiplicity_at_actor"), (u, "multiplicity_at_use_case")):
            p = B.el(asc, "ownedEnd", "Property", "P", type=who.get(q("xmi", "id")),
                     association=asc.get(q("xmi", "id")))
            mv = _s(x.get(mkey))
            if mv:
                lu = _mult(mv)
                if lu:
                    B.el(p, "lowerValue", "LiteralInteger", "L", value=lu[0])
                    B.el(p, "upperValue", "LiteralUnlimitedNatural", "H", value=lu[1])
                else:
                    B.mark(p, multiplicity_text=mv)
                    st["multiplicity text not a UML multiplicity"] += 1
            ends.append(p.get(q("xmi", "id")))
        asc.set("memberEnd", " ".join(ends))
        pts = _s(x.get("arrow_points_to"))
        # the end typed by the element the arrow points to is navigable
        nav = {"use_case": [ends[1]], "actor": [ends[0]], "both": ends}.get(pts, [])
        if nav:
            asc.set("navigableOwnedEnd", " ".join(nav))
        any_[_s(x.get("actor")) + " - " + _s(x.get("use_case"))] = asc
    for k in ("other_dependencies", "other_relationships"):
        for x in g(k):
            f, t = get(x.get("from"), "U"), get(x.get("to"), "U")
            e = B.el(model, "packagedElement", "Dependency", "DP", name=_s(x.get("label")) or None,
                     client=f.get(q("xmi", "id")), supplier=t.get(q("xmi", "id")))
            if k == "other_relationships":
                B.mark(e, kind="other_relationship")
    for k, txt in (("notes", "text"), ("other", "description")):
        for x in g(k):
            c = B.el(model, "ownedComment", "Comment", "N")
            ET.SubElement(c, "body").text = _s(x.get(txt))
            att = _s(x.get("attached_to"))
            if k == "other":
                B.mark(c, kind="other", **({"attached_to": att} if att else {}))
            if att and k == "notes":
                tgt = resolve_attachment(att, actors, ucs, any_)
                if tgt is not None:
                    c.set("annotatedElement", tgt.get(q("xmi", "id")))
                    st["note attachment resolved"] += 1
                else:
                    B.mark(c, attached_to=att)
                    st["note attachment unresolved (kept as marking)"] += 1
    ET.indent(root)
    return ET.tostring(root, encoding="unicode", xml_declaration=True), dict(st)


def resolve_attachment(att, actors, ucs, rels):
    a = _s(att)
    cands = [a, re.sub(r"\s*\((?:actor|use case)\)$", "", a), re.sub(r"^(?:the )?(?:actor|use case)\s+", "", a, flags=re.I)]
    for c in cands:
        for pool in (ucs, actors):
            if pool.get(c):
                return pool[c][0]
        if c in rels:
            return rels[c]
    m = re.match(r"(?:Extend|Include) relationship \((.+)\)$", a)
    if m and _s(m.group(1)) in rels:
        return rels[_s(m.group(1))]
    return None


# ====================================================================== XMI -> JSON
def xmi_to_reply(xml):
    root = ET.fromstring(xml)
    nsx = next(v["xmi"] for v in FLAVOURS.values() if root.tag.startswith("{" + v["xmi"]) or root.tag.startswith("{" + v["uml"]))
    X = lambda t: f"{{{nsx}}}{t}"
    ids = {e.get(X("id")): e for e in root.iter() if e.get(X("id"))}
    typ = lambda e: (e.get(X("type")) or "").split(":")[-1]

    def marks(e):
        m = {}
        for x in e.findall(X("Extension")):
            for u in x:
                m.update(u.attrib)
        for a in e.findall("eAnnotations"):
            if a.get("source") == EXT:
                m.update({dd.get("key"): dd.get("value") for dd in a.findall("details")})
        return m

    name = lambda e: e.get("name") or ""
    ref = lambda e, k: ids[e.get(k)]
    d = empty_reply()
    pk = list(root.iter("packagedElement"))
    for e in pk:
        t, m = typ(e), marks(e)
        if t == "Component":
            d["system_boundaries"].append({"label": e.get("name"), "details": None})
        elif t == "Actor" and m.get("kind") != "implicit":
            d["actors"].append({"name": name(e), "details": None})
        elif t == "UseCase" and m.get("kind") != "implicit":
            d["use_cases"].append({"name": name(e), "abstract": e.get("isAbstract") == "true",
                                   "extension_points": [name(p) for p in e.findall("extensionPoint")
                                                        if marks(p).get("kind") not in ("from_extend", "synthesized")],
                                   "details": None})
    for e in pk:
        for i in e.findall("include"):
            d["includes"].append({"base": name(e), "included": name(ref(i, "addition")), "details": None})
        for x in e.findall("extend"):
            cond = x.find("condition/specification/body")
            d["extends"].append({"extending": name(e), "base": name(ref(x, "extendedCase")),
                                 "extension_points": [name(ids[i]) for i in (x.get("extensionLocation") or "").split()
                                                      if marks(ids[i]).get("kind") != "synthesized"],
                                 "condition": cond.text if cond is not None else None, "details": None})
        for gz in e.findall("generalization"):
            k = "actor_generalizations" if typ(e) == "Actor" else "use_case_generalizations"
            d[k].append({"child": name(e), "parent": name(ref(gz, "general")), "details": None})
    for e in pk:
        t, m = typ(e), marks(e)
        if t == "Association":
            ends = [ids[i] for i in e.get("memberEnd").split()]
            nav = set((e.get("navigableOwnedEnd") or "").split())
            ni = [i for i, p in enumerate(ends) if p.get(X("id")) in nav]
            pts = {(): None, (0,): "actor", (1,): "use_case", (0, 1): "both"}[tuple(ni)]

            def mult(p):
                mm = marks(p)
                if "multiplicity_text" in mm:
                    return mm["multiplicity_text"]
                lo, hi = p.find("lowerValue"), p.find("upperValue")
                if lo is None:
                    return None
                lo, hi = lo.get("value"), hi.get("value")
                return "*" if (lo, hi) == ("0", "*") else lo if lo == hi else f"{lo}..{hi}"
            d["associations"].append({"actor": name(ref(ends[0], "type")), "use_case": name(ref(ends[1], "type")),
                                      "arrow_points_to": pts, "multiplicity_at_actor": mult(ends[0]),
                                      "multiplicity_at_use_case": mult(ends[1]), "label": e.get("name"),
                                      "details": None})
        elif t == "Dependency":
            f, to = name(ref(e, "client")), name(ref(e, "supplier"))
            if m.get("kind") == "other_relationship":
                d["other_relationships"].append({"from": f, "to": to, "details": None})
            else:
                d["other_dependencies"].append({"from": f, "to": to, "label": e.get("name"), "details": None})
    for c in root.iter("ownedComment"):
        m, body = marks(c), (c.findtext("body") or "")
        if m.get("kind") == "other":
            d["other"].append({"description": body, "attached_to": m.get("attached_to")})
            continue
        att = m.get("attached_to")
        if c.get("annotatedElement"):
            tg = ids[c.get("annotatedElement").split()[0]]
            if typ(tg) == "Extend":
                owner = next(p for p in pk if tg in list(p))
                att = name(owner) + ARROW + name(ref(tg, "extendedCase"))
            elif typ(tg) == "Association":
                en = [ids[i] for i in tg.get("memberEnd").split()]
                att = name(ref(en[0], "type")) + " - " + name(ref(en[1], "type"))
            else:
                att = name(tg)
        d["notes"].append({"text": body, "attached_to": att, "details": None})
    return d


def strip_markings(xml):
    """Drop the non-UML markings, as a UML tool that ignores xmi:Extension / eAnnotations would."""
    root = ET.fromstring(xml)
    for p in list(root.iter()):
        for c in list(p):
            if c.tag.endswith("}Extension") or c.tag == "eAnnotations":
                p.remove(c)
    return ET.tostring(root, encoding="unicode")


# ====================================================================== validation
def validate(xml):
    """Return a list of problems: unresolved idrefs and UML metamodel constraint checks."""
    root = ET.fromstring(xml)
    nsx = next(v["xmi"] for v in FLAVOURS.values() if root.tag.startswith("{" + v["xmi"]) or root.tag.startswith("{" + v["uml"]))
    X = lambda t: f"{{{nsx}}}{t}"
    ids = {}
    probs = []
    for e in root.iter():
        i = e.get(X("id"))
        if i:
            if i in ids:
                probs.append(f"duplicate xmi:id {i}")
            ids[i] = e
    typ = lambda e: (e.get(X("type")) or "").split(":")[-1]
    for e in root.iter():
        for k in ("type", "general", "addition", "extendedCase", "extensionLocation", "memberEnd",
                  "navigableOwnedEnd", "client", "supplier", "annotatedElement", "association"):
            for r in (e.get(k) or "").split():
                if r not in ids:
                    probs.append(f"{e.get(X('id'))}: {k} -> unknown id {r}")
    for e in root.iter():
        t = typ(e)
        if t in ("Actor", "UseCase", "ExtensionPoint") and not e.get("name"):
            probs.append(f"{e.get(X('id'))}: {t} without a name (must_have_name)")
        if t == "Include" and typ(ids.get(e.get("addition"), e)) != "UseCase":
            probs.append(f"{e.get(X('id'))}: include addition is not a UseCase")
        if t == "Extend":
            base = ids.get(e.get("extendedCase"))
            if base is None or typ(base) != "UseCase":
                probs.append(f"{e.get(X('id'))}: extendedCase is not a UseCase")
            for r in (e.get("extensionLocation") or "").split():
                if ids.get(r) is not None and ids[r] not in list(base):
                    probs.append(f"{e.get(X('id'))}: extension location not owned by the extended case")
            if not e.get("extensionLocation"):
                probs.append(f"{e.get(X('id'))}: extend has no extensionLocation (UML multiplicity 1..*)")
        if t == "Association":
            ends = (e.get("memberEnd") or "").split()
            if len(ends) != 2:
                probs.append(f"{e.get(X('id'))}: association is not binary")
    for p in root.iter("packagedElement"):
        for gz in p.findall("generalization"):
            if typ(ids.get(gz.get("general"), p)) != typ(p):
                probs.append(f"{gz.get(X('id'))}: generalization between different metaclasses")
    return probs


# ====================================================================== round-trip experiment
def compare(rows_a, rows_b):
    """Per type: (n in a, n matched exactly in b, n extra in b) using the strict study keys."""
    ka, kb = keyset(rows_a, False, "gt"), keyset(rows_b, False, "gt")
    out = {}
    for t in TYPES:
        a, b = [x for x in ka[t] if x != ("no",)], [x for x in kb[t] if x != ("no",)]
        cb = collections.Counter(b); hit = 0
        for x in a:
            if cb[x] > 0:
                cb[x] -= 1; hit += 1
        out[t] = (len(a), hit, sum(cb.values()))
    return out


def fields(d):
    """Unscored fields compared on round trip."""
    out = collections.Counter()
    for b in d.get("system_boundaries") or []:
        out[("boundary label", _s(b.get("label")))] += 1
    for x in d.get("associations") or []:
        k = (_s(x.get("actor")), _s(x.get("use_case")))
        mm = lambda v: _mult(v) or _s(v)  # compared as UML values: "*" and "0..*" are the same
        out[("assoc multiplicity", k, mm(x.get("multiplicity_at_actor")), mm(x.get("multiplicity_at_use_case")))] += 1
    for x in d.get("extends") or []:
        out[("extend ext points", _s(x.get("extending")), _s(x.get("base")), tuple(map(_s, x.get("extension_points") or [])))] += 1
    for x in d.get("other_dependencies") or []:
        out[("dependency label", _s(x.get("from")), _s(x.get("to")), _s(x.get("label")))] += 1
    return out


def roundtrip_one(d, did, xdir):
    xml, st = reply_to_xmi(d, did, "omg")
    xml_e, _ = reply_to_xmi(d, did, "eclipse")
    back, back_e = xmi_to_reply(xml), xmi_to_reply(xml_e)
    if xdir:
        os.makedirs(xdir, exist_ok=True)
        open(os.path.join(xdir, did + ".xmi"), "w", encoding="utf-8").write(xml)
        open(os.path.join(xdir, did + ".uml"), "w", encoding="utf-8").write(xml_e)
    cmp_ = compare(reply_to_rows(d), reply_to_rows(back))
    cmp_u = compare(reply_to_rows(d), reply_to_rows(xmi_to_reply(strip_markings(xml))))
    assert back == back_e, f"{did}: OMG and Eclipse flavours parse back differently"
    fa, fb = fields(d), fields(back)
    flost = {k[0]: 0 for k in fa}
    for k, v in fa.items():
        flost[k[0]] += max(0, v - fb.get(k, 0))
    ftot = collections.Counter()
    for k, v in fa.items():
        ftot[k[0]] += v
    return cmp_, cmp_u, st, validate(xml), validate(xml_e), ftot, flost


def roundtrip(gt_dir, bo, out):
    os.makedirs(out, exist_ok=True)
    gt = load_gt(gt_dir)
    summary, issues_all, viol = [], [], collections.Counter()
    sources = [("ground truth", None, None)] + [(m, m, r) for m in ("claude", "openai", "gemini") for r in (1, 2, 3)]
    per_diag = []
    for src, m, r in sources:
        tot = {t: [0, 0, 0] for t in TYPES}; totu = {t: [0, 0, 0] for t in TYPES}; stt = collections.Counter(); ft = collections.Counter(); fl = collections.Counter()
        nfiles = nvalid = nprob = 0; stage_a = {t: [0, 0, 0] for t in TYPES}
        for did in sorted(gt):
            if m is None:
                d, iss = sheet_to_reply(gt[did])
                issues_all += [f"{did}: {i}" for i in iss]
                os.makedirs(os.path.join(out, "gt_json"), exist_ok=True)
                json.dump(d, open(os.path.join(out, "gt_json", did + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                for t, v in compare(gt[did], reply_to_rows(d)).items():
                    for i in range(3):
                        stage_a[t][i] += v[i]
                xdir = os.path.join(out, "xmi", "ground_truth")
            else:
                f = os.path.join(bo, m, f"run{r}", did + ".json")
                try:
                    d = json.load(open(f, encoding="utf-8"))
                except Exception:
                    continue
                xdir = os.path.join(out, "xmi", m, f"run{r}") if r == 1 else None
            nfiles += 1
            cmp_, cmp_u, st, pv, pve, ftot, flost = roundtrip_one(d, did, xdir)
            for t, v in cmp_.items():
                for i in range(3):
                    tot[t][i] += v[i]; totu[t][i] += cmp_u[t][i]
            stt.update(st); ft.update(ftot); fl.update(flost)
            nvalid += not pv
            for p in pv:
                viol[(src, re.sub(r"^\S+: ", "", re.sub(r"D\d\d_\w+", "ID", p)))] += 1
            per_diag.append((src, r or "", did, sum(v[0] for v in cmp_.values()), sum(v[0] - v[1] for v in cmp_.values()),
                             sum(v[2] for v in cmp_.values()), st.get("dangling reference (implicit element created)", 0),
                             st.get("duplicate name (references ambiguous)", 0), len(pv)))
        summary.append(dict(source=src, run=r or "", files=nfiles, tot=tot, tot_uml_only=totu, st=stt, ft=ft, fl=fl, valid=nvalid, stage_a=stage_a if m is None else None))
    # ---- write tables
    with open(os.path.join(out, "roundtrip_per_diagram.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["source", "run", "diagram", "scored_items", "lost_on_roundtrip", "added_on_roundtrip",
                    "dangling_refs", "duplicate_names", "uml_check_problems"])
        w.writerows(per_diag)
    with open(os.path.join(out, "gt_sheet_parse_issues.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(issues_all) + "\n")
    with open(os.path.join(out, "uml_check_problems.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["source", "problem", "count"])
        for (s, p), n in sorted(viol.items()):
            w.writerow([s, p, n])
    json.dump([{**s, "tot": s["tot"], "st": dict(s["st"]), "ft": dict(s["ft"]), "fl": dict(s["fl"])} for s in summary],
              open(os.path.join(out, "roundtrip_summary.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps([{k: (dict(v) if isinstance(v, collections.Counter) else v) for k, v in s.items() if k != "stage_a"} for s in summary], indent=0)[:6000])
    return summary


if __name__ == "__main__":
    c, a = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if c == "sheet2json":
        gt = load_gt(a[0]); os.makedirs(a[1], exist_ok=True)
        for did, rows in sorted(gt.items()):
            d, iss = sheet_to_reply(rows)
            json.dump(d, open(os.path.join(a[1], did + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            for i in iss:
                print(did, i)
    elif c == "toxmi":
        d = json.load(open(a[0], encoding="utf-8"))
        did = os.path.splitext(os.path.basename(a[0]))[0]
        xml, st = reply_to_xmi(d, did, a[2] if len(a) > 2 else "omg")
        open(a[1], "w", encoding="utf-8").write(xml); print(st)
    elif c == "fromxmi":
        json.dump(xmi_to_reply(open(a[0], encoding="utf-8").read()), open(a[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    elif c == "validate":
        print("\n".join(validate(open(a[0], encoding="utf-8").read())) or "No problems.")
    elif c == "roundtrip":
        roundtrip(*a)
    else:
        print(__doc__)
