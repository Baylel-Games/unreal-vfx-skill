"""Digest of Niagara dumps (from the vfx job's "dump") into something a person can read.

  python -I niagara_digest.py <folder of dump .json files> [instances.json] > digest.txt

Prints, per system, one block per emitter: how it is rendered and with what material, how it
spawns, how long it lives, and the modules and inputs that are not boilerplate. Then totals across
all systems: which renderers, modules and materials are used how often.
"""
import collections
import glob
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
folder = sys.argv[1]
instances = json.load(open(sys.argv[2], encoding="utf-8")) if len(sys.argv) > 2 else {}
BASE = {k.split(".")[0]: (v.get("base") or v.get("parent") or "").split(".")[0].rsplit("/", 1)[-1] for k, v in instances.items()}

BORING_MODULES = {"EmitterState", "ParticleState", "SolveForcesAndVelocity"}
# inputs that are almost always at a default nobody chose
BORING_INPUTS = ("Random Seed", "Override Seed", "Fixed Random Seed", "Randomness Mode", "Loop Count", "Scalability", "Evaluation Type",
                 "Debug", "Write ", "Output ", "Coordinate Space", "Rotation Angle Type", "Life Cycle Mode", "Inactive Response",
                 "Kill Particles When Lifetime Has Elapsed", "Let Infinitely Lived Particles Die", "Delay First Loop Only",
                 "Recalculate Duration Each Loop", "Loop Count Limit", "Material Random", "Mesh Renderer Array", "Sprite UV Mode",
                 "Is SubUV", "Define SubUV", "Manual SubImage", "Renderer Type", "Mesh Renderer", "Sprite Renderer")


def num(x):
    return ("%.3g" % x) if isinstance(x, float) else str(x)


def brief(v):
    if not isinstance(v, dict):
        return str(v)
    kind = v.get("struct", {}).get("refPath", "").rsplit(".", 1)[-1]
    val = v.get("value", {})
    if kind.endswith("_Enum"):
        return val.get("displayName", "?")
    if kind.endswith("_Linked"):
        return "<" + val.get("linkedVariable", {}).get("name", "?") + ">"
    if kind.endswith("_DynamicInput"):
        return "fn:" + val.get("dynamicInputAsset", {}).get("refPath", "?").rsplit(".", 1)[-1]
    if kind.endswith("_DataInterface"):
        try:
            props = json.loads(val.get("propertyValues", "{}"))
        except ValueError:
            return "data"
        for key in ("Curve", "XCurve", "RedCurve"):
            if key in props:
                out = []
                names = [k for k in ("Curve", "XCurve", "YCurve", "ZCurve", "WCurve", "RedCurve", "GreenCurve", "BlueCurve", "AlphaCurve") if k in props]
                for n in names:
                    keys = props[n].get("keys", [])
                    out.append(n.replace("Curve", "") + "[" + " ".join("%s:%s" % (num(round(k.get("time", 0), 2)), num(round(k.get("value", 0), 2))) for k in keys[:8]) + "]")
                return "curve " + " ".join(out)
        return "data(%s)" % ",".join(list(props)[:3])
    if kind.endswith("_Unsupported") or not val:
        return ""
    if "value" in val and len(val) == 1:
        return num(val["value"])
    if set(val) <= set("xyzw"):
        return "(" + ", ".join(num(round(val[k], 3)) for k in "xyzw" if k in val) + ")"
    if set(val) <= set("rgba"):
        return "rgba(" + ", ".join(num(round(val[k], 2)) for k in "rgba" if k in val) + ")"
    return json.dumps(val)[:60]


KEEP_ENUMS = ("Shape Primitive", "Velocity Mode", "Lifetime Mode", "Scale Sprite Size Mode", "SubUV Animation Mode",
              "Loop Behavior", "Sprite Size Mode", "Decal Orientation Mode", "Scale Mode", "Orientation", "Mesh Scale Mode",
              "Ribbon", "Sample Mode", "Kill", "Noise Quality", "Alignment", "Facing", "Shape", "Distribution", "Falloff")
DROP_LINKS = ("Engine.", "Particles.Initial", "Particles.NormalizedAge", "Particles.Position", "Particles.Velocity", "Particles.Mass",
              "Transient.", "Emitter.LoopedAge", "Emitter.Age", "Particles.Age", "Particles.Lifetime", "Particles.SpriteSize",
              "Particles.Color", "Particles.Scale", "Emitter.NormalizedLoopAge", "Particles.RibbonWidth")
TRIVIAL = ("", "0", "1", "(0, 0, 0)", "(1, 1, 1)", "(0, 0, 0, 1)", "rgba(1, 1, 1, 1)", "(0, 0)", "(1, 1)", "(0, 0, 1)", "(1, 0, 0)", "(0, 1, 0)")


def kind_of(v):
    return v.get("struct", {}).get("refPath", "").rsplit(".", 1)[-1] if isinstance(v, dict) else ""


def brief_chain(node, depth=0):
    """A dynamic input with the inputs nested inside it, e.g. FloatFromCurve(curve [0:0 1:1])."""
    text = brief(node.get("value"))
    inner = []
    for child in node.get("inputs", []) or []:
        c = child.get("value", {})
        t = brief_chain(c, depth + 1) if depth < 3 else brief(c.get("value"))
        k = kind_of(c.get("value"))
        if t in TRIVIAL or k == "NiagaraBool" or (t.startswith("<") and t[1:-1].startswith(DROP_LINKS)):
            continue
        if k.endswith("_Enum") and not any(e in c.get("name", "") for e in KEEP_ENUMS):
            continue
        inner.append(t if c.get("name", "") in ("FloatCurve", "VectorCurve", "Curve", "ColorCurve") else "%s=%s" % (c.get("name", "?"), t))
    return text + ("(" + ", ".join(inner) + ")" if inner else "")


