"""Numbers across a folder of Niagara dumps: how layers are built, counted and timed.

  python -I niagara_stats.py <folder of dump .json files> [instances.json]
"""
import collections
import glob
import json
import os
import statistics
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
folder = sys.argv[1]
instances = json.load(open(sys.argv[2], encoding="utf-8")) if len(sys.argv) > 2 else {}
BASE = {k.split(".")[0]: (v.get("base") or v.get("parent") or "").split(".")[0].rsplit("/", 1)[-1] for k, v in instances.items()}


def kind(v):
    return v.get("struct", {}).get("refPath", "").rsplit(".", 1)[-1] if isinstance(v, dict) else ""


def number(inp):
    """A plain number from an input, the mean of a random range, or None."""
    v = inp.get("value")
    k = kind(v)
    if k in ("NiagaraFloat", "NiagaraInt32"):
        return float(v["value"]["value"])
    chain = inp.get("chain", {}).get("value", {})
    fn = chain.get("value", {}).get("value", {}).get("dynamicInputAsset", {}).get("refPath", "")
    kids = {c["value"]["name"]: c["value"] for c in chain.get("inputs", []) or []}
    if "RandomRange" in fn and "Minimum" in kids and "Maximum" in kids:
        a, b = number({"value": kids["Minimum"]["value"]}), number({"value": kids["Maximum"]["value"]})
        if a is not None and b is not None:
            return (a + b) / 2
    if "FromBool" in fn:
        for name, c in kids.items():
            if name.startswith("False"):
                return number({"value": c.get("value"), "chain": {"value": c}})
    return None


def curve_keys(inp):
    """[(time, value)] of the first float curve nested in an input, else None."""
    s = json.dumps(inp)
    i = s.find('\\"Curve\\":{\\"keys\\":[')
    if i < 0:
        return None
    try:
        stack = [inp["chain"]["value"]] if isinstance(inp.get("chain"), dict) and "value" in inp["chain"] else [{"value": inp.get("value")}]
        while stack:
            n = stack.pop()
            v = n.get("value", {})
            if kind(v).endswith("_DataInterface"):
                props = json.loads(v["value"].get("propertyValues", "{}"))
                for key in ("Curve", "XCurve", "RedCurve"):
                    if key in props:
                        return [(k.get("time", 0), k.get("value", 0)) for k in props[key].get("keys", [])]
            stack.extend(c["value"] for c in n.get("inputs", []) or [])
    except (KeyError, ValueError):
        pass
    return None


def material_base(props):
    s = json.dumps([props.get("Material"), props.get("OverrideMaterials"), props.get("RibbonMaterial")])
    if '"refPath": "' not in s:
        return ""
    path = s.split('"refPath": "')[1].split('"')[0].split(".")[0]
    return BASE.get(path, path.rsplit("/", 1)[-1])


