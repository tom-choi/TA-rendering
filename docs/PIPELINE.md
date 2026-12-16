# Building and reviewing Meridian

## Inputs

Run the commands from the repository root on Windows with a licensed Unity Editor, Windows build support and graphics enabled. The tested tools were Blender 5.2.3 LTS, Unity 6000.2.7f2 on Direct3D 11, Python 3.11.9 and FFmpeg 7.1.1 with libwebp and SSIM. Blender supplies NumPy and its FBX exporter. The build uses only the host Python standard library.

Meridian is an independent forward Scriptable Render Pipeline. This project uses its own shaders, rigs, effects and spring solvers. It has no dependency on DanbaidongRP, Auto-Rig Pro, a VRM plug-in or a commercial dynamics package.

The following inputs must be present under the projects root. The aliases below also name the generated folders, Unity scenes and reports.

| Alias | Source relative to the projects root |
| --- | --- |
| Vesper | `2a21c772-1480-4777-80c8-1a46938c4253/work/character.blend` |
| Aurelia | `94322cc8-3a51-4dd5-8f94-44ba7ed37099/exports/toon-lookdev/golden-toon.blend` |
| Rowan | `fdd9c927-b98a-417f-8c87-63078b88f870/exports/avatar.blend` |

Keep each project's original texture files and directory structure. The comparisons used the head and body views in each project's `images` directory, plus Vesper's three-view drawings.

## Rebuild

Close the Unity project first. [The entry point](../pipeline/showcase.ps1) has defaults for the original workstation. Override them as necessary.

```powershell
$editor = 'D:\UnityGame\6000.2.7f2\Editor\Unity.exe'
.\pipeline\showcase.ps1 -Projects 'D:\github\charakuru-1.0.3-2026-10-08T04-28-42-404Z\projects' -Blender 'D:\Blenders\blender-5.2.3-windows-x64\blender.exe' -Unity $editor
.\pipeline\verify-clean.ps1 -Unity $editor
```

1. The build reads each source twice, first for a neutral baseline export and then for refinement, BVH bakes and the rigged FBX. The source file is never a save target.
2. Blender reopens the saved rigs, evaluates drivers, runs the motion tests and draws the rig plates. An independent pass checks body weights and finger ownership.
3. [Local asset IDs](../pipeline/local-guids.json) and the [importer templates](../pipeline/importers) restore the references used by the committed YAML before the first Unity launch. A GUID-only metadata stub can change texture shape, model subasset IDs and Humanoid mapping. Conflicting existing IDs cause a stop to protect the local project.
4. Unity captures the baseline, generates materials, renders the gallery, validates the avatars, writes the prefabs and scenes, and builds the standalone player. The player benchmark runs before encoding the WebPs and collecting reports.
5. The separate clean check copies the project into a new ignored folder, excludes the Library and generated local metadata, restores the import settings, opens the serialized scenes directly and compares three fresh captures. It does not call the material factory. It retains the import log, captures and validation CSV under `.local-ref/work/reload/` and removes its disposable project on success. A failed import keeps its files for diagnosis.

Use `-SkipBlender` after a completed export to repeat validation, rendering and packaging. If an interrupted run already finished the Blender tests and `Proof.Baseline`, use `-ResumeGallery` to resume with the Unity gallery and player. This reuses the local Blender captures and baseline images, so run the full build after editing the source meshes or poses.

Use `-SkipPlayer` to update the editor scenes and gallery only. Standalone measurements then remain from the last full player run. A single model can be rebuilt with `.\pipeline\build.ps1 -Character 2`. Omit `-NoBake` after changing geometry or UVs. To regenerate the baseline export separately, use `-Baseline`.

The scripts regenerate files in the output folders. Preserve any manual variations separately. If replacing source assets or changing their names, update the source list, eye landmarks, contact profile, map bindings and Humanoid mapping together. Maintainers can run `python pipeline/identities.py --record` on a validated import to synchronize the FBX metadata and ID registry with the YAML.

