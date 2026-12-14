# LUNAR ECHO Visual Asset Manifest

All visual assets in `public/assets/` are generated locally for the public LUNAR ECHO presentation site so there are zero external hotlinks or broken URLs.

## Current Assets

- `limited-communication.jpg`: Custom lunar surface relay array, orbiter RF communication arc, and distant Earth illustration used in Challenge 01 (Limited Communication).
- `landing-uncertainty-descent.jpg`: Annotated lunar lander descent trajectory and landing footprint overlap visual used in Challenge 03 (Landing Position Uncertainty).
- `landing-uncertainty-heatmap.jpg`: Illustrative footprint overlap risk heatmap used in Challenge 03 (Landing Position Uncertainty).
- `plume-hazards-scene.jpg`: Annotated lunar lander engine plume, regolith dust ejecta, and rover exposure scene used in Challenge 04 (Descent and Plume Hazards).
- `plume-exposure-heatmap.jpg`: Illustrative radial particle exposure heatmap used in Challenge 04 (Descent and Plume Hazards).
- `lunar-crater-boulder-dem.png`: Procedurally shaded crater and boulder lunar regolith relief (demonstration asset). Recommended production replacement: NASA/ASU LROC NAC high-resolution archival tile (public domain).
- `lunar-surface-closeup.png`: Procedurally shaded lunar surface terrain close-up with low-angle crater shadows (demonstration asset). Recommended production replacement: LROC/Chang'e/Chandrayaan public-domain surface calibration mosaic.
- `lunar-south-pole-earth.png`: Procedurally rendered lunar South Pole ridge silhouette with distant Earth and starfield (demonstration asset). Recommended production replacement: Public-domain NASA Earthrise / LRO South Pole horizon composite.
- `lunar-plume-ejecta.png`: Illustrative robotic lander hovering over regolith with radial engine plume dust streaks (demonstration visual). Not physical CFD output.

## Interactive 3D Assets

- Hero 3D Lunar Environment (`src/components/three/HeroLunarScene.tsx`): Real-time Three.js procedural cratered regolith terrain, procedural multi-part robotic lunar lander (thermal MLI foil, landing struts, descent nozzle, radar dish, RCS thrusters), distant Earth with atmospheric rim shader, dust particle field, and animated landing-zone scanner.
- Interactive 3D Digital Twin (`src/components/three/DigitalTwinScene.tsx`): Real-time Three.js procedural DEM with toggleable Terrain, Elevation, Slope, Hazard, and Candidate Landing-Zone layers. Clearly labeled as demonstration terrain.
