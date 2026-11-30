"""Read-only study of a content folder (a VFX pack, or your own effects): what its materials,
instances, textures and meshes are. Runs INSIDE the editor, headless:

  VFX_STUDY_PACK=/Game/SomePack VFX_STUDY_OUT=C:/path/study/SomePack \
  UnrealEditor-Cmd.exe <project.uproject> -ExecutePythonScript=<this file, forward slashes>
      -unattended -nosplash -nullrhi

Writes into VFX_STUDY_OUT:
  materials.json   every master material: blend, shading, flags, parameters, and its node graph
                   walked back from each output
  instances.json   every material instance: parent, base material and the values it overrides
  textures.json    every texture: size, compression, sRGB, wrap mode
  meshes.json      every static mesh: size, triangles, UV channels
  others.json      paths of the Niagara systems, scripts, curves and blueprints (feed the systems
                   to the vfx job's "dump", two at a time: see SKILL.md)
  t3d/             text exports of the masters and material functions: every node and property.
                   Read them with scripts/study/t3d_view.py
  tex/             PNG exports of the textures; contact_sheets.ps1 turns them into sheets
  log.txt, trace.txt

Nothing in the project is changed. RUN IT AGAIN UNTIL log.txt HAS A "materials" LINE: some textures
crash the PNG exporter outright, and each run skips the one that killed the run before.
"""
import json
import os
import traceback

import unreal

PACK = os.environ["VFX_STUDY_PACK"].rstrip("/")
OUT = os.environ["VFX_STUDY_OUT"]
for sub in ("", "t3d", "tex"):
    os.makedirs(os.path.join(OUT, sub), exist_ok=True)
MEL = unreal.MaterialEditingLibrary
REG = unreal.AssetRegistryHelpers.get_asset_registry()
log = []


def trace(text):
    with open(os.path.join(OUT, "trace.txt"), "a", encoding="utf-8") as f:
        f.write(text + "\n")


def assets(cls):
    return sorted(str(a.package_name) for a in REG.get_assets_by_path(PACK, recursive=True)
                  if str(a.asset_class_path.asset_name) == cls)


def save(name, data):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, default=str)


def text_export(obj, name):
    task = unreal.AssetExportTask()
    task.object = obj
    task.filename = os.path.join(OUT, "t3d", name + ".t3d").replace("\\", "/")
    task.automated, task.prompt, task.replace_identical = True, False, True
    return unreal.Exporter.run_asset_export_task(task)


PROPS = ("parameter_name", "default_value", "texture", "r", "g", "b", "a", "constant", "const_a", "const_b",
         "speed_x", "speed_y", "coordinate_index", "u_tiling", "v_tiling", "exponent", "code", "description",
         "material_function", "sampler_type", "group", "param_names", "blend", "const_alpha", "clamp_mode",
         "min_default", "max_default", "world_position_origin_type", "function_input_name")


def describe(node):
    d = {"class": node.get_class().get_name().replace("MaterialExpression", "")}
    for p in PROPS:
        try:
            v = node.get_editor_property(p)
        except Exception:  # noqa: BLE001
            continue
        if v is None or v == "" or (p in ("r", "g", "b", "a") and d["class"] not in ("Constant", "ComponentMask")):
            continue
        if isinstance(v, unreal.Object):
            v = v.get_path_name()
        d[p] = v
    return d


def walk(material, node, seen, order):
    key = node.get_path_name()
    if key in seen:
        return seen[key]
    index = seen[key] = len(order)
    d = describe(node)
    order.append(d)
    inputs = {}
    try:
        names = [str(n) for n in MEL.get_material_expression_input_names(node)]
        nodes = MEL.get_inputs_for_material_expression(material, node)
    except Exception:  # noqa: BLE001
        names, nodes = [], []
    for name, src in zip(names, nodes):
        if src:
            out = ""
            try:
                out = str(MEL.get_input_node_output_name_for_material_expression(node, src))
            except Exception:  # noqa: BLE001
                pass
            inputs[name or "in"] = "#%d%s" % (walk(material, src, seen, order), ("." + out) if out and out != "None" else "")
    if inputs:
        d["in"] = inputs
    return index


