# Meridian · Anime character rendering

![Rowan reaching into an arc of stars above the planet](docs/previews/rowan-orbit.webp)

**Vesper, Aurelia and Rowan** in Blender and Unity 6. Meridian is a custom Scriptable Render Pipeline for cel shading, coloured hair highlights, prismatic accessories and atmospheric lighting. Group shots show the cast in that order. Each character wears her original outfit.

[Rebuild the scenes](docs/PIPELINE.md) · [Shaders and runtime](Unity/Assets/Meridian) · [Blender tools](pipeline) · [Scenes and materials](Unity/Assets/Showcase) · [Measurements](docs/verification)

![Vesper with silver bangs, Aurelia with an asymmetric blonde fringe and Rowan with red twin tails](docs/previews/portraits.webp)

## Fingertip contact · 软Q

![Unity player close-ups of the fingers pressing, moving along the thigh and lifting away](docs/previews/thigh-touch-softq.webp)

Watch the silhouette just below the fingertips. As the fingers move, the surface dips under the pads and rises around them. On release, the edge springs back and settles. The Windows player evaluates the moving glove or hand against the thigh on each frame. The close-ups show the same action on Vesper’s fitted suit, Aurelia’s leg and Rowan’s thigh below the shorts.

<details>
<summary>Blender capture and contact checks</summary>

![Blender Workbench close-ups of the contact and release on the three original meshes](docs/previews/blender-thigh-softq.webp)