| Location | Contents |
| --- | --- |
| `.local-ref/work/<name>/<name>.blend` | Editable neutral mesh, shape keys, controls and spring script |
| `.local-ref/work/<name>/motion.blend` | Editable three-second action and rig controls |
| `.local-ref/work/<name>/settle.blend` | Two knee bends and a long hold at 30 fps, with the rig and both solvers embedded |
| `.local-ref/work/<name>/thigh-touch.blend` | Scrubbable 72-frame contact take with local shape keys and an animated camera |
| `.local-ref/work/<name>/bakes/` | Full packed diagnostic maps per source surface |
| `Unity/Assets/Local/<name>/` | Local FBX, baseline FBX, source paint, baked masks, shadow field and flow |
| [Showcase](../Unity/Assets/Showcase) | Three scenes, connected prefabs, 25 character materials, two background materials, six light presets and the SRP asset |
| `%LOCALAPPDATA%\TA-rendering\Player\Meridian.exe` | Standalone build, overridable with `-PlayerDir` |
| `.local-ref/work/playback/` | Player log, raw timings and standalone captures |
| [Previews](previews) and [verification](verification) | Web gallery and compact evidence included in Git |

## Character changes

[Refinement](../pipeline/refine.py) operates in metres with a neutral armature. It splits coarse hand edges, triangulates the affected surface, fits each joint to the local digit cross-section and realigns roll. The weight pass blends adjacent phalanges into the palm, removes wrong-side contributions, distributes forearm twist between three helpers per arm and keeps the four strongest valid weights. It preserves the existing torso proportions, hand sizes and character-specific asymmetry.

| Change | Vesper | Aurelia | Rowan |
| --- | ---: | ---: | ---: |
| Hand edges split | 1,565 | 1,331 | 1,448 |
| Body vertices corrected for side | 260 | 484 | 17 |
| Coincident hip and thigh border points joined | 61 | 102 | 71 |
| Remaining multi-digit webs repaired | 0 | 29 | 23 |
| Body slivers removed after triangulation | 0 | 20 | 2 |
| Bone count before → after | 108 → 124 | 97 → 113 | 318 → 336 |
| Distinct material names before → after | 5 → 5 | 8 → 7 | 18 → 13 |
| Original and final mesh objects | 4 | 6 | 14 |
| Collision capsules | 16 | 15 | 15 |
| Imported morph channels across meshes | 35 | 32 | 205 |

- **Vesper** retains the swept silhouette, crescent and constellation cape. The outer bob gains volume behind the fringe. A tapered cape profile and shallow folds reduce the flat lower edge. The shoulder wrap shares a smooth weight transition across its inner and outer folds. The neck follows the jaw without inheriting eye motion. A 32-triangle patch closes the gap beneath the chin along the existing UV seam. A luminance mask isolates the original chest star for glints.
- **Aurelia** keeps the asymmetric fringe, horns, markings and tail. The outer bob is fuller and the fringe clearance is adjusted on one side. A shared outline pass replaces the extra outline material. The red heart receives dispersion on the torso atlas. The loose straps clear the hips.
- **Rowan** keeps the antlers, twin tails, white cape and continuous mouth. Rear locks move behind the collar while the face-framing curls remain forward. Four missing lash UV sets are generated. Each upper lash follows the lid contour in its own morph. The exporter checks the mesh against the rest shape before writing the FBX. Six iris slots share one corrected UV layout and a layered iris shader. The 32 zero-area oral-cavity triangles at neutral are retained because every one opens under a facial morph.

[The build](../pipeline/build.py) checks that the original and final mesh names match and that each additional bone has weighted vertices. Cloth and clasp controls live on the source materials. `_Satin` changes the broad fibre lobe, `_Film` controls iridescent edge colour and `_Fire` controls prismatic highlights. The fabric stays opaque as drawn in the original artwork. Brightness and hue masks separate the painted star, heart and gold hardware from the underlying cloth.

[Contact profiles](../Unity/Assets/Meridian/Resources/Contacts.json) store endpoints and radii in millimetres in Blender bind space. Both solvers transform each capsule with its joint. The moving tips use 6 mm of extra clearance for hair and small ornaments or 12 mm for draped cloth, limited by the authored offset at embedded mounts. Each prediction preserves link length and applies an angular limit. Contact projection can exceed that soft limit up to a 28° safety stop. The tip of Aurelia’s tail has up to 36 mm of extra clearance. The six links across Rowan's cape share a smaller per-joint swing budget to reduce folding into the legs.

