# How a shipped effect pack is built

Contents: what was studied · the five findings · layer roles and their numbers · the single
card · the master material · how Niagara animates the material · swarm layers · ribbons, meshes,
decals, lights · timing and colour · variants from one system · the texture library · meshes ·
what to change in our own effects

This is a measured study of one commercial top-down combat effect pack on UE 5.8: 33 Niagara
systems making up 8 skills (ground slams, shockwaves, beams, domes, lightning, charge-ups), with
a dozen master materials, 203 material instances, 170 textures and 8 meshes. Every system was dumped
and every master read node by node (see "Studying an existing effect or pack" in `SKILL.md` to
repeat this on another pack). The numbers are from that one pack. Treat them as how one
professional team works, not as rules, but the pattern is the common one for stylized combat
effects. Names of the pack's own assets are left out on purpose: take the techniques.

## The five findings

1. **Most layers are one particle.** Of 361 emitters, the largest group (104) is a burst of
   exactly one sprite: a single quad, typically 4 to 17 metres across, that lives for under a
   second. Add the meshes, decals and lights and 147 layers are a single particle. One-burst
   swarms (sparks, debris, dust) are 50.
2. **The material does the animating, and Niagara holds the timeline.** That one quad is not
   static. Its texture slides across it, distorts, brightens and wipes away over the particle's
   life, driven by curves on dynamic material parameters. The master material contains no time
   or panner node at all: every motion is a function of particle age.
3. **Two master materials carry the pack.** A switch-driven translucent master has 115 of the
   203 instances and is on 132 emitters; a small sprite master has 46 instances and is on 154.
   Together that is about three quarters of everything drawn. New looks are new instances (textures,
   switches, a few scalars), almost never new graphs.
4. **Textures are plain greyscale ingredients.** Gradients with a torn edge, tiling noises,
   soft masks, a few shapes. Colour comes from the particle, and the texture's contrast is
   reshaped in the material. Nothing is a finished picture of an effect.
5. **An effect is about ten layers, started within a tenth of a second of each other,** each
   flashing bright and settling: the median system has 10 emitters (half have 7 to 14, the
   largest 26), and five in six layers start at time zero.

If an effect of ours looks amateur, check it against these before adding particles: it is
usually missing the big animated cards, not the small stuff.

## Layer roles and their numbers

| Role | Layers (of 361) | Particles | Lifetime: median (middle half) | Size | Mostly |
|---|---|---|---|---|---|
| Single card (sprite, burst of 1) | 104 | 1 | 0.7 s (0.3 to 1.6) | 400 to 1,700 cm, median 1,000 | CPU, local space |
| Sprite stream (spawn rate over a short window) | 98 | rate 7 to 5,000 for 0.2 to 0.5 s | 0.8 s (0.35 to 1.6) | 10 to 430 cm | GPU, world |
| Sprite swarm (one burst) | 50 | 15 to 5,000, median 35 | 1.2 s (0.65 to 2.5) | 15 to 560 cm | GPU, world |
| Ribbon band, ring or arc | 45 | 25 points (5 to 125) | 0.9 s (0.6 to 1.9) | width 300 to 1,500 cm | CPU, local |
| Mesh card (cylinder, dome, sphere, arc, helix) | 23 | 1 | 2 s (1.8 to 3) | mesh scale 1 to 5 | CPU, local |
| A few sprites (2 to 12) | 20 | 5 | 1 s (0.55 to 3.5) | 300 to 770 cm | either |
| Decal (ground crack, scorch) | 11 | 1 | 2.5 s (2 to 3) | | CPU |
| Light | 9 alone, 15 more as a second renderer | 1 | 0.5 s (0.35 to 0.6) | radius 180 to 450 cm | CPU |

