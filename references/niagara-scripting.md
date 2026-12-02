# Scripting Niagara from a job file

Contents: how it works · system recipe · emitter recipe · module ops · value shorthands ·
renderers · emitter and system properties · inspecting · engine quirks · going beyond the recipe

## How it works

UE 5.8 ships an experimental plugin, `NiagaraToolsets`, that exposes Niagara editing as JSON tool
calls through `ToolsetRegistry` (`unreal.ToolsetRegistry.execute_tool(toolset, tool, json)`).
`scripts/ue/vfx_job.py` wraps those calls in a recipe format. The tools are the engine's own, so
their error messages are precise; the wrapper adds name lookups and shorthands.

The API is marked experimental by Epic and may change between engine versions. If a run fails in
a way that looks like the API moved (unknown tool, schema mismatch), dump the live schema and
adapt the wrapper rather than guessing:

```python
# inside the editor's Python
unreal.ToolsetRegistry.get_toolset_json_schema(unreal.NiagaraToolset_System)
```

The engine also ships its own guidance for these tools, worth reading when stuck:
`<UE>/Engine/Plugins/Experimental/Toolsets/NiagaraToolsets/Content/Python/skills/*.py`
(fundamentals, renderers, optimization, blueprint_interop, custom_hlsl).

## System recipe

```json
{
  "system": "/Game/VFX/Systems/NS_Name",
  "overwrite": true,
  "user": [
    {"name": "Tint",  "type": "color", "value": [1, 1, 1, 1]},
    {"name": "Scale", "type": "float", "value": 1.0}
  ],
  "properties": { },
  "emitters": [ ]
}
```

- A new system is created from `/Niagara/DefaultAssets/DefaultSystem` and its template emitter is
  removed. An existing system is **emptied and rebuilt in place** (emitters and user parameters
  removed, then re-added), which keeps references and placed instances valid.
- `user` types: `float`, `int`, `bool`, `vec2`, `vec3`, `vec4`, `color`, `position`, `quat`.
  Names are written without the `User.` prefix here and with it when linked.
- `"overwrite": false` refuses to touch an existing system.

## Emitter recipe

```json
{
  "name": "Smoke",
  "template": "SimpleSpriteBurst",
  "properties": {"bLocalSpace": false},
  "renderers": [ {"index": 0, "set": {"Material": "/Game/VFX/Materials/MI_VFX_Smoke"}} ],
  "modules": [ ]
}
```