### Arms and skin

[Joint fitting](../pipeline/deform.py) aligns the upper arm, forearm and wrist rolls to the dorsal axis. It places a half-rotation helper at the elbow, feathers it over a 95 mm band and blends across the wrist over 63 mm. Three forearm helpers take one third, two thirds and all of the remaining twist. Blender uses dual-quaternion skinning on Body. Unity uses four-influence skinning with the elbow bisector and the roll helpers. Its arm solver shares 43% of requested roll with the upper arm, capped at 62°, and limits the residual forearm roll to 105°. It measures wrist bend from the forearm into the actual middle knuckle and caps it at 24° in the crouch, 42° for the reach and press and 31° otherwise.

Welded positions share a filtered shading normal where the surfaces face the same way. Three smoothing passes preserve sharp folds and bevels. [The shader](../Unity/Assets/Meridian/Look.hlsl) combines a wrapped body ramp with a broad highlight and uses baked thickness to modulate warm light near the shadow boundary. `_Skin` and `_Warmth` apply per material. The face retains its own shadow field. Paint masks protect eye detail and separate Aurelia’s exposed skin from her suit. Rowan’s Workbench renders cull reverse faces to avoid drawing the inner face and eye surfaces on top of their front faces.

### Pelvis, hip and knee

[Contour fitting](../pipeline/contours.py) joins matching atlas borders within 0.035 mm before subdivision. It retains UVs per face corner. The densest triangles lie on the outer thighs. Smoothing shares positions across chart splits, preserves the hard trim and limits hip displacement in the rest mesh to 3.8 mm. An independent radial adjustment restores forearm fullness above the wrist.

The pelvis-to-leg blend follows the depth of the fold. The rear surface rotates later than the front. Glute weights come from the pelvis contribution and thigh weights come from the upper leg, so secondary motion preserves the underlying joint split. Signed joint rotation drives four corrective shapes, one per hip and knee. An additional pair raises Rowan’s original loose hip ribbons clear of the thigh at large flexion angles. The [gallery](previews/flexion.webp) pairs a crouch with an 84° single-leg lift.

## Fingertip contact

[Pressure profiles](../Unity/Assets/Meridian/Resources/Pressure.json) set each left hand’s wrist path, palm orientation and phalanx angles. The trajectory supplies the hand motion. The evaluated mesh determines when and where the surface responds. Vesper’s frequency and damping ratio are 3.65 Hz and 0.39, Aurelia’s are 3.8 Hz and 0.41, and Rowan’s are 3.75 Hz and 0.38.

1. [Blender](../pipeline/pressure.py) and [Unity](../Unity/Assets/Meridian/PadContact.cs) project sampled hand vertices and the upper thigh into a local tangent frame. The innermost envelope of rounded pad samples sets a one-sided constraint with a 0.62 mm margin.
2. The displaced volume estimate integrates normal travel against projected triangle area. The surrounding band receives the same target volume with a 6 mm cap on its rise. The ratio in each report compares target volumes. It does not estimate the volume of the full character or guarantee conservation at each transient.
3. Each affected point follows a damped spring with an analytic time step. The loaded centre stays against the pads. The rim and released points can overshoot. Unity updates the displaced normals and sends compression and lift to the material through UV4 for contact shading.
4. [The Blender recorder](../pipeline/touch.py) keys the left arm and digits, evaluates each frame, and saves the contact shapes in a separate take. Open `thigh-touch.blend` and scrub frames 1–72. In Unity, select the **Touch** gesture with **P**. The player recomputes the post-skin deformation continuously, including between the recorded samples.
5. The recorder reopens each saved file, visits all 72 frames out of order and tests hand clearance and peak displacement against the original solve. It also loads the neutral rig and tests the corrective shapes at 84° hip and 102° knee flexion. To repeat these checks alone, run the following from the repository root.

