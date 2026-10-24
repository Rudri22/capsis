# CAP-SIS login character

The face, neck, collar and shirt are one original illustration. They remain joined and stationary above the trousers. A pixel-aligned copy of the same face provides occlusion when an arm passes behind it; there is no independently drawn collar or replacement shirt panel. The original portrait reference is not included in source.

Continuous sleeves join shoulder, elbow and wrist. Their interiors use a solid ivory stroke, avoiding SVG gradients that can fail when an arm path has zero width or height. The complete illustrated hands retain all fingertips and use a 34-unit near-hand length and 30-unit keyboard-hand length.

The cap is smaller at its hanging position on the C: 0.62 of its worn scale. Its band overlaps the upper C curve, and the visor points down to the left. It grows smoothly as it approaches the head. The worn cap is fitted across the forehead with a small contact shadow and hair occlusion beneath its band. Pickup and replacement share the same crown contact point. The cap uses the same illustrated style as the character.

Two-bone inverse kinematics retains constant limb lengths. The near upper arm is 72 scene units and its lower length is calibrated to the stationary pickup contact; the keyboard arm is 50 and 80 units. Bending direction changes only at full extension, where both elbow solutions meet. Elbow flexion stays under 135 degrees. Quintic timing eases pickup, a small gesture toward the computer, and replacement. The return gesture is slowed to keep the elbow's per-frame motion bounded.

The 15-second loop organizes incoming requests, shows Mission successful and All requests resolved, returns the cap to its exact hanging position and resets smoothly. Pause, reduced motion and hidden-tab suspension remain independent of the form and campus slideshow. The atlas decodes before movement begins.

Run `node --test tests/*.test.mjs`. Tests cover bone lengths, joint limits, extension before elbow-side changes, continuity, cap contact and placement, screen states, stable sleeve fills, and the exact loop reset. Rendered poses and browser review check visual integration separately.