def materials():
    out = {}
    # a fixed list: asking for the odd members of the enum (MP_MAX and friends) crashes the editor
    outputs = ["MP_EMISSIVE_COLOR", "MP_OPACITY", "MP_OPACITY_MASK", "MP_BASE_COLOR", "MP_NORMAL",
               "MP_WORLD_POSITION_OFFSET", "MP_REFRACTION", "MP_METALLIC", "MP_ROUGHNESS", "MP_SPECULAR"]
    for path in assets("Material") + assets("MaterialFunction"):
        text_export(unreal.load_asset(path), path.rsplit("/", 1)[-1])
        trace("t3d " + path)
    for path in assets("Material"):
        m = unreal.load_asset(path)
        info = {"blend": str(m.get_editor_property("blend_mode")).split(".")[-1].split(":")[0],
                "shading": str(m.get_editor_property("shading_model")).split(".")[-1].split(":")[0],
                "two_sided": m.get_editor_property("two_sided"),
                "domain": str(m.get_editor_property("material_domain")).split(".")[-1].split(":")[0],
                "usage": [f for f in ("used_with_niagara_sprites", "used_with_niagara_mesh_particles",
                                      "used_with_niagara_ribbons", "used_with_static_lighting")
                          if m.get_editor_property(f)],
                "scalars": {str(n): MEL.get_material_default_scalar_parameter_value(m, n) for n in MEL.get_scalar_parameter_names(m)},
                "vectors": {str(n): str(MEL.get_material_default_vector_parameter_value(m, n)) for n in MEL.get_vector_parameter_names(m)},
                "textures": {str(n): (MEL.get_material_default_texture_parameter_value(m, n).get_path_name()
                                      if MEL.get_material_default_texture_parameter_value(m, n) else None)
                             for n in MEL.get_texture_parameter_names(m)},
                "switches": {str(n): MEL.get_material_default_static_switch_parameter_value(m, n)
                             for n in MEL.get_static_switch_parameter_names(m)},
                "graph": {}, "nodes": []}
        for extra in ("translucency_lighting_mode", "refraction_method", "opacity_mask_clip_value", "dithered_lod_transition"):
            try:
                info[extra] = str(m.get_editor_property(extra))
            except Exception:  # noqa: BLE001
                pass
        seen = {}
        for pname in outputs:
            trace("walk %s %s" % (path, pname))
            if not hasattr(unreal.MaterialProperty, pname):
                continue
            try:
                node = MEL.get_material_property_input_node(m, getattr(unreal.MaterialProperty, pname))
            except Exception:  # noqa: BLE001
                node = None
            if node:
                info["graph"][pname] = "#%d" % walk(m, node, seen, info["nodes"])
        out[path] = info
        save("materials.json", out)
    log.append("materials %d" % len(out))


def instances():
    out = {}
    for path in assets("MaterialInstanceConstant"):
        mi = unreal.load_asset(path)
        parent = mi.get_editor_property("parent")
        d = {"parent": parent.get_path_name() if parent else None, "scalar": {}, "vector": {}, "texture": {}, "switch": {}}
        for p in mi.get_editor_property("scalar_parameter_values"):
            d["scalar"][str(p.get_editor_property("parameter_info").get_editor_property("name"))] = p.get_editor_property("parameter_value")
        for p in mi.get_editor_property("vector_parameter_values"):
            c = p.get_editor_property("parameter_value")
            d["vector"][str(p.get_editor_property("parameter_info").get_editor_property("name"))] = [round(c.r, 3), round(c.g, 3), round(c.b, 3), round(c.a, 3)]
        for p in mi.get_editor_property("texture_parameter_values"):
            t = p.get_editor_property("parameter_value")
            d["texture"][str(p.get_editor_property("parameter_info").get_editor_property("name"))] = t.get_path_name() if t else None
        try:
            for n in MEL.get_static_switch_parameter_names(mi):
                d["switch"][str(n)] = MEL.get_material_instance_static_switch_parameter_value(mi, n)
        except Exception:  # noqa: BLE001
            pass
        try:
            base = mi.get_base_material()
            d["blend"] = str(mi.get_editor_property("base_property_overrides").get_editor_property("blend_mode")).split(".")[-1].split(":")[0]
            d["override_blend"] = mi.get_editor_property("base_property_overrides").get_editor_property("override_blend_mode")
            d["base"] = base.get_path_name() if base else None
        except Exception:  # noqa: BLE001
            pass
        out[path] = d
    save("instances.json", out)
    log.append("instances %d" % len(out))


