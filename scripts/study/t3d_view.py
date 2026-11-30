"""Compact view of a material or material-function T3D export: one line per node with its inputs.

  python -I t3d_view.py <file.t3d>

Each line: short id, node type, the properties that matter, then "input<-source" links. A source
like n12[1] is output 1 of node n12; n12.rg is a channel mask. The material's own outputs come last.
"""
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
raw = open(sys.argv[1], "rb").read()
src = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", errors="replace")
src = src.replace("\r\n", "\n")

blocks = re.findall(r'Begin Object Name="(MaterialExpression\w+?)"[^\n]*\n(.*?)\n\s*End Object', src, re.S)
short = {}
for name, _ in blocks:
    short.setdefault(name, "n%d" % len(short))
KEYS = ("ParameterName", "Texture", "MaterialFunction", "Code", "Desc", "InputName", "OutputName", "DefaultValue", "R",
        "Constant", "ConstA", "ConstB", "SpeedX", "SpeedY", "CoordinateIndex", "UTiling", "VTiling", "Exponent", "Name",
        "ConstAlpha", "Atlas", "Curve", "ParamNames", "MaskR", "MaskG", "MaskB", "MaskA", "DefaultR", "Text",
        "SourceCoordinateSystem", "DestinationCoordinateSystem", "TransformSourceType", "TransformType", "bDefaultValue",
        "Declaration", "Value", "Bias", "Scale", "LuminanceFactors", "FadeDistanceDefault", "OpacityDefault")
REF = re.compile(r"'[\w./]*?[:.]?(MaterialExpression\w+)'")
done = set()
for name, body in blocks:
    if name in done:
        continue
    done.add(name)
    cls = re.sub(r"_\d+$", "", name).replace("MaterialExpression", "")
    props, ins = [], []
    for line in body.split("\n"):
        line = line.strip()
        m = re.match(r"([\w ]+(?:\(\d+\))?)=(.*)", line)
        if not m:
            continue
        k, v = m.group(1), m.group(2)
        refs = REF.findall(v)
        if refs and k.split("(")[0] not in ("Declaration",):
            # one property can hold several inputs (function calls, switches): split on each reference
            for part in re.split(r"(?=\(Input=|\(ExpressionInput)", v) if "FunctionInputs" in k or v.count("Expression=") > 1 else [v]:
                r = REF.findall(part)
                if not r:
                    continue
                out = re.search(r"OutputIndex=(\d+)", part)
                mask = re.search(r"Mask=1,MaskR=(\d),MaskG=(\d),MaskB=(\d),MaskA=(\d)", part)
                label = re.search(r'InputName="([^"]+)"', part)
                tag = short.get(r[0], r[0])
                if out and out.group(1) != "0":
                    tag += "[%s]" % out.group(1)
                if mask:
                    tag += "." + "".join(c for c, f in zip("rgba", mask.groups()) if f == "1")
                ins.append("%s<-%s" % (label.group(1) if label else k, tag))
        elif k.split("(")[0] in KEYS:
            if k == "Declaration":
                r = REF.findall(v)
                v = short.get(r[0], r[0]) if r else v
            v = v.strip('"')
            v = re.sub(r"^/Script/\w+\.\w+'(.*)'$", r"\1", v)
            v = v.rsplit("/", 1)[-1] if v.startswith("/") else v
            props.append("%s=%s" % (k, v[:110]))
    print("%-5s %-26s %s  %s" % (short[name], cls, " ".join(props), " | ".join(ins)))
for k, v in re.findall(r"\n\s*(EmissiveColor|Opacity|OpacityMask|BaseColor|Normal|Refraction|WorldPositionOffset|Roughness|Metallic|Specular)=\(Expression=\"[^\"]*?(MaterialExpression\w+)'\"", src):
    print("OUTPUT %s <- %s" % (k, short.get(v, v)))