roles = collections.Counter()
count_by_role = collections.defaultdict(list)
life_by_role = collections.defaultdict(list)
start_times, systems = [], []
dmp_slots = collections.Counter()
dmp_curved = collections.Counter()
color_peak, emitters_with_dmp, emitter_total = [], 0, 0
scale_modes = collections.Counter()
user_params = collections.Counter()
facing = collections.Counter()
sub_images = collections.Counter()
loop = collections.Counter()
sim_by_role = collections.defaultdict(collections.Counter)
size_by_role = collections.defaultdict(list)
slot_curves = collections.defaultdict(list)
alpha_shapes = collections.Counter()
size_ratio = []
space_by_role = collections.defaultdict(collections.Counter)
for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
    d = json.load(open(path, encoding="utf-8"))
    systems.append(len(d["emitters"]))
    for u in d.get("user", {}).get("userVariables", []):
        user_params[u["name"]] += 1
    for ename, e in d["emitters"].items():
        emitter_total += 1
        vals = {m["moduleName"]: {i["name"]: i for i in m["inputs"]} for m in e.get("values", [])}
        r = (e.get("renderers") or [{}])[0]
        cls = r.get("class", "?").rsplit(".", 1)[-1].replace("Niagara", "").replace("RendererProperties", "")
        p = r.get("properties", {})
        burst = vals.get("SpawnBurst_Instantaneous", {})
        count = number(burst["Spawn Count"]) if "Spawn Count" in burst else None
        rate = "SpawnRate" in vals or any(k.startswith("SpawnParticlesFromOtherEmitter") for k in vals)
        if cls == "Sprite":
            align = str(p.get("Alignment", ""))
            if rate:
                role = "sprite stream (rate)"
            elif count is not None and count <= 1.5:
                role = "sprite single card"
            elif count is not None and count <= 12:
                role = "sprite few (2-12)"
            else:
                role = "sprite swarm (burst)"
            facing[align + "/" + str(p.get("FacingMode", ""))] += 1
            s = p.get("SubImageSize") or {}
            if s.get("x", 1) != 1 or s.get("y", 1) != 1:
                sub_images["%gx%g" % (s.get("x", 1), s.get("y", 1))] += 1
        else:
            role = cls.lower()
        roles[role + "  <" + material_base(p) + ">"] += 1
        if count is not None:
            count_by_role[role].append(count)
        eprops = e.get("properties", {})
        sim_by_role[role][eprops.get("SimTarget", "?").replace("ComputeSim", "").replace("Sim", "")] += 1
        space_by_role[role]["local" if eprops.get("bLocalSpace") else "world"] += 1
        init0 = vals.get("InitializeParticle", {})
        sz = number(init0["Uniform Sprite Size"]) if "Uniform Sprite Size" in init0 else None
        if sz is None and "Uniform Sprite Size Min" in init0 and "Uniform Sprite Size Max" in init0:
            a, b = number(init0["Uniform Sprite Size Min"]), number(init0["Uniform Sprite Size Max"])
            sz = (a + b) / 2 if a is not None and b is not None else None
        if sz:
            size_by_role[role].append(sz)
        init = vals.get("InitializeParticle", {})
        life = number(init["Lifetime"]) if "Lifetime" in init else None
        if life is None and "Lifetime Min" in init and "Lifetime Max" in init:
            a, b = number(init["Lifetime Min"]), number(init["Lifetime Max"])
            life = (a + b) / 2 if a is not None and b is not None else None
        if life is not None:
            life_by_role[role].append(life)
        st = vals.get("EmitterState", {})
        t = (number(burst.get("Spawn Time", {})) or 0) if burst else 0
        if kind(st.get("UseLoopDelay", {}).get("value")) == "NiagaraBool" and st["UseLoopDelay"]["value"]["value"].get("value"):
            t += number(st.get("Loop Delay", {})) or 0
        start_times.append(t)
        lb = st.get("Loop Behavior", {}).get("value", {}).get("value", {}).get("displayName")
        loop[lb] += 1
        dmp = vals.get("DynamicMaterialParameters")
        if dmp:
            emitters_with_dmp += 1
            for name, inp in dmp.items():
                if name.startswith("Index ") and "Param" in name:
                    k = kind(inp.get("value"))
                    if k.endswith("_DynamicInput"):
                        dmp_slots[name] += 1
                        keys = curve_keys(inp)
                        if keys:
                            dmp_curved[name] += 1
                            if len(keys) > 1:
                                slot_curves[name].append(keys)
                    elif k == "NiagaraFloat" and abs(inp["value"]["value"]["value"]) > 1e-6:
                        dmp_slots[name] += 1
        for mname, m in vals.items():
            if mname.startswith("ScaleColor") and "Scale RGB" in m:
                keys = curve_keys(m["Scale RGB"])
                if keys:
                    color_peak.append((max(v for _, v in keys), keys[0][1], keys[-1][1]))
            if mname.startswith("ScaleColor") and "Scale Alpha" in m:
                keys = curve_keys(m["Scale Alpha"])
                if keys and len(keys) > 1:
                    first, last, peak = keys[0][1], keys[-1][1], max(v for _, v in keys)
                    if first >= 0.8 * peak and last <= 0.2 * peak:
                        alpha_shapes["starts full, fades out"] += 1
                    elif first <= 0.2 * peak and last <= 0.2 * peak:
                        alpha_shapes["fades in, then out"] += 1
                    elif first <= 0.2 * peak:
                        alpha_shapes["fades in, stays"] += 1
                    else:
                        alpha_shapes["other"] += 1
            if mname.startswith("ScaleSpriteSize") and "Uniform Curve Sprite Scale" in m and role.startswith("sprite"):
                keys = curve_keys(m["Uniform Curve Sprite Scale"])
                if keys and len(keys) > 1:
                    size_ratio.append((role, keys[0][1], keys[-1][1]))
            if mname.startswith("ScaleSpriteSize") and "Scale Sprite Size Mode" in m:
                scale_modes[m["Scale Sprite Size Mode"]["value"]["value"].get("displayName")] += 1