```powershell
& 'D:\Blenders\blender-5.2.3-windows-x64\blender.exe' -b --factory-startup --disable-autoexec --python-exit-code 1 --python pipeline/touch.py -- --replay
```

The contact patch covers the left lateral hip and upper thigh with the leg upright. The cast uses the same system on fitted clothing and exposed surfaces. A different target limb or a moving leg needs a matching patch and moving coordinate frame. The solver is a surface approximation with a prescribed hand path. It does not model anatomical tissue layers or arbitrary two-way contact.

The [contact table](verification/contact.csv) reports both runs. The nearest distal vertex must be within 1 mm of a thigh triangle whenever the predicted indent exceeds 5 mm. A separate BVH test intersects the triangles of the whole hand with the thigh at every sample. The final offset must be under 0.02 mm. The largest per-frame difference in peak indentation between engines must be under 0.25 mm.

The character reports summarize the recorded takes in `blenderTouch` and `playerTouch`. The `replay` entry gives the maximum errors after scrubbing and the activation of each hip, knee and ribbon corrective. The detailed solver traces stay with the local captures.

## Damped secondary motion

[Blender](../pipeline/compliance.py) and [Unity](../Unity/Assets/Meridian/Compliance.cs) read the same [profiles](../Unity/Assets/Meridian/Resources/Compliance.json). Each paired region takes a fraction of the change in anchor velocity as an impulse. The exact underdamped spring solution advances the displacement and velocity over the step. An ellipsoid in the moving parent frame limits displacement and clips outward velocity at its boundary. The inward limit at the ribs is smaller. The vertical scale is offset-dependent and each transverse scale is its inverse square root, preserving the helper transform’s volume. The breast tip follows a 27 per second low-pass filter with a 42% contribution. Fitted cloth and skin use the same spatial falloff. Rowan’s existing sleeves have separate controls.

| Region | Frequency in Hz | Damping ratio | Impulse gain | Travel in mm, lateral / outward / vertical | Inward stop in mm |
| --- | ---: | ---: | ---: | --- | ---: |
| Vesper chest | 3.15 | 0.52 | 0.46 | 4 / 4 / 7 | 2.3 |
| Vesper hip | 3.60 | 0.53 | 0.34 | 4 / 5 / 6 | 3 |
| Vesper thigh | 3.75 | 0.56 | 0.29 | 3 / 4 / 4 | 2.5 |
| Aurelia chest | 2.65 | 0.46 | 0.52 | 6 / 6 / 10 | 3.5 |
| Aurelia hip | 3.08 | 0.53 | 0.34 | 4 / 5 / 6 | 3 |
| Aurelia thigh | 3.30 | 0.50 | 0.39 | 4 / 6 / 6 | 3.5 |
| Rowan chest | 2.96 | 0.53 | 0.42 | 4 / 4 / 7 | 2.5 |
| Rowan hip | 3.32 | 0.53 | 0.34 | 4 / 5 / 6 | 3 |
| Rowan thigh | 3.45 | 0.52 | 0.33 | 3 / 5 / 5 | 3 |
| Rowan sleeve | 3.40 | 0.48 | 0.22 | 4 / 4 / 5 | 3 |

The 3.2 s test uses two squared-sine bends starting at 0.23 and 1.28 s, lasting 0.92 and 0.66 s. The second bend has 69% amplitude. The final 1.26 s isolates settling. Hair, cape, ornament, strap and tail chains also respond to wind. The [per-region measurements](verification/response.csv) compare 96 matched samples in Blender at 30 Hz and Unity at 60 Hz sampled every second step. The RMS column measures forward and vertical differences in the helpers’ local coordinates. The settled time is the first frame after the last displacement of at least 0.1 mm. `reboundRangeMM` gives the smallest and largest local vertical offsets during the hold. The hand and arm animations differ between engines.

## Authoring controls