`template` is a name under `/Niagara/DefaultAssets/Templates/Emitters/` or a full asset path to
any emitter (including one of the project's own, which is how you reuse a library emitter).
Engine templates and what they start with:

| Template | Starts as |
|---|---|
| `SimpleSpriteBurst` | one burst of sprites, no motion. The best blank slate for a layer. |
| `OmnidirectionalBurst` | burst flying outward with gravity and drag |
| `DirectionalBurst` | burst in a cone |
| `Fountain` | continuous spawn, upward cone, gravity |
| `HangingParticulates` | slow ambient motes in a volume |
| `BlowingParticles` | ambient particles pushed by wind and curl noise |
| `SingleLoopingParticle` | one persistent particle (auras, glows, a single quad) |
| `UpwardMeshBurst` | mesh renderer burst (debris) |
| `StaticBeam`, `DynamicBeam` | ribbon beam between two points |
| `LocationBasedRibbon` | ribbon trail following the emitter |
| `ConfettiBurst` | tumbling sprites aligned to mesh orientation |
| `Minimal` | emitter state and one particle, nothing else |

`SimpleSpriteBurst` contains: emitter update `EmitterState`, `SpawnBurst_Instantaneous`; particle
spawn `InitializeParticle`; particle update `ParticleState`, `ScaleColor`,
`SolveForcesAndVelocity`. Dump any other template once to see its stack before editing it.

Renderers are applied before modules. Do not rely on the reverse.

## Module ops

`modules` is an ordered list; each entry is one op.

| Op | Meaning |
|---|---|
| `{"set": "ModuleName", "inputs": {...}}` | set inputs on a module already in the stack |
| `{"add": "/Niagara/Modules/...", "stack": "...", "inputs": {...}}` | add a library module, then set inputs |
| `{"remove": "ModuleName"}` | remove a module |
| `{"disable": "ModuleName"}` / `{"enable": ...}` | toggle without removing |
| `{"set_parameters": [{"name": "Particles.MyValue", "type": "float", "value": 0}], "stack": "particle_spawn"}` | add a Set Parameters module |

- `stack`: `emitter_spawn`, `emitter_update`, `particle_spawn`, `particle_update` (default).
- **Placement.** In particle update, an added module goes just before `SolveForcesAndVelocity`,
  because forces placed after the solver do nothing. Elsewhere it goes at the end. Override with
  `"after": "ModuleName"`, `"before": "ModuleName"` or `"at_end": true`. The engine tool can only
  insert after a module, so `before` the first module in a stack is an error.
- Module names in `set` are the names in the stack (`InitializeParticle`, no spaces), matched
  exactly or by unique prefix. A second copy of a module gets a numeric suffix; dump to see it.
- Input names are display names (`Spawn Count`, `Uniform Sprite Size`). Matching forgives case
  and stray spaces, nothing else.
- Inputs are applied in the order written. Put mode switches first.

Modules used constantly (all under `/Niagara/Modules/`):

| Path | Stack | For |
|---|---|---|
| `Emitter/SpawnRate` | emitter_update | continuous spawn |
| `Emitter/SpawnBurst_Instantaneous` | emitter_update | bursts |
| `Spawn/Location/V2/ShapeLocation` | particle_spawn | spawn in a sphere, box, ring, cone |
| `Spawn/Velocity/AddVelocity` | particle_spawn | initial velocity: linear, from point, in cone |
| `Update/Forces/GravityForce`, `Update/Forces/Drag` | particle_update | fall and slow down |
| `Update/Forces/V2/CurlNoiseForce` | particle_update | turbulence for smoke and magic |
| `Update/Forces/VortexForce`, `Update/Forces/V2/PointAttractionForce` | particle_update | swirl, implode |
| `Update/Size/ScaleSpriteSize` | particle_update | size over life |
| `Update/Color/Color`, `Update/Color/ScaleColor` | particle_update | colour and alpha over life |
| `Update/Orientation/SpriteRotationRate` | particle_update | spin |
| `Update/SubUV/V2/SubUVAnimation` | particle_update | flipbook playback or random frame |
| `Update/Material/DynamicMaterialParameters` | particle_update | per-particle Erode and Boost |
| `Update/Camera/CameraOffset` | particle_update | push a layer toward or away from camera |
| `Update/Velocity/ScaleVelocity`, `Update/Velocity/InheritVelocity` | particle_update | motion shaping |
| `Update/Lifetime/KillParticles` | particle_update | conditional kill |

## Value shorthands

The wrapper reads each input's type from the live stack and encodes the value for you.

| Write | Sets |
|---|---|
| `12`, `0.5`, `true` | a float, int or bool, by the input's type |
| `[x, y]`, `[x, y, z]`, `[r, g, b, a]` | vector or colour, by the input's type |
| `"Random"` | an enum or mode input, by display name. A wrong value lists the options. |
| `{"range": [min, max]}` | uniform random per particle (float, int, vector, colour inputs) |
| `{"curve": [[t, v], ...]}` | float over normalised age. Add `"interp": "cubic"` or `"constant"` (default linear). |
| `{"curve2": [[t, [x, y]], ...]}`, `{"curve3": ...}` | vector curves |
| `{"color_curve": [[t, [r, g, b, a]], ...]}` | colour over normalised age |
| `{"link": "User.Tint"}` | read a parameter: `User.*`, `Emitter.*`, `Particles.*`, `Engine.*` |
| `{"hlsl": "Particles.NormalizedAge * 2"}` | a custom expression (last resort; single rvalue, basic maths only) |
| `{"dynamic": "/Niagara/DynamicInputs/...", "inputs": {...}}` | any dynamic input, with its own inputs |
| `{"renderer": 0}` | point a renderer-info input (SubUVAnimation's `Sprite Renderer`) at this emitter's renderer |
| `{"raw": {"struct": {...}, "value": {...}}}` | the tool's native payload, when nothing above fits |

Notes that save a rerun:

- Many modules have their own min/max mode (`"Lifetime Mode": "Random"` then `Lifetime Min` and
  `Lifetime Max`). Prefer it to `{"range": ...}` when it exists.
- Curve inputs come in two kinds. Most are plain floats that take a curve dynamic input; some
  modules expose the curve directly once a mode is set (`ScaleSpriteSize` with
  `"Scale Sprite Size Mode": "Uniform Curve"` then `Uniform Curve Sprite Scale`). `{"curve": ...}`
  handles both.
- A curve's index defaults to `Particles.NormalizedAge`. To drive it from something else, add
  `"inputs": {"CurveIndex": {"link": "Emitter.LoopedAge"}}` beside the curve.
- A link to a `User.*` name the recipe does not declare is an error here, because Niagara itself
  accepts it silently and uses a default.
- Units are centimetres and seconds. A 2 m puff is `Uniform Sprite Size: 200`. Gravity is
  `[0, 0, -980]`.

## Renderers

```json
"renderers": [
  {"index": 0, "set": {"Material": "/Game/VFX/Materials/MI_VFX_Smoke",
                       "SubImageSize": {"x": 4, "y": 2}, "bSubImageBlend": true,
                       "Alignment": "VelocityAligned", "SortMode": "None"}},
  {"add": "NiagaraLightRendererProperties", "set": { }},
  {"remove": 1}
]
```

- `set` takes renderer property names as the engine spells them (PascalCase). Asset paths may be
  plain `/Game/...` strings. Only the properties you list are changed. A dump shows every
  property and its current value, which is the reliable way to learn enum spellings
  (`Alignment`, `FacingMode`, `SortMode`).
- Classes for `add`: `NiagaraSpriteRendererProperties`, `NiagaraMeshRendererProperties`,
  `NiagaraRibbonRendererProperties`, `NiagaraLightRendererProperties`,
  `NiagaraDecalRendererProperties`. Light, decal and component renderers force the emitter to CPU.
- For a flipbook: `SubImageSize` matching the atlas, a `SubUVAnimation` module, and that module's
  `Sprite Renderer` input set to `{"renderer": 0}`. All three, or the frames do not advance.
- Mesh cards (a ring, cone, cylinder or plane with a card material) use the mesh renderer: set
  `Meshes` on it. Dump a mesh emitter (`UpwardMeshBurst`) once to see the exact property shape.

## Emitter and system properties

`"properties"` on an emitter takes `FVersionedNiagaraEmitterData` fields: `bLocalSpace`,
`SimTarget` (`"CPUSim"` or `"GPUComputeSim"`), `CalculateBoundsMode` (`"Dynamic"`, `"Fixed"`,
`"Programmable"`), `FixedBounds`, `bDeterminism`, `RandomSeed`. A dump's `properties` block shows
every field. GPU emitters need fixed bounds.

Looping, duration and delay are not properties; they are inputs on the `EmitterState` module
(`Loop Behavior`: `Once`, `Infinite`, `Multiple`; `Loop Duration`; `Loop Delay`). To delay a
layer, set `"UseLoopDelay": true` and `Loop Delay`, or give the burst a `Spawn Time`.

## Patching an existing system

To change a few inputs on a system someone built by hand, without rebuilding it:

```json
{"patch": [{"system": "/Game/VFX/NS_Hand_Made", "edits": [
  {"emitter": "Flames", "stack": "emitter_update", "module": "SpawnPerUnit", "inputs": {"Max Movement Threshold": 20000}}]}]}
```

Dump the system first for the exact emitter, module and input names. Everything not named is left
alone. Back the asset up before patching: it is saved in place.

- The patch item itself can carry `"user"` (user parameters to add, same form as in a system
  recipe) and `"add_emitters"` (emitter recipes whose `template` may be any emitter asset path,
  for example a pack's own). User parameters are added first: an emitter that reads a `User.*`
  value the system lacks gets it created at 0 and draws nothing.
- An edit can carry `"properties"` instead of (or as well as) a module: emitter properties such as
  `{"emitter": "Trail", "properties": {"bIsEnabled": true}}` to switch an emitter on or off.
- Inputs of a Set Variables module are named after what they set (`Particles.SpriteSize`), and the
  module's own name carries an id (`SetVariables_2F7A...`); both are in the dump. To change part of
  a long expression, read it from the dump, replace the numbers and send the whole expression
  back as `{"hlsl": "..."}`.
- Switching on a GPU ribbon emitter crashed the headless editor once, in the compile check after
  the edits had already saved. Look at the result and render a still before trusting the asset.

- **Spawn Per Unit stops above a speed.** Its Max Movement Threshold is a speed in cm/s (there to
  ignore teleports). An effect tuned on a slow test rig draws nothing on a faster projectile, with
  no error: raise the threshold above the fastest carrier.

## Inspecting

`"dump"` output per emitter: `stacks` (module names in order per script), `values` (every
visible input with its encoded value), `renderers` (class and properties), `properties`. Use it
to learn names, to confirm a value landed, and to read systems you did not build. Inputs hidden
by a mode do not appear until the mode is set, so set the mode, run, then dump.

`"schema": [{"asset": "/Niagara/Modules/...", "out": "x.json"}]` describes a module asset
without a system, but it omits inputs gated by static switches, so a dump is usually more useful.

`"check": ["/Game/VFX/Systems/NS_X"]` runs compile and stack-issue checks on a system without
rebuilding it. Systems built in the same job are checked automatically.

## Engine quirks found in 5.8

- Deleting a system and recreating it at the same path in one editor session crashes on save.
  The wrapper never deletes; keep it that way.
- The stack-issue tool needs a full editor. `-run=pythonscript` (a commandlet) asserts in Slate;
  `ue_run.sh` uses `-ExecutePythonScript` for this reason.
- Tool results arrive JSON-encoded twice, and the material-instance setters in
  `MaterialEditingLibrary` return `False` even when they succeed.
- Removed emitters linger in memory for the session as `<System>:<Emitter>_<n>`; anything that
  resolves objects by path must take the highest `<n>`.
- Curve keys set through the tool do not rebuild the curve's baked lookup table, so with
  `bUseLUT` on, particles keep reading the old curve (colours and fades silently wrong). The
  wrapper writes `bUseLUT: false` with every curve.
- `-ExecutePythonScript` makes the editor exit a few frames after the script returns. Jobs fit in
  that window; anything that must tick for seconds (`ue_shot.sh`) uses `-ExecCmds="py <file>"`.
- Native enums such as `ENiagaraCoordinateSpace` take display names like any other mode input
  (`"Local"`, `"World"`, `"Simulation"`).
- Lightweight (stateless) emitters and Niagara Data Channels are not supported by the toolset.
  Avoid the `*Lightweight` system templates.
- The editor may be localised, in which case tool descriptions and enum display names come back
  translated; `ue_run.sh` passes `-culture=en` so enum display names match what you write.

## Traps that produce a wrong-looking effect with a clean build

Each of these compiled and reported `"ok": true`, and was only found by looking.

- **A curve or expression set last on an emitter does nothing.** A dynamic input (curve,
  `hlsl`, range, link) changes the emitter's graph, but in 5.8 the change only reaches the
  compiled effect once a plain number on that emitter changes afterwards. An emitter whose last
  edit was a dynamic input ran it, and every dynamic input since the last constant, at the old
  constant value. The wrapper now ends every emitter by moving its most recently set number and
  putting it back (`Stack.commit`), and warns if the emitter never set one. Symptom if this
  regresses: an animated value sits at its default. Things that did **not** work: saving again
  after the compile, toggling a module off and on, re-sending the same value, and rewriting a
  constant read back from the emitter (that one broke the system on its second rebuild).
- **A system that draws nothing after a rebuild** although it compiles and its emitters are
  enabled: build the same recipe under a new name. If the copy works, the asset is damaged;
  with the editor closed, move its `.uasset` away and build it fresh at the same path
  (references are by path and survive).
- **`SpriteFacingAndAlignment` with `WriteFacing` left on** gives a degenerate sprite that is
  invisible and can stop the whole system drawing. Set `"WriteFacing": false` when only the
  alignment is wanted.
- **Gated inputs are refused, not ignored.** `Index 1 Param N` needs `"Write Parameter Index
  1": "Float"` first; `Sprite Alignment` needs `"WriteAlignment": true`. The error says which
  toggle. A deliberately wrong enum value (`"Bogus"`) makes the error list the options.

- **Random frame re-picks itself.** `SubUVAnimation` in `"Random"` mode chooses a new frame every
  0.1 s by default, so each particle flickers between shapes like a stuttering flipbook. Add
  `"Evaluation Type": "Spawn Only"` so a particle keeps the frame it was born with.
- **A random range in particle update is re-rolled every frame.** For a value a particle should
  keep (a noise offset, a seed for the material), derive it from the particle instead:
  `{"hlsl": "frac(Particles.UniqueID * 0.6180339)"}`.
- **World vectors turned by the owner.** `AddVelocity` rotates its `Velocity` by the emitter
  owner's rotation (`"Rotation Coordinate Space"` defaults to `Local`). A world-space vector such
  as `Engine.Owner.Velocity` then points the wrong way whenever the owner is rotated. Set
  `"Rotation Coordinate Space": "World"`. A test rig that never rotates the owner hides this.
- **Owner velocity spikes.** The frame an owner spawns or is teleported, `Engine.Owner.Velocity`
  is enormous. Anything scaled by it needs a cap, for example
  `Engine.Owner.Velocity * (-0.2 * min(1.0, 2500.0 / max(length(Engine.Owner.Velocity), 1.0)))`.
- **Material instances remember.** An instance is updated in place, so a parameter you delete
  from the job keeps its last value. To turn something off, set it (`"DetailAmount": 0`).
- **Layers drawn in the wrong order.** Translucent layers of one system are sorted by distance,
  so a smoke quad can cover a flame. Give each renderer a `"SortOrderHint"`; higher draws later.
- **A translucent material on a mesh draws nothing until its shaders have compiled**, which the
  first time takes longer than the usual 8 s wait before a shot. Shoot later (20 s or more) after
  adding a master or using one on a mesh for the first time. A material that *failed* to compile
  draws the engine's grey checker instead; the reason is in the shot's log under
  `Failed to compile Material`.

## Mesh layers

```json
{"name": "Shell", "template": "SimpleSpriteBurst", "properties": {"bLocalSpace": true},
 "renderers": [{"remove": 0},
               {"add": "NiagaraMeshRendererProperties", "set": {
                  "Meshes": [{"mesh": {"refPath": "/Engine/BasicShapes/Sphere.Sphere"},
                              "scale": {"x": 1.25, "y": 1.25, "z": 1.25},
                              "rotation": {"pitch": -90, "yaw": 0, "roll": 0}}],
                  "bOverrideMaterials": true,
                  "OverrideMaterials": [{"explicitMat": {"refPath": "/Game/VFX/Materials/MI_X.MI_X"}}],
                  "bCastShadows": false, "SortOrderHint": 5}}],
 "modules": [ ]}
```

- Start from a sprite template, remove its renderer and add the mesh renderer; the sprite
  modules that remain (`InitializeParticle`, colour, dynamic parameters) work unchanged.
  `ScaleMeshSize` replaces `ScaleSpriteSize`.
- The stock shapes' UVs are split and mirrored, so a texture scrolled over the engine sphere
  shows seams. Use a mesh authored with clean UVs (effect packs ship rings, arcs and domes).
- A two-sided translucent closed mesh sorts triangle by triangle and shows blocky seams. The
  generated masters are two-sided, which suits cards and open meshes; for a closed shell use a
  single-sided material.
- When extending a master for meshes: the mesh-local position (`PreSkinnedPosition`) exists
  only in the vertex shader and must pass through a `VertexInterpolator`; a `ComponentMask`
  node's channel flags are not all off by default, so set all four.

## Going beyond the recipe

When an effect needs something the wrapper has no op for, extend `scripts/ue/vfx_job.py` rather
than working around it; `tool(name, payload)` calls any of the 46 system tools, and the recipe
ops are thin layers over them. Custom per-particle logic can go in an `{"hlsl": ...}` input or a
Set Parameters module. A whole custom module (Scratch Pad) cannot be authored from script; write
the HLSL and ask the user to paste it into a Scratch Pad module, then reference that module by
path from the recipe.