def spread(xs):
    xs = sorted(xs)
    if not xs:
        return "none"
    q = lambda f: xs[min(len(xs) - 1, int(f * len(xs)))]
    return "n=%d  min %.3g  25%% %.3g  median %.3g  75%% %.3g  max %.3g" % (len(xs), xs[0], q(0.25), statistics.median(xs), q(0.75), xs[-1])


print("systems %d, emitters %d: per system %s" % (len(systems), emitter_total, spread(systems)))
print("\nlayer roles <base material>:")
for k, n in roles.most_common():
    print("  %4d  %s" % (n, k))
print("\nparticles per burst, by role:")
for k, v in count_by_role.items():
    print("  %-24s %s" % (k, spread(v)))
print("\nlifetime (s), by role:")
for k, v in life_by_role.items():
    print("  %-24s %s" % (k, spread(v)))
print("\nsimulation target and space, by role:")
for k in sim_by_role:
    print("  %-24s %s   %s" % (k, dict(sim_by_role[k]), dict(space_by_role[k])))
print("\nsprite size (cm), by role:")
for k, v in size_by_role.items():
    print("  %-24s %s" % (k, spread(v)))
print("\nalpha over life:", alpha_shapes.most_common())
grow = [b / a for r, a, b in size_ratio if a > 1e-3]
print("uniform size curves, end size / start size:", spread(grow))
print("  that grow: %d, that shrink: %d" % (sum(1 for g in grow if g > 1.05), sum(1 for g in grow if g < 0.95)))
print("\nstart time after the effect begins (s):", spread(start_times))
late = [t for t in start_times if t > 0.001]
print("  layers that start late: %d of %d; their delays: %s" % (len(late), len(start_times), spread(late)))
print("\nloop behaviour:", loop.most_common())
print("sprite alignment/facing:", facing.most_common())
print("sprite sub-image grids:", sub_images.most_common())
print("size-over-life modes:", scale_modes.most_common())
print("user parameters:", user_params.most_common())
print("\nemitters driving dynamic material parameters: %d of %d" % (emitters_with_dmp, emitter_total))
for k in sorted(dmp_slots):
    print("  %-18s set in %3d emitters, by a curve over life in %3d" % (k, dmp_slots[k], dmp_curved[k]))
print("\ncurves on material parameters: where they start and end, how far they move, when the second key is")
for k in sorted(slot_curves):
    cs = slot_curves[k]
    print("  %s (%d curves)" % (k, len(cs)))
    print("     start:   " + spread([c[0][1] for c in cs]))
    print("     end:     " + spread([c[-1][1] for c in cs]))
    print("     travel:  " + spread([abs(c[-1][1] - c[0][1]) for c in cs]))
    print("     2nd key: " + spread([c[1][0] for c in cs if len(c) > 2]))
print("\ncolour-scale curves over life (RGB multiplier): %d curves" % len(color_peak))
print("  peak:  ", spread([p for p, _, _ in color_peak]))
print("  first: ", spread([a for _, a, _ in color_peak]))
print("  last:  ", spread([b for _, _, b in color_peak]))