Each take runs for 72 frames at 30 fps. Blender records the result as editable shape keys. Unity displaces the skinned mesh at runtime. [Contact measurements](docs/verification/contact.csv) report the peak indentation, surrounding rise, rebound and nearest fingertip gap during contact. The [solver notes](docs/PIPELINE.md#fingertip-contact) describe the local volume estimate and its limits.

</details>

## The orbital pose

Each character has her own wrist target. One hand rests near the clasp while the other reaches toward the lens. The rolled camera keeps the planet on the left and the star field, orbital ticks and trails on the right.

![Vesper against the planet with her constellation cape](docs/previews/vesper-orbit.webp)

![Aurelia and her red heart clasp against the orbital rings](docs/previews/aurelia-orbit.webp)

## Original outfits and materials

![Vesper, Aurelia and Rowan in full-length studio shots](docs/previews/full-length.webp)

A cel ramp defines the shadow edge. A GGX lobe picks out Vesper’s armour, Aurelia’s suit and Rowan’s metal clasps. The broader satin reflection and iridescent sheen follow the existing cape folds, ribbons and sleeve frills.

![Front and back views of the fabric, clasps and drape](docs/previews/fabric.webp)

<details>
<summary>Source outfits, refined models and turnarounds</summary>

The first row shows the source exports. The second shows the refined models at the same scale. The build verifies each mesh name against its source.

![Original and refined outfits at rest](docs/previews/outfit-comparison.webp)

![Three-quarter, side and rear views of the cast](docs/previews/fitting.webp)

</details>

## Eyes, hair and gem fire

The first row shows the iris behind the corneal reflection. The second shows the four-colour highlight across the hair. The third shows the original star, heart and open gold clasp.

![Crystalline eyes, chromatic hair highlights and prismatic clasps](docs/previews/materials.webp)

The light stays fixed as the camera moves. Three refraction samples split the colours inside each motif. A mask keeps the centre of Rowan’s gold ring open.

![View-dependent glints and dispersion on each clasp](docs/previews/fire.webp)

<details>
<summary>Strand direction and colour bands</summary>

The upper row encodes the strand directions as RGB. The lower row shows the corresponding highlights. A second direction stored on the mesh helps the shader resolve mirrored UVs and fine tips.

![Strand vectors and corresponding lit hair in a turn](docs/previews/flow.webp)

</details>

## Lighting and weather

![Rain streaks, sunlight with flare and sunset embers](docs/previews/weather.webp)

Each row keeps the portrait framing fixed. The presets run from neutral studio through night rain and blue daylight to sunset.

![The three characters in four lighting presets](docs/previews/lighting.webp)

The columns add a cyan rim, warm fill and local fog to the key light. Each material has its own light reception control. Painted irises have a separate eye control within the face material.

![Key alone followed by rim, fill and fog](docs/previews/light-controls.webp)

## Crouch, hands and skin

![Crouch in three-quarter, front and side views](docs/previews/deformation.webp)

The elbows follow the bend between shoulder and wrist. Three helpers distribute twist along each forearm. The fingers curve progressively from index to little finger. The closer views show the wrist profile and knuckles under a soft skin ramp and a broad highlight.

![Elbow, forearm and hand silhouettes during two bends](docs/previews/arm-detail.webp)

The upper row shows the hip fold during a crouch. The lower row shows one leg lifted. The same joint angle drives the contour correction and the clearance for Rowan’s original hip ties.

![Hip and upper-thigh contour close-ups and a high leg lift](docs/previews/flexion.webp)

<details>
<summary>Hand close-ups from both sides</summary>

![Open, pointing, closed, reaching and relaxed hands](docs/previews/hands.webp)

![Point, fist, reach, collar contact and relaxed fingers from the palm side](docs/previews/palms.webp)

</details>

## Secondary motion

Two knee bends slow to a stop. Watch the shoulders, hips, hair and capes settle at different rates. The Windows player and Blender Workbench each show 96 frames over 3.2 seconds. The [region measurements](docs/verification/response.csv) cover the chest, thigh and hip helpers and Rowan’s puff sleeves.

![Knee bends and settling in the Unity player](docs/previews/player-response.webp)

![Blender rigs performing the same two bends and hold](docs/previews/blender-response.webp)

| Vesper | Aurelia | Rowan |
| --- | --- | --- |
| ![Vesper’s bob and cape](docs/previews/vesper-motion.webp) | ![Aurelia’s fringe, straps and tail](docs/previews/aurelia-motion.webp) | ![Rowan’s twin tails, cape and ribbons](docs/previews/rowan-motion.webp) |

Capsules around the head, neck, torso, arms, hips and legs constrain the chains as the body turns. The second set of views comes from an orbiting camera in the Windows player.

![Three samples from each continuous simulation](docs/previews/motion.webp)

![Player orbit showing the back straps, hip ties and hems](docs/previews/player.webp)

## Blender refinement and expressions

The upper row shows the source faces with an unlit material pass. The lower row uses the refined meshes and studio shader at the same camera scale. The [character reports](docs/verification) separate the mesh and rig changes.

![Source and refined faces with matching orthographic framing](docs/previews/model-comparison.webp)

![Blender rigs with cyan deform bones, gold fingers and orange secondary chains](docs/previews/blender-rigs.webp)

<details>
<summary>Expression sheets</summary>

The top row reads neutral, A, I, U, E, O and blink. The lower row reads wink, smile, happy, sad, shy with blush, surprise and side gaze. Aurelia’s fringe covers one eye, so her blink and wink look similar from the front.

![Vesper facial expressions](docs/previews/vesper-face.webp)

![Aurelia facial expressions](docs/previews/aurelia-face.webp)

![Rowan facial expressions](docs/previews/rowan-face.webp)

</details>

<details>
<summary>Packed texture maps</summary>

The top row shows world normals, position and bent normals. The lower row shows tangent normals, hair flow and the two-sided face shadow field. See the [packing table](docs/PIPELINE.md#map-packing) for the alpha channels.

![Six diagnostic texture maps](docs/previews/maps.webp)

</details>

## Build and inspect

**Rebuilding requires the three local character projects.** The repository includes the code, import settings, scenes, prefabs, materials and compressed gallery. Keep Unity closed during generation.

```powershell
.\pipeline\showcase.ps1
.\pipeline\verify-clean.ps1
```

The [build guide](docs/PIPELINE.md) lists the inputs and path overrides. Open a scene under `Unity/Assets/Showcase` and press Play, or launch the generated Windows player. Use **1–3** to switch characters, **Space** for automatic cuts, **P** to cycle poses including the thigh press, **E** for expressions, **F** for framing and **L** for lighting.

| Character and audit | Source triangles | Refined triangles | Bones | Spring links | Humanoid |
| --- | ---: | ---: | ---: | ---: | --- |
| [Vesper](docs/verification/Vesper.json) | 95,404 | 123,598 | 124 | 38 | Valid |
| [Aurelia](docs/verification/Aurelia.json) | 105,953 | 144,673 | 113 | 33 | Valid |
| [Rowan](docs/verification/Rowan.json) | 208,480 | 172,787 | 336 | 156 | Valid |

The [Windows benchmark](docs/verification/summary.csv) renders one character at 1920 × 1080 with 4× MSAA and GPU readback. The [cold-import check](docs/verification/reload.csv) reopens the saved scenes in a fresh Unity project. The [validation notes](docs/PIPELINE.md#validation-and-limits) explain which surfaces the contact tests cover, including existing seam and attachment overlaps. New animation clips need their own contact checks.
