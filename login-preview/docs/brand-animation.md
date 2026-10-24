# CAP-SIS character animation

The inline SVG has one cap, one character and a persistent wordmark. `brand_motion.js` drives continuous positions with requestAnimationFrame; images and scene slides are not swapped. The cycle lasts 12 seconds: incoming requests, overload, reach, pickup, wear, organize, success, return and release. The final computer screen reads Mission successful before fading to the next cycle. The cap rests at the same coordinates and angle on the C at both ends.

The pause control affects only the character scene. Reduced-motion preferences show a still pose; hidden tabs suspend rendering. Form changes and the campus slideshow remain independent. Character geometry is a vector interpretation of the approved storyboard and portrait reference; the portrait itself is not included in source.

Run `node --test tests/brand-motion.test.mjs` to check cap/wrist continuity, endpoint alignment and the screen sequence. The hosted application build and Django tests validate the integration.
