## v0.6.2 Alpha
- Open boundary chain analysis, world-space duplicate cleanup on copies, monotone triangulated transition on unrigged copies. New UVs require manual review.

## v0.6.1
- Original Assets Recovery: heuristic INI inventory and explicit non-destructive attachment of user-supplied meshes. No game extraction or automatic skeleton mapping.

## v0.5.0 Alpha
- Weight diagnostics, explicit JSON bone mapping, shared compatible armature binding, normalization and original weight restoration.
- No automatic skeleton reconstruction.

## v0.4.0 Alpha
- Outfit collections, numeric INI visibility rules, manual visibility and isolation, per-character presets saved in blend files. Unknown conditions retain visibility.

# Changelog

## v0.2.2 Alpha
- GitHub Actions build and prerelease publishing.
- Local observed-version history.
- Clear stale update on new check.
- Beta filtering improvement.

## 0.2.3 Alpha
- Separate native extension and legacy packages.
- Native extension disables custom update operations and timers.
- GitHub Pages extension index generated on tag publication.
- Corrected importer panel version label.

## v0.3.0 Alpha
- Discover component texture references from INI; conservative diffuse fallback.
- Optional normal, alpha and emission nodes; retain unknown packed maps unconnected.
- Material reuse within import, texture packing and diagnostic map listing.
- Preserve existing release workflow in main (not included in source update).

## v0.6.0 Alpha
- Non-destructive mesh diagnostics, reference comparison, working copies, material boundary selection and selected hole filling.
- Automatic anatomical reconstruction and weight/UV transfer deferred.

## v0.6.3 — Advanced Boundary Welding & Surface Repair
- Prepare unrigged base-geometry copies; original objects remain intact.
- Experimental adaptive open-chain weld, optional local smoothing, approximate bridge UVs and material diagnostics.
- Existing bridge retained. No automatic texture blending, rig preservation or graphical preview. Test in Blender before publishing.

## v0.6.5 — Advanced Mesh Restoration (alpha)
- Persistent seam marker on new bridge/weld copies; manual selection fallback for older meshes.
- Seam quality analysis, bounded tangential relaxation and smooth shading on copies.
- Nearest-surface barycentric UV and weight transfer with world-distance limit, texture diagnostics and duplicate material slot cleanup.
- Weight normalization, armature modifier recovery by matching group names, active mesh validation and normal recalculation.
- Four collapsible panels; existing tools preserved.
- Limitations: no automatic texture blending, edge flipping, bone remapping or weight backup beyond original copies; Blender runtime testing required.

## v0.6.6 — Final seam optimization patch
- Smart Optimize Seam on a copy: neighborhood relaxation projected onto original local surface, bounded world displacement and quality rejection.
- Conservative triangle edge rotation only on meshes without UV maps; protects sharp, material and UV boundaries.
- Before/after quality report. Blender runtime validation pending.

## v0.7.0 — Game Ready & Unity Export (alpha)
- Selected mesh component role metadata and base geometry, skin, shape key, texture and rig diagnostics.
- Native selected FBX/GLB export with associated armatures, no animation baking, original geometry unchanged.
- Unity Humanoid mapping, modular runtime outfits, material conversion and evaluated performance validation remain pending.
- Blender and Unity runtime tests required.

## v0.7.1 — Smart Character Preparation
- Conservative name/material role suggestions; preserve manual roles.
- Link selected objects into new categorized collections without removing existing outfit links.
- Humanoid bone-name suggestions and skeleton/outfit rig diagnostics; no bone renaming or automatic rig conversion.
- Existing native FBX/GLB export and texture diagnostics retained. Pose/clipping and engine validation remain manual.

## 0.8.0 — Multi-game foundation (alpha)
- Game profile selector and persistent source metadata.
- Registry for buffer layouts; existing 40/20/32 decoder retained.
- Explicit diagnostics for unsupported strides and experimental profiles.
- No new binary layouts or verified additional game support yet.

## 0.8.1 — Multi-game experimental
- Classic UV strides 8/12/20/24/28; compact 12/16/8 geometry and packed weights.
- Compact shared index component ranges; skip empty index resources.
- Compact normals generated, UV0 interpretation experimental, texture roles and shape keys not recovered. Static draw ranges are not a runtime INI interpreter.