350 of the 361 emitters are `Loop Behavior: Once`. GPU simulation is for the swarms and streams
(three quarters of them); single cards, ribbons, decals and lights are on CPU nearly always.
Every emitter but one has a `ScaleColor` module, 285 have `DynamicMaterialParameters`, 260
`ScaleSpriteSize` (twice as often on separate width and height curves as on one uniform
curve), 180 `ShapeLocation`, 142 `Drag`, 117 `CameraOffset`, 95 `GravityForce`, 56
`CurlNoiseForce`, 36 `Collision`.

## The single card

One sprite, `Spawn Count` 1, large, often lying on the ground. It is the body of the effect:
the shockwave disc, the ground glow, the energy pool, the flash.

- **Flat on the ground** when the camera is above: renderer `Alignment` and `FacingMode` set to
  custom, with `SpriteFacingAndAlignment` writing facing `(0, 0, 1)`. Camera-facing for flashes
  and glows.
- **Lifted off the surface** with a `Position Offset` of 5 to 15 cm, and a `CameraOffset` of 15
  to 90 cm so it does not z-fight or clip into the floor.
- **Size is typically 400 to 1,700 cm** (median about 1,000), far larger than it looks,
  because most of the card is transparent mask.
- **Size over life is usually non-uniform**: width and height on separate curves, for example X
  1.4 to 1.0 while Y goes 0.5 to 1.5 to 2.7. It stretches, it does not just grow.
- **Colour starts overdriven**: a colour multiplier curve from 10 to 45 at birth down to 1
  within the first 10 to 30 percent of life (see timing below).
- **Its material is animated by curves** (next two sections). This is where the look is.

A flash is the same thing with a soft glow or flare texture, 0.1 to 0.4 s of life and a
particle colour of 10 to 45.

## The master material

One translucent, unlit, two-sided master flagged for sprites, meshes and ribbons, with about 20
static switches. Instances override blend mode when needed (most stay translucent, a fifth are
additive, a few masked). What it can do, by how many of its 115 instances switch each on:

| Feature | Instances | What it is |
|---|---|---|
| Main texture with UV noise distortion | 110 | a tiling noise sampled with its own tile and offset, its red channel added to the main texture's UVs, scaled by a per-particle strength |
| Second "emissive" texture | 108 | a second tiling noise multiplied into the colour so the inside of the shape is never flat |
| Mask texture | 106 | a soft glow, gradient or shape multiplied into opacity: the card's overall silhouette |
| Clamp V (or U) on the main texture | 81 (20) | the main texture is not repeated in that direction, so it can slide on and off the card |
| Depth fade | 46 | soft where the card meets geometry; one instance inverts it to glow at the intersection |
| Refraction | 28 | a normal map or the noise drives refraction for heat and shock distortion |
| UV bias | 25 | `pow(uv + offset, power)` per axis: squashes the texture toward one end of the card |
| Polar UVs | 21 | the card's UVs become angle and radius, so a straight strip texture becomes a ring |
| View-angle falloff | 13 | `abs(dot(camera, normal)) ^ hardness`: fades mesh surfaces seen edge-on |
| Colour ramp | 9 | brightness looked up in a colour curve atlas, with hue shift and desaturation |
| Dithered opacity mask | 4 | for masked instances |

Things worth copying exactly:

- **Tile and offset as one vector per texture.** Each texture has a `(tileU, tileV, offsetU,
  offsetV)` vector parameter. Static placement lives there; motion comes from the particle.
- **Core and base contrast.** Every texture read goes through
  `pow(x, hardness) * coreStrength + x * baseStrength`. One greyscale texture then gives a wide
  soft body (base) and a tight hot centre (core) with independent strengths. Opacity and
  emissive get separate copies, so a shape can be faint but glow hard in the middle. Typical
  instance values: opacity core strength 1, base 0.1; emissive core strength 8, hardness 1.8.
- **Exposure compensation.** Emissive is divided by the eye-adaptation value, so an effect is
  as bright in a dark cave as in daylight instead of blowing out when the camera has adapted.
- **No time in the material.** Because every offset is a dynamic parameter, an effect pauses,
  slows and replays exactly with its particle, and two copies never drift.

The dynamic parameters, four vectors:

