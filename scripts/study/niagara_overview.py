"""One line per emitter from a digest made by niagara_digest.py: what the layer is, when it starts,
how many particles, how long they live, and which behaviours it uses.

  python -I niagara_overview.py digest.txt > overview.txt
"""
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
FLAGS = [("DynamicMaterialParameters", "matparams"), ("CurlNoiseForce", "curl"), ("Collision", "collide"), ("GravityForce", "gravity"),
         ("Drag", "drag"), ("SubUVAnimation", "subuv"), ("CameraOffset", "camoffset"), ("SpriteRotationRate", "spin"),
         ("ShapeLocation", "shape"), ("AddVelocity", "vel"), ("ScaleSpriteSize", "size~"), ("ScaleMeshSize", "meshsize~"),
         ("ScaleColor", "color~"), ("ScaleRibbonWidth", "width~"), ("SpawnParticlesFromOtherEmitter", "from-emitter"),
         ("SampleParticlesFromOtherEmitter", "sample-emitter"), ("KillParticles", "kill"), ("LerpParticleAttributes", "lerp"),
         ("SpringForce", "spring"), ("VortexForce", "vortex"), ("PointAttractionForce", "attract"), ("WindForce", "wind"),
         ("UpdateMeshOrientation", "meshspin"), ("AlignSpriteToMeshOrientation", "align-to-mesh"),
         ("SpriteFacingAndAlignment", "facing"), ("InitialDecalOrientation", "decal"), ("LightRadius", "light")]


def grab(pattern, text, default=""):
    m = re.search(pattern, text)
    return m.group(1) if m else default


system = ""
block = []


def flush():
    if not block:
        return
    head = block[0]
    text = "\n".join(block)
    name = grab(r"\[(.+?)\]", head)
    render = [l.split("render:", 1)[1].strip() for l in block if "render:" in l]
    spawn = grab(r"Spawn Count=([^;]+)", text) or ""
    rate = grab(r"SpawnRate=([^;]+)", text)
    when = grab(r"Spawn Time=([\d.e+-]+)", text, "0")
    delay = grab(r"Loop Delay=([\d.e+-]+)", text)
    loop = grab(r"Loop Behavior=(\w+)", text)
    dur = grab(r"Loop Duration=([\d.e+-]+)", text)
    life = grab(r"Lifetime=([^;]+)", text) or (grab(r"Lifetime Min=([^;]+)", text) + ".." + grab(r"Lifetime Max=([^;]+)", text))
    size = grab(r"Uniform Sprite Size=([^;]+)", text) or (grab(r"Uniform Sprite Size Min=([^;]+)", text) + ".." + grab(r"Uniform Sprite Size Max=([^;]+)", text))
    shape = grab(r"Shape Primitive=([\w /]+)", text)
    flags = [f for key, f in FLAGS if key in text]
    start = float(when or 0) + float(delay or 0)
    how = ("rate " + rate[:28]) if rate else ("burst " + spawn[:40])
    print("%-14s %-13s %-4s %-5s t=%-5.2f %-34s life %-22s %-9s %s" % (
        system, name[:13], "GPU" if "GPU" in head else "CPU", "local" if "local" in head else "world", start, how,
        life[:22], (loop or "") + (" " + dur if dur else ""), " | ".join(r[:74] for r in render)))
    print("%-14s %-13s   size %-24s %s%s" % ("", "", size[:24], ("shape " + shape + "  ") if shape else "", " ".join(flags)))


for line in open(sys.argv[1], encoding="utf-8"):
    line = line.rstrip("\n")
    if line.startswith("NS_") or re.match(r"^\w+\s+emitters: \d+", line):
        flush()
        block = []
        system = line.split()[0]
        print("\n" + line)
    elif line.startswith("  ["):
        flush()
        block = [line]
    elif line.startswith("####"):
        flush()
        block = []
        break
    elif block:
        block.append(line)
flush()