def textures():
    # Some textures crash the PNG exporter outright, which no try/except can catch. So every
    # attempt is written down first: on the next run, a texture that was attempted and has no
    # PNG is the one that crashed, and it is skipped.
    attempted_file = os.path.join(OUT, "tex_attempted.txt")
    attempted = set(open(attempted_file, encoding="utf-8").read().split("\n")) if os.path.exists(attempted_file) else set()
    out = {}
    for path in assets("Texture2D"):
        t = unreal.load_asset(path)
        out[path] = {"size": [t.blueprint_get_size_x(), t.blueprint_get_size_y()],
                     "compression": str(t.get_editor_property("compression_settings")).split(".")[-1].split(":")[0],
                     "srgb": t.get_editor_property("srgb"),
                     "address": [str(t.get_editor_property("address_x")).split(".")[-1].split(":")[0],
                                 str(t.get_editor_property("address_y")).split(".")[-1].split(":")[0]],
                     "group": str(t.get_editor_property("lod_group")).split(".")[-1].split(":")[0]}
    save("textures.json", out)
    for path in out:
        t = unreal.load_asset(path)
        target = os.path.join(OUT, "tex", path.rsplit("/", 2)[-2] + "__" + t.get_name() + ".png").replace("\\", "/")
        if os.path.exists(target):
            out[path]["exported"] = True
            continue
        if path in attempted:
            out[path]["exported"] = False
            continue
        with open(attempted_file, "a", encoding="utf-8") as f:
            f.write(path + "\n")
        task = unreal.AssetExportTask()
        task.object = t
        task.filename = target
        task.automated, task.prompt, task.replace_identical = True, False, True
        task.exporter = unreal.TextureExporterPNG()
        out[path]["exported"] = unreal.Exporter.run_asset_export_task(task)
    save("textures.json", out)
    log.append("textures %d, exported %d" % (len(out), sum(1 for v in out.values() if v.get("exported"))))


def meshes():
    out = {}
    for path in assets("StaticMesh"):
        sm = unreal.load_asset(path)
        b = sm.get_bounding_box()
        out[path] = {"size": [round(b.max.x - b.min.x, 1), round(b.max.y - b.min.y, 1), round(b.max.z - b.min.z, 1)],
                     "min": [round(b.min.x, 1), round(b.min.y, 1), round(b.min.z, 1)],
                     "triangles": sm.get_num_triangles(0), "vertices": sm.get_num_vertices(0),
                     "uv_channels": unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem).get_num_uv_channels(sm, 0),
                     "materials": [str(s.get_editor_property("material_interface").get_path_name()) if s.get_editor_property("material_interface") else None
                                   for s in sm.get_editor_property("static_materials")]}
    save("meshes.json", out)
    log.append("meshes %d" % len(out))


def others():
    out = {}
    for cls in ("NiagaraSystem", "NiagaraScript", "CurveLinearColor", "CurveLinearColorAtlas", "Blueprint", "NiagaraEmitter",
                "NiagaraParameterCollection", "MaterialParameterCollection"):
        out[cls] = assets(cls)
    for path in out.get("NiagaraScript", []):
        text_export(unreal.load_asset(path), path.rsplit("/", 1)[-1])
    save("others.json", out)


for step in (others, meshes, instances, textures, materials):
    trace("step " + step.__name__)
    try:
        step()
    except Exception:  # noqa: BLE001
        log.append("%s FAILED\n%s" % (step.__name__, traceback.format_exc()))
    with open(os.path.join(OUT, "log.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(log))
