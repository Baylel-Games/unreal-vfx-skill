# How a shipped fire trail is built, and why cards on a path look fake

Contents: the fan problem · anatomy of a shipped sword trail · the ribbon and its erosion ·
procedural masked flames · the accent layers · what to copy · effects carried by a projectile

Measured from a commercial fire and lava effect pack (one sword-trail system: four emitters, three
materials) and from a hand-made trail that had the problem this file is about. Read it before
building anything that follows a moving emitter: a weapon trail, a projectile's wake, a dash
streak. The numbers are that pack's, given as a place to start, not as rules.

## The fan problem

A trail built from separate aligned cards looks right on a straight path seen from the side, and
wrong everywhere else. The user's words for it: "a set of same length lines slowly rotated".

It comes from four things together, each harmless alone:

- **Each card is straight and aligned to the emitter's heading at birth.** A card cannot bend, so
  on a curve every card is a tangent line.
- **Cards are born at even spacing** (Spawn Per Unit), so each tangent is turned from the last by
  the same small angle. That regular turn is the fan.
- **The cards are nearly identical.** A size or lifetime range of plus or minus 15 percent reads as
  "the same".
- **They never turn after birth,** so the fan persists until it fades.

A cone-jet emitter (cards pinned at one end near the head, tipped outward at a random angle round
the flight line, flying outward as they age) makes the related "fountain" or "broom": a spray of
spikes from one point. Long narrow cards with a streaky texture are read as lines whatever their
colour.

What helps, weakest to strongest:

1. Widen the ranges until cards differ at a glance: length 0.4x to 1.6x, lifetime the same,
   start point scattered along the path. Hides the regularity; the cards are still straight.
2. Shorter and more numerous cards. A curve made of short pieces looks curved.
3. Tilting cards off the line breaks the fan but **widens the cone**: with long cards it trades a
   fan for a fountain. Keep tilt small (under 10 degrees) unless the cards are short.
4. **Make the body a ribbon** and keep cards only as small accents. This is the fix; the rest
   are ways of living without it.

Check a trail on a curved path facing the camera before calling it done (in a shot config, a
`swing` about the `roll` axis with a vertical `arm`). A `yaw` swing seen from the front is a
straight line on screen and hides all of this.

## Anatomy of a shipped sword trail

| Layer | Renderer | Rate, life | Size | Blend, shading |
|---|---|---|---|---|
| Body | ribbon, flat plane, facing from a custom side vector | one point per frame, 0.5 s | 90 cm wide | translucent, lit |
| Flames | sprites spawned across the blade's width | 60/s, 0.45 s | 40 to 50 by 80 to 100 cm | masked, unlit |
| Droplets | sprites with a liquid normal map | 50/s, 0.4 to 0.6 s | 75 to 110 cm | masked, lit |
| Debris | tiny stone sprites | 50/s, 0.6 to 0.9 s | 10 to 20 cm | masked, lit |

All four are GPU, world space, and loop once for a duration set by a user parameter. Every value
a designer would touch is a user parameter: width, lifetimes, colours, spawn rates, scales and a
hue shift, so one system serves every weapon.

## The ribbon and its erosion

- **One point per frame** (Spawn Per Frame), not per distance: a fast swing gets long segments,
  and tessellation smooths them. Width and lifetime are user parameters.
- **The texture is data, not a picture.** One texture carries a height map in one channel and
  other masks in the rest (it looks wrong, red and blue, when viewed as an image). The material
  never shows it directly.
- **Dissolve by height, not by alpha.** Opacity is `smoothstep(erosion, erosion + smoothness,
  height)`: as erosion rises the trail breaks up along the cracks of the height map. A soft band
  across the ribbon's width (`4 * v * (1 - v)`) feeds the same threshold, so the edges go first.
- **Three erosions added together**, all sent through dynamic material parameters:
  by particle age (-0.7 to 1 over the 0.5 s life), at the start of the effect (0.8 falling to 0 in
  the first 0.15 s, so a swing erodes in instead of popping on), and at the end (rising as the
  duration runs out).
- **Glow comes from two colour parameters on the material**, HDR (10 to 100 in red), blended along
  the ribbon by a second UV channel so the head is hotter. The particle's colour is not read at
  all; a Color module on such an emitter does nothing.
- **The ribbon's shape matters to the material.** The same emitter set to a thin tube shows as a
  dark wire: the width band and the erosion were tuned for a flat plane about 90 cm wide.

## Procedural masked flames

The flame material has no flame texture. Each sprite is built in the shader:

- **Shape:** a sphere mask on the quad's UVs, pulled into a teardrop by offsetting V by a function
  of V. It falls to zero well inside the quad, so the rectangle can never show.
- **Breakup:** a tiling noise, scrolled at a per-particle speed, eats the shape through a
  smoothstep whose threshold is an erosion dynamic parameter (0.5, down to 0.1 at 35 percent of
  life, up to 1 at the end: it opens, then burns away).
- **Colour from temperature:** the eroded value times a temperature goes through the engine's
  black-body node, so every flame is white-yellow in its core and red at its edge from one number,
  with no colour texture and no colour curve. A hue shift afterwards gives other elements.
- **Masked with dithering,** not translucent: no sorting between overlapping flames, cheap, and a
  crisper, more stylized edge than soft additive cards. Temporal anti-aliasing softens the dither.
- **Per-particle variation** through dynamic parameters, each times a random 0.8 to 1.2: opacity
  smoothness, colour boost, texture scale.

And in Niagara:

- Small, many, brief: 60 a second, under half a second, under a metre. No one flame is on screen
  long enough or large enough to be read.
- Size grows from half width and a fifth of the height.
- Camera Offset pushes each sprite toward the camera as it ages, so flames do not sink into the
  blade or the floor.
- Alignment eases toward the reverse of the particle's velocity rather than being fixed at birth.
- Noise scroll speed accumulates from the emitter's speed: the faster the swing, the faster the
  flames lick.

## The accent layers

- **Droplets:** lit, masked sprites with a normal map and low roughness, so scene lights make them
  look wet. Gravity -500, random rotation, shape eroded the same way as the flames.
- **Debris:** a cone burst at 1,000 cm/s plus a random 100 to 200, gravity -900, drag, and GPU
  collision with restitution 0.5 so chips bounce. Sprite rotation stops when a chip has collided.

## What to copy

- Body of any trail: a ribbon, dissolved by a height map, eroding in and out.
- Flames: procedural, masked, small and short-lived, coloured by temperature.
- Erosion with a soft threshold instead of fading alpha, everywhere.
- Every tunable as a user parameter.

The generated card masters cover the ribbon's dissolve (Erode, a mask, a noise) but not the
black-body colour, the dithered mask or lit droplets; those need a master of their own.

## Effects carried by a projectile

Found while putting a trail effect on a fast projectile:

- **Spawn Per Unit has a speed limit.** Its Max Movement Threshold is cm per second, there to
  ignore teleports. An effect tuned on a 1,200 cm/s test lane spawned nothing at 3,500 cm/s, with
  the system active and no error. Raise the threshold above the fastest carrier.
- **Spacing is per distance, so density scales with speed.** Three times the speed lays three
  times the particles per second.
- **The gameplay camera looks down the flight path.** An effect tuned from the side is seen end
  on: aligned cards go thin, and the first metre of the trail fills the screen. Start the effect a
  metre or more ahead of the hand, and include a camera-facing layer.
- **Attached to a hand for a punch** the same effect draws a wall of fire sized by the fist's arc,
  not by the effect: a trail effect wants a carrier that travels.
