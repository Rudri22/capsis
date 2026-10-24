# CAP-SIS 3D login animation

The login brand scene now uses a procedural 3D cartoon rather than overlapping cut-out illustrations. The torso is one continuous deformed mesh joined to fixed seated hips. Chair, thighs, lower legs, shoes, desk and hands share the same 3D coordinate system and depth buffer. Each hand has a palm, four three-joint fingers and an opposing thumb.

The cap is one 3D crown, band, stitched panels and curved visor. Its object scale stays fixed throughout the 18-second loop. Its band contact rests on the C, the hand carries it, and the head supports it while worn. Position and orientation follow continuous quintic timing. Hair compresses smoothly beneath the fitted cap and expands during removal. Brows, eyelids and mouth change from worried to satisfied after requests resolve.

Two-bone inverse kinematics holds each arm segment at a constant length. Reach, elbow flexion, wrist bend during the grip, head clearance and keyboard support are checked numerically. The hips remain anchored to the chair while the spine bends. This is constrained character animation, not a dynamic ragdoll or cloth simulation; arbitrary collisions and external forces are not simulated.

Three.js renders the regular WebGL2 path with lighting and shadows. A CPU depth-buffer renderer uses the same geometry and poses when WebGL2 is unavailable; it uses lower detail and resolution for compatibility. The review browser has WebGL disabled, so browser visual QA exercised this fallback. The GPU path compiles with the bundle but could not be visually reviewed in that browser.

The scene and dependencies are bundled locally into `public/static/login_page/capsis_identity/motion/brand3d.js`. No CDN, portrait upload or external rendering service is used. The legacy atlas is no longer preloaded. A simple static CAP-SIS fallback remains if rendering is unavailable. The campus slideshow and sign-in flow remain separate.

Run `node scripts/build-character.mjs` after editing `animation-src/`. Run `node --test tests/*.test.mjs`. The 3D tests cover constant bone lengths, joint limits, continuous motion, support contacts, forearm/head clearance, planted keyboard hand, expression states and loop reset. Browser review checks the initial, reaching, transfer and fitted poses. Private publication uses the normal Sites source/build/archive workflow.