| Slot | x | y | z | w |
|---|---|---|---|---|
| 0 | main texture offset U | main texture offset V | distortion strength | second distortion strength |
| 1 | noise offset U | noise offset V | second noise offset U | second noise offset V |
| 2 | emissive texture offset U | emissive texture offset V | emissive distortion strength | extra emissive distortion |
| 3 | | | | refraction strength (index of refraction) |

The other masters are small and each does one job: a plain sprite master (texture, core and
base, optional second texture, particle colour); a lit masked one for rock debris (base colour,
normal, optional dissolve); a lit translucent smoke flipbook with a normal map whose frame comes
from a dynamic parameter; a deferred decal with base colour, normal, roughness and emissive
cracks; a mesh aura that glows where the mesh meets the ground (one minus depth fade) and at
its rim (fresnel times noise); a refraction-only material; a masked lightning one.

## How Niagara animates the material

284 of the 361 emitters drive dynamic material parameters. Which values are driven by a curve
over the particle's life, and how:

| Parameter | Set in | Of those, on a curve | Typical curve |
|---|---|---|---|
| Main texture offset V (slot 0 y) | 182 emitters | 103 | travels about one texture length (median 1.15): for example -0.53 at birth, 0.1 at 20 percent of life, 0.62 at death |
| Main texture offset U (slot 0 x) | 167 | 88 | travel about 0.9, same shape |
| Distortion strength (slot 0 z) | 213 | 71 | small: travel 0.15, or a constant between -0.2 and 0.7 |
| Noise offset V (slot 1 y) | 170 | 86 | drifts slowly: travel about 0.1 over the life |
| Emissive offset V (slot 2 y) | 145 | 84 | travel 0.3 to 1.0 |
| Refraction (slot 3 w) | 86 | 59 | 2 at birth, about 1.3 at 40 percent, 1 (none) at death |

Nearly every one of these curves has its second key at **20 percent of life**: the texture
moves fast for the first fifth, then eases. That one habit is most of the "snap" in the pack.

The moves this buys:

- **The wipe.** Main texture = a gradient with a torn leading edge, clamped in V. Curve offset
  V from below 0 to above 0.5 and the shape sweeps onto the card, across it and off the far
  side, with the torn edge leading. Used for shockwave fronts, energy sweeps, slashes, beams.
- **The expanding ring.** The same, with polar UVs: V is now radius, so the gradient strip is a
  ring and the offset curve makes it expand. A ring texture is never scaled up; the card stays
  the same size and the ring travels across it.
- **The living surface.** Offset the distortion noise slowly (travel 0.1) while the main
  texture wipes: edges writhe instead of sliding rigidly.
- **Tapered shapes.** UV bias with a power of 2 to 3.5 on V squeezes the texture toward one
  end of a ribbon or mesh, so a band is thick at the source and thin at the tip.
- **Shock distortion.** A refraction-only layer whose strength falls from 2 to 1 over the first
  40 percent of life: a visible warp at the instant of impact that is gone before it is noticed.

## Swarm layers

The three swarm types recur in most systems with nearly the same setup.

**Sparks** (the most common swarm): sprite, `VelocityAligned`, a 2x2 or 3x3 sheet with a random
frame per particle; 30 to 500 in a burst or 150 to 5,000 per second for 0.2 to 0.5 s; born on
the surface of a cylinder or sphere (`ShapeLocation`, surface only) and thrown along the shape's
normal at 240 to 1,300 cm/s plus an upward push of 200 to 350; size 5 to 15 cm; life 0.3 to 4 s.
Size over life is non-uniform, long at birth and collapsing: length 7 to 3.5 to 0.65, width 2
to 1 to 0. Light gravity (-70 to -470), `CurlNoiseForce` at strength 400 to 1,800 and frequency
8 to 15, and drag from a curve that falls from 1 to 0 so sparks brake hard then coast. Colour 5
to 15 times overdriven.

