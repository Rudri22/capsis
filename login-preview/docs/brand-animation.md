# CAP-SIS character animation

The refined artwork uses one transparent illustrated puppet atlas: an open-collar torso, chair and legs, compact desk, sleeves, shaped hands and a baseball cap. SVG clips isolate each part without altering the source pixels. The portrait reference itself is not included in source.

The scene is continuously articulated with requestAnimationFrame. A two-link arm reaches toward the cap; a separate wrist and hand preserve hand size. The pinching fingers contact a defined point on the brim before the cap leaves the C. The same contact point follows the cap throughout pickup and replacement. The torso leans during the reach, while the desk and chair remain still. The cap turns to face forward when worn.

The 13-second cycle organizes incoming requests, displays Mission successful, returns the cap to the same leaning position against C and releases it. Pause/resume, reduced-motion still mode and hidden-tab suspension remain independent of the form and campus slideshow. The rig image is decoded before movement begins.

Run `node --test tests/*.test.mjs`. Motion tests check cap/wrist continuity, exact resting-cap alignment, the success sequence and brim contact before and during pickup. Production build and Django CI validate integration.

The desk is raised above the thighs and its support legs are layered behind the chair. Shoulder anchors, sleeve widths and hand paths are calibrated together. The cap rests against the C at an opaque band contact point, turns above the head, then settles against the forehead. The hand shifts from the brim to the side of the cap while it turns. Elbow rotation and return-to-keyboard motion have explicit continuity and reach checks. The working pose keeps the sleeves smaller and clear of the face.

The sleeve width now matches the torso; torso clipping removes the underlying short sleeve shapes. The keyboard hand stays planted while the torso leans. A fitted cap grows to 1.24 times its resting size during the handoff, with hair occlusion only while worn. The cap rests farther onto the C. The monitor interface uses a single perspective transform with a CAP-SIS header and separate incoming, organizing and success states inside the glass.