In Blender, select **Armature** and edit its custom properties. `CurlL/R`, `PointL/R` and `SpreadL/R` control the hands. The [grip profiles](../Unity/Assets/Meridian/Resources/Grips.json) specify the three thumb directions and the cumulative angles of the other twelve joints. Both engines solve the grip in each phalanx’s rest frame. Pointing releases the index finger. The shape drivers expose A, I, U, E, O, Blink, WinkL/R, Happy, Sad, Surprise, Smile, Shy, Jaw, GazeX/Y, Brows and Blush, using the available source channels and added correctives. Jaw drives mouth opening. The cheek control changes the mesh and the Unity shader adds the coloured flush.

For live secondary motion, open `motion.blend` or `settle.blend`, select the included `springs.py` in Blender's Text Editor, run it once and play the timeline. The script loads the embedded `compliance.py`, `Contacts.json` and `Compliance.json`. The build disables automatic script execution. Change `Wind` on the armature to vary forcing. Scrubbing across discontinuous frames resets the history.

Unity maps the hips, spine, chest, limbs, toes, eyes and all 30 phalanges to Humanoid. Vesper also has an upper chest. The jaw uses morphs. [Performer](../Unity/Assets/Meridian/Performer.cs) handles two-bone arm placement, forearm roll, grips, body animation, gaze and expressions. The demo drives a disabled Animator's skeleton procedurally. For a game animation controller, enable the Animator and replace the pose-writing part of the demo before applying secondary motion.

| Play mode or player key | Action |
| --- | --- |
| 1, 2, 3 | Load Vesper, Aurelia or Rowan |
| Space | Toggle automatic shot changes every six seconds |
| P | Cycle rest, portrait, reach, fist, point, open, dance, crouch, settle, high leg lift and fingertip contact |
| E | Step through expressions in a close-up |
| F | Step through portrait, full body, eyes, hair, gem, fabric, orbit, hand, face, motion and thigh framing |
| L | Step through studio, orbit, rain, sky, sunset and horizon |

Manual P, E, F and L selections stop automatic cuts. In the scene, edit the **Meridian Stage** component for gaze, wind and timing. Frame selection and light application run in Play mode. The default performance uses one actor per scene because head, expression and lighting parameters use shader globals.

## Map packing

[The baker](../pipeline/bake.py) traces 16 cosine-weighted rays per vertex against a full-character BVH with a 7.5 cm visibility range. It casts a reverse ray up to 12 cm for thickness, rasterizes attributes to UV0 and adds a four-texel gutter. Main bakes use 1024² and small components use 256². The data PNGs are linear, with the original paint imported as sRGB at up to 4096².

| Suffix | RGB | Alpha |
| --- | --- | --- |
| `WorldNormal_AO` | World-space normals in the neutral bind frame | Ambient visibility |
| `Position_Curvature` | Normalized bind position | Signed curvature remapped around 0.5 |
| `BentNormal_Thickness` | Visibility-weighted bent normal | Normalized reverse-ray distance |
| `Normal_Opacity` | Surface normal relative to a smoothed tangent frame | UV island coverage |
| `Hair_DataFlow` | Surface-projected strand direction | Strand phase shift |
| `Face_DataSDF` | Left and right cheek thresholds in R and G, nose accent in B | Unused |
| `DataMask` | Ambient visibility, curvature and thickness | Unused |

The first four sets are local bake outputs. Unity samples the compact masks, flow and shadow field. The facial field is generated analytically from a signed cheek curve, jaw taper and nose bridge, with a width calibrated per face. UV1 and UV2 store bind coordinates in metres so the face and hair shading stay anchored through deformation. Their values can fall outside the unit square. UV0 carries paint and is checked for finite coordinates in range. Mirrored islands can overlap.

[Strand fitting](../pipeline/hair.py) joins coincident split points in a temporary graph and traces distance from the highest point of each connected lock. The solver projects smoothed gradients into the tangent plane, transports adjacent vectors into that plane and filters them over four passes. RGB stores signed XYZ remapped into the unit interval. UV3.xy and UV2.y carry the same direction per vertex. The shader reduces trust in conflicting or empty map samples, transforms the direction with the head, then projects onto the current skinned normal. The diagnostic plate displays the direction before this final projection. The ink pass blends a paint-tinted stroke capped at 0.55 pixels, with no expansion on the eyes, face, skin or lashes.