def show_input(module, inp):
    """Text for one module input, or None when it says nothing a person chose."""
    name, v = inp.get("name", ""), inp.get("value")
    if any(name.startswith(b) or b in name for b in BORING_INPUTS) or name.startswith("Module."):
        return None
    k = kind_of(v)
    if k == "NiagaraBool" and name not in ("UseLoopDelay", "Surface Only", "Pan Noise"):
        return None
    if k.endswith("_Enum") and not any(e in name for e in KEEP_ENUMS):
        return None
    text = brief_chain(inp["chain"]["value"]) if isinstance(inp.get("chain"), dict) and "value" in inp["chain"] else brief(v)
    if text.startswith("<") and text[1:-1].startswith(DROP_LINKS):
        return None
    if text in TRIVIAL and not (module.startswith(("SpawnBurst", "SpawnRate")) and name in ("Spawn Count", "SpawnRate", "Spawn Time")):
        return None
    if k == "NiagaraBool":
        text = "on" if text not in ("0", "") else "off"
        if text == "off":
            return None
    return "%s=%s" % (name, text)


def material_of(props):
    for key in ("Material", "OverrideMaterials", "RibbonMaterial"):
        v = props.get(key)
        s = json.dumps(v) if v else ""
        if "refPath" in s:
            path = s.split('"refPath": "')[1].split('"')[0].split(".")[0]
            if path and path != "None":
                name = path.rsplit("/", 1)[-1]
                return name, BASE.get(path, "")
    return "", ""


totals = collections.defaultdict(collections.Counter)
per_system = []
for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
    d = json.load(open(path, encoding="utf-8"))
    name = os.path.basename(path)[:-5]
    enabled = {e["emitterName"]: e.get("bEnabled", True) for e in d.get("summary", {}).get("emitters", [])}
    users = [u["name"] for u in d.get("user", {}).get("userVariables", [])]
    print("=" * 110)
    print("%s   emitters: %d   user parameters: %s" % (name, len(d["emitters"]), ", ".join(users) or "none"))
    per_system.append(len(d["emitters"]))
    for ename, e in d["emitters"].items():
        props = e.get("properties", {})
        totals["sim"][props.get("SimTarget", "?")] += 1
        totals["space"]["local" if props.get("bLocalSpace") else "world"] += 1
        if not enabled.get(ename, True):
            totals["state"]["disabled"] += 1
        rdesc = []
        for r in e.get("renderers", []):
            cls = r["class"].rsplit(".", 1)[-1].replace("Niagara", "").replace("RendererProperties", "")
            p = r.get("properties", {})
            mat, base = material_of(p)
            totals["renderer"][cls] += 1
            if mat:
                totals["material base"][base or mat] += 1
            bits = [cls, mat + (" (" + base + ")" if base else "")]
            for key in ("Alignment", "FacingMode", "SortOrderHint", "SourceMode"):
                if key in p and str(p[key]) not in ("Automatic", "Default", "0", "Unaligned", "FaceCamera", "Particles"):
                    bits.append("%s=%s" % (key, p[key]))
            sub = p.get("SubImageSize")
            if isinstance(sub, dict) and (sub.get("x", 1) != 1 or sub.get("y", 1) != 1):
                bits.append("SubImage %gx%g" % (sub.get("x", 1), sub.get("y", 1)))
            if cls == "Mesh":
                meshes = [m.get("mesh", {}).get("refPath", "").rsplit(".", 1)[-1] for m in p.get("Meshes", [])]
                bits.append("mesh " + ",".join(meshes))
                for m in meshes:
                    totals["mesh"][m] += 1
            if cls == "Ribbon":
                for key in ("FacingMode", "UV0Settings", "Shape", "TessellationMode"):
                    if key in p and not isinstance(p[key], dict):
                        bits.append("%s=%s" % (key, p[key]))
            rdesc.append(" ".join(b for b in bits if b))
        print("\n  [%s]%s  %s, %s space" % (ename, "" if enabled.get(ename, True) else " (DISABLED)",
                                           props.get("SimTarget", "?").replace("ComputeSim", "").replace("Sim", ""),
                                           "local" if props.get("bLocalSpace") else "world"))
        for r in rdesc:
            print("    render: " + r)
        values = {m["moduleName"]: m["inputs"] for m in e.get("values", [])}
        for script, mods in e.get("stacks", {}).items():
            stage = script.replace("Script", "").replace("Emitter", "emitter ").replace("Particle", "particle ").lower()
            for mod in mods:
                mname = mod if isinstance(mod, str) else mod.get("moduleName", "?")
                totals["module"]["SetVariables" if mname.startswith("SetVariables_") else mname.rstrip("0123456789")] += 1
                shown = [t for t in (show_input(mname, inp) for inp in values.get(mname, [])) if t]
                if mname in BORING_MODULES:
                    shown = [s for s in shown if s.split("=")[0] in ("Loop Behavior", "Loop Duration", "Loop Delay", "UseLoopDelay")]
                    if not shown:
                        continue
                mshort = mname if not mname.startswith("SetVariables_") else "SetVariables"
                print("    %-15s %-26s %s" % (stage, mshort, "; ".join(shown)[:520]))

print("\n" + "#" * 110)
print("TOTALS over %d systems, %d emitters (%.1f per system, %d to %d)" % (
    len(per_system), sum(per_system), sum(per_system) / max(1, len(per_system)), min(per_system or [0]), max(per_system or [0])))
for key in ("renderer", "sim", "space", "state", "material base", "mesh", "module"):
    print("\n%s:" % key)
    for k, n in totals[key].most_common(60):
        print("  %4d  %s" % (n, k))
