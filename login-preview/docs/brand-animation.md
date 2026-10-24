# CAP-SIS character animation

A single SVG scene combines the illustrated face, hands, cap, chair and desk with connected vector cloth for the shirt and sleeves. The portrait reference itself is not included in source. The shirt and both sleeves share one material, and complete finger silhouettes are retained.

The 15-second animation uses two-bone inverse kinematics with fixed limb lengths. The near arm is 64 and 88 scene units, including a 30-unit palm. The keyboard arm is 50 and 80 units. Elbow flexion stays below 125 degrees. An elbow changes bending side only at full extension, where the two solutions meet. It never folds through a shortened bone. Quintic timing eases the pickup and release. The hand makes a small forward gesture after fitting the cap, then returns to the lap.

The shirt deforms from moving shoulder anchors to a fixed hem at the hips. It does not translate away from the trousers. The head and collar follow the upper torso; the desk, chair and keyboard hand remain stationary. The foreground face naturally occludes the forearm when necessary.

The cap keeps the same 1.14 scale on the C and on the head. The title is 10 percent larger to support its resting position. A fixed contact point on the crown stays attached to the fingers during pickup and replacement. Hair is occluded only while the cap is fitted. The same cap returns to its exact resting position before the loop resets. The final screen says Mission successful and All requests resolved, with short transitions between incoming, organized and successful states.

Pause/resume, reduced-motion mode and hidden-tab suspension remain independent of the form and campus slideshow. The illustrated atlas decodes before movement begins.

Run `node --test tests/*.test.mjs`. Tests verify both arms' constant bone lengths, joint limits, extension before elbow-side changes, motion continuity, hand-to-cap contact, screen state timing and the infinite loop. Rendered poses and browser review check the artwork and clipping separately from numerical checks.