## Render pipeline and shot guide

[MeridianPipeline](../Unity/Assets/Meridian/MeridianPipeline.cs) draws the procedural sky, opaque character passes, paint-tinted silhouette ink and a foreground atmosphere pass. The surface shader combines a cel ramp with a GGX microfacet lobe, Schlick Fresnel and per-surface roughness. The camera sees a procedural screen-space planet, nebula and sky. All characters are skinned meshes.

| Feature | Implementation | Where to inspect |
| --- | --- | --- |
| Orbital sky | Planet limb, layered noise, star field and drifting constellation arc | [Sky shader](../Unity/Assets/Meridian/Sky.shader), Horizon preset |
| Secondary motion | Body motion and secondary drag with length and angle constraints | [Blender springs](../pipeline/springs.py), [Unity springs](../Unity/Assets/Meridian/SpringChains.cs) |
| Character build | Mesh fitting, weight repair, facial controls, bakes and neutral FBX export | [Build](../pipeline/build.py), [Humanoid importer](../Unity/Assets/Editor/AvatarImport.cs) |
| Fabric and hardware | Organza-like film colour, satin response on original folds and metal hardware | [Surface properties](../Unity/Assets/Meridian/Character.shader), Fabric framing |
| Clasp fire | Paint-masked facets, reflected glints and RGB-separated internal parallax | [Surface functions](../Unity/Assets/Meridian/Look.hlsl), Gem framing and `_Fire` |
| Eyes | Iris depth, radial caustics, ring and star glints, upper sclera shadow and eyelid framing | `crystalEye`, Eyes framing and expression sheets |
| Hair | Anisotropy, a broad ring and a narrow ridge following the baked flow | Hair framing, `_Band0` through `_Band3`, `_Shift`, `_Width`, `_Ring` and `_Chroma` |
| Lighting | Rim colour, width and power, tinted fill and ramp softness, spherical fog centre, radius and power | [LightRig](../Unity/Assets/Meridian/LightRig.cs), `_Receive` per surface and `_EyeReceive` for painted irises |
| Weather | Rain and blue halo, sky gradient and flare, warm embers and cool shadows, neutral studio | [Foreground effects](../Unity/Assets/Meridian/Atmosphere.shader) and the preset assets |
| Orbital pose | Rolled camera, chest contact, foreshortened open hand, orbital ticks and rotating shards | [Stage](../Unity/Assets/Meridian/Stage.cs), Orbit preset and Reach gesture |

Adjust a light preset's particles, flare and rings sliders to change graphic intensity. The lighting contact sheet uses separate temporary copies of the studio settings so the comparison leaves the saved preset intact. The gallery is generated by [Gallery.Final](../Unity/Assets/Editor/Gallery.cs) and [FFmpeg encoding](../pipeline/previews.py). The fire and weather strips run at 16 fps, the three dance loops at 15 fps and the knee-bend and contact loops at 30 fps.

## Validation and limits