**Debris**: lit masked sprites from a 3x3 sheet of rock chips with a normal map (some effects
use real mesh chips instead); 15 to 50 per burst; size 5 to 65 cm; life 2 to 5 s; thrown at 900
to 1,500 cm/s plus 800 upward; gravity -490 to -980, drag 0.25; **collision** on, with
restitution and friction each random between 0.15 and 0.5; spin rate proportional to speed,
falling over life; scale holds until 80 percent of life then drops to zero.

**Dust**: lit translucent sprites playing an 8x8 simulated smoke flipbook with a matching normal
map, the frame driven from a dynamic parameter; 25 to 45 per burst, started 0.05 to 0.6 s late;
size 600 to 650 cm growing 0.44 to 1.26; life 1.4 to 5 s; grey at about 0.57 alpha; drag from a
curve; `SortOrderHint` 1 so it sits in front of the ground cards.

## Ribbons, meshes, decals, lights

- **Ribbon ring.** 10 to 50 particles placed evenly round a cylinder (`ShapeLocation` with the
  distribution set to direct and the position taken from the particle's index), each given a
  velocity along the shape normal, so the ring expands as one band. Ribbon facing is set per
  particle from the shape normal. Width 400 to 1,500 cm, scaled over life (0.4 to 1.5 to 4). The
  band uses the same master, with a wipe across its width.
- **Slash arc.** The melee swing in this pack is a ribbon, not a mesh and not a trail that
  follows a weapon. 25 to 50 points are placed along part of a cylinder's circumference: the
  position round it is the particle's index times a `User.Degree` parameter, plus a
  `User.offset`, at a `User.Radius`, with `User.Reverse` flipping the direction. Ribbon facing
  is the shape normal, so the band stands like a blade's sweep. Nothing moves: the main texture
  wipes along the band (offset from -1.7 to 0.15 at 17 percent of life, then to 0.44), and both
  the colour and the alpha curves are indexed by position along the ribbon as well as by age, so
  the arc is brightest in the middle and gone at both ends. One system serves every swing angle
  and direction. Sparks for the same swing are born on the same arc, thrown along its tangent
  by a small custom module, then pulled round by a `VortexForce`.
- **Mesh card.** One particle, local space, rendering a simple mesh: an open cylinder (a wall of
  energy), a half sphere (a dome), an arc (a slash), a helix (a spiral). `ScaleMeshSize` on a
  vector curve grows it, often squashed on one axis (Z from 0.12 to 1.25 while X and Y shrink
  from 1.25 to 0.4). The master's texture scrolls up or round it by the same offset curves; the
  view-angle falloff hides the edge-on surfaces. Several meshes are stacked with different
  textures and a `SortOrderHint` each (-5 for the aura behind, 2 for the shell in front).
- **Decal.** `NiagaraDecalRendererProperties`, one particle, life 2 to 7 s. The module
  `InitialDecalOrientation` points it at the ground with a random rotation; `Particles.DecalSize`
  and `Particles.DecalFade` are set directly, the fade from a curve. It leaves the crack or
  scorch that outlasts everything else.
- **Light.** One particle, life 0.35 to 0.6 s, `Particles.LightRadius` 180 to 450, colour
  multiplier falling 1 to 0.2 to 0. Sometimes added as a second renderer on a flash emitter.
- **Several renderers on one emitter.** A core orb is one particle with three or four sprite
  renderers, each bound to its own colour and size attributes (set with Set Parameters modules):
  dark centre, bright rim, flare, ground glow, all moving as one.
- **Trails that follow a leader.** A one-particle "leader" emitter flies along a path;
  `SpawnParticlesFromOtherEmitter` and `SampleParticlesFromOtherEmitter` on other emitters shed
  sparks and debris from wherever it is.

## Timing and colour

- **Stagger.** 301 of 361 layers start at 0. The rest are held back, half of them by 0.07 to
  0.11 s (`Spawn Time` on the burst, or `Loop Delay`): the dust, the second ring, the late
  flash. A second beat, when there is one, comes at 0.5 to 1.0 s.
- **Flash-in.** Of 72 colour-multiplier curves over life, the peak is a median of 6 (a quarter
  reach 15 or more, the highest 60), it sits at birth, and the curve ends at 0 or 1. A common
  shape: 45 at birth, 1 by 10 percent of life.
- **Fade.** Alpha starts full and fades out in 195 of 241 curves. Only 22 fade in first. Things
  appear instantly and leave gradually.
- **Brightness lives in the particle colour**, not the material: particle colours of 5 to 45
  are normal for flashes and sparks, about 1 for ground cards, 0.24 grey for dust.

## Variants from one system

21 of the 33 systems expose `User.PowerMode` (a bool), 9 `User.Color`, and the slash arcs
`User.Radius`, `User.Degree` and `User.Reverse`. Counts, lifetimes, sizes, radii
and colours are each wrapped in a "make value from bool" dynamic input with a weak and a strong
value (30 or 250 sparks; radius 511 or 886; a cyan or a violet). One system is both the normal
and the empowered skill. Do the same with user parameters whenever a skill has tiers.

## The texture library

170 textures, every one set to wrap, most greyscale and reused across dozens of instances.

| Family | Count | What they are | Used as |
|---|---|---|---|
| Tiling noise | 33 (plus 7 normal maps) | cloud, caustic web, cells, streaks, electric filaments, stars; 128 to 2,048 | distortion, emissive detail, refraction |
| Gradient strips | 18 | a vertical falloff with a torn, wispy or streaked leading edge; a few plain lines, some only 8 px wide | the main texture for wipes and rings; masks |
| Shapes and wisps | 25 | flame tongues, smoke wisps, soft cones, shard sheets, lightning strips | main texture; sprite sheets |
| Glows and masks | 7 | radial falloffs, soft ovals | masks, flashes |
| Flares | 11 | stars, streaks, lens rings, some with colour | flashes |
| Rings and hits | 7 | rings, radial bursts | impact flashes |
| Ground decals | 36 | crack sets: base colour, normal, packed roughness and emissive, height | decals |
| Flipbooks | 7 | 8x8 simulated smoke with normals, 4,096 px | dust |
| Trails | 4 | a bright edge with a long falloff | ribbons |

The two slots that matter most are filled from two families: the main texture from gradient
strips, lines and shapes (89 of 115 instances), the mask from glows and gradients (92 of 115).
One noise fills the emissive slot in 72 instances and another the distortion slot in 43: a
whole pack leans on two or three good tiling noises.

## Meshes

Eight, all simple and low: an open cylinder and a half sphere 350 cm across with clean
cylindrical UVs so a texture scrolls up them without seams, a quarter arc, two helix bands, a
flat irregular disc, two rock chips. 200 to 1,700 triangles each. The shape is only a surface
to scroll a texture over.

## What to change in our own effects

- **Start from cards, not particles.** Lay out the two to five big single-quad layers first
  (ground disc, ring, flash, glow), give each a material animation, and only then add sparks,
  debris and dust on top.
- **Animate with offset curves.** Slide a clamped gradient across a card or ribbon with a curve
  on a dynamic parameter, key at 20 percent of life. The `card_alpha` and `card_add` masters are
  built for this (offset on `Index 0 Param 3` and `4`); the flow masters scroll by time instead,
  which is right for something that burns continuously and wrong for a one-shot.
- **Overdrive the first tenth.** A colour multiplier curve from 10 or more down to 1 on every
  layer, alpha full at birth.
- **Reuse a few noises everywhere** and reshape contrast per instance, instead of generating a
  finished texture per effect.
- **Stagger by 0.05 to 0.1 s**, not more, and put each layer's `SortOrderHint` on purpose.
- **Offer tiers through user parameters** instead of duplicate systems.

The card masters now cover clamp with offset, polar UVs, the core and base contrast pair, a
mask slot and UV bias. Still missing next to this pack's master: exposure compensation,
view-angle falloff for meshes, refraction, a second distortion layer. A decal renderer recipe
and a lit flipbook smoke master are also missing.