- [Blender verification](../pipeline/verify.py) tests 60 saved grip directions per character, the blink and curl drivers, a 91-frame action and 96 knee-bend samples after initialization. It checks that the evaluated chest-tip transforms follow their delayed translation. [The weight audit](../pipeline/check_sides.py) tests opposite-side and multi-digit influences on Body at least 3 cm from the centreline, ignoring weights below 0.001. All 30 finger groups must own vertices. Separate checks cover unweighted vertices, normalization, four-influence limits and UV0 across the meshes.
- The Blender pass also intersects the evaluated spring meshes and separate hair with the body, and the hair with the cape. [Player sampling](../Unity/Assets/Meridian/SurfaceSamples.cs) writes Unity’s evaluated vertices, topology and weights for the 48 dance views, 96 knee-bend samples, 72 fingertip contacts and ten poses. [The surface check](../pipeline/player_surfaces.py) repeats these intersections on the player data and deletes the temporary stream when it passes.
- Each surface entry reports peak overlapping face counts. `movingFaces` counts faces with more than half of their average weight on spring bones. The gate requires zero across the full sequence. `attachmentFaces` records the rest separately, including joins at the cowl, strap roots, tail base and bow mounts. This check covers separate moving objects.
- The finger check groups triangles by the strongest bone at all three vertices. It tests each digit against the other four and the non-thumb digits against the palm in Blender’s fist and point and all ten player poses. Mixed web triangles stay outside the test. The glove at the base of Vesper’s thumbs has intersecting triangles in bind pose. The separate `thumbBasePairs` count must stay at or below the bind count on each side. The test does not estimate contact pressure.
- [Body measurements](../pipeline/response.py) compare long chords through the same elbow, mid-forearm and wrist sections in bind space and after skinning. The median length ratio must stay between 0.93 and 1.08. For continuous takes the ratio must change by less than 0.01 per sample. The player also intersects the distal arm region with the centre torso in each of the ten still poses.
- `chestLayers` examines Body triangles within the chest weight bounds plus an 8 mm margin. It welds UV splits to 0.01 mm precision and compares the 96 samples with bind pose. `bindTrianglePairs` counts existing intersections between triangles without a common vertex. `peakAdditionalPairs` includes local changes around insets, folds and trim. `peakNewPatchContacts` must be zero for pairs of previously separated connected patches. This test allows changes within one patch and at already intersecting joins. It cannot guarantee that every underlying triangle stays separate.
- The player also samples the right hand in the orbital still. The suit and glove share a mesh, so the test identifies the hand and centre torso from their lateral coordinates in the bind pose. It checks every selected hand triangle against the torso, the cape where present and Rowan’s chest bow. The gate requires zero intersecting triangle pairs and at least one hand vertex within 3 mm of a tested surface. The `playerReach` entries record the smallest vertex-to-surface distances in millimetres. This is a pose check, separate from the dance loop.
- [Unity validation](../Unity/Assets/Editor/Publish.cs) checks the Humanoid avatar, exact mapped names, skin bindings, weights and UV0. It advances eleven gestures for 90 frames each, checks spring angles and link stretch every step and inspects baked vertices for finite, bounded positions at the end of each gesture. The largest measured link-length error was below 0.000001 m. The spring check measures residual tip penetration against the configured proxies with a 0.01 mm tolerance. The Unity solver tests the final transformed tip and uses a 0.005 mm rounding margin during contact resolution. The solver does not perform general cloth self-collision.
- [Player measurement](../Unity/Assets/Meridian/PlaybackProbe.cs) renders one animated character against the horizon into a 1920 × 1080, 4× MSAA target in a Windows x64 D3D11 player. Each sample advances the simulation by 1/60 s, renders through the SRP and synchronizes with a one-pixel GPU readback. There are 90 warm-up frames and 360 timed frames with VSync disabled. FPS is throughput on the recorded GPU. The player then saves a 48-view orbit over one continuous dance cycle, 96 knee-bend frames, 72 close-up contact frames and nine stills including full body, the eye, hair, clasp and fabric lenses and four lighting scenarios. These run outside the timing window. Presentation, gameplay, crowds and other hardware are outside the test.
- The editor snapshots each evaluated skinned mesh for repeated renders within one editor frame. The standalone and [reload test](../Unity/Assets/Editor/Reopen.cs) use the live skins. Each comparison uses the same 1080p orbital camera at 1.4 seconds plus eight fixed steps. FFmpeg measures structural similarity before WebP encoding with a 0.98 acceptance threshold. The score measures repeatability of that shot.
- Review the [per-character JSON](verification), [player timings](verification/summary.csv) and [reload scores](verification/reload.csv) together. New clips can bring the cape, fingers, hair or ribbons into contact outside the sampled poses. Vesper and Aurelia retain their source painted eye and lid surfaces. Rowan has separate eyelash geometry. The material set prioritizes close-ups with readable meshes and uncompressed imported paint. Budget texture compression, LODs and draw calls for the target game.

Run `python pipeline/check_release.py` after staging, or `python pipeline/check_release.py --head` after committing. It checks the branch, tree paths, sizes, README embeds, relative links, WebP frame counts and agreement among the reports. The original models, textures, player and Unity caches remain local.
