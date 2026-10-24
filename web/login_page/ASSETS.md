# Current presentation

The institutional redesign renders live CAP-SIS lettering in local Crimson Pro
Regular, university/department names as text, locally served Lucide eye/arrow
icons and the existing panorama as a temporary full-screen background. The cartoon
CAP-SIS logo, supplied placement lettering, faculty logo image, decorative leaves
and other font weights below are retained historical assets and are not rendered.
No new photography or generated imagery was introduced. The team will provide
original high-resolution campus photos for the final background/slideshow.

# Login page assets

The login page uses only the files below. Paths are relative to `web/login_page/static/login_page/`.
If an image file is ever removed, the page shows a labelled empty slot ("Missing asset: …").
Nothing is drawn or generated in its place.

| Asset | Path | Source | Licence / permission | Status |
|---|---|---|---|---|
| Placement subtitle artwork | `capsis_identity/placement-lettering.png` | Team-supplied red-background lettering; transparent cutout made with built-in imagegen | Team-supplied artwork | Used beneath the CAP-SIS logo, with alternative text including EECE 490. See LETTERING.md for edit prompts. |
| Bangers Regular | `layout/fonts/bangers-400.ttf` | [Official Google Fonts Bangers repository](https://github.com/googlefonts/bangers/tree/ca6d2f15db343ee373e9c62a127f3a48cd251228), `fonts/ttf/Bangers-Regular.ttf`, unchanged | SIL Open Font License 1.1 (`layout/fonts/Bangers-OFL.txt`) | Retained from the earlier typography iteration; no longer used on the page |
| Campus photograph by Kaoutar Nasser | `campus_background/aub-campus.jpg` | Original JPEG (1867 x 838 px) extracted byte-for-byte from the PDF the team supplied, which embeds https://bpb-eu-w2.wpmucdn.com/sites.aub.edu.lb/dist/d/225/files/2022/11/CAMPUS-Kaoutar-Nasser.jpg (named on https://sites.aub.edu.lb/outlook/campus/). No higher-resolution version was found. Not re-encoded, cropped or edited; framed only with CSS. | **Permission still to confirm.** The publisher's (AUB Outlook) footer says no part may be reproduced without its written consent. Get that consent before the page goes live. | Added |
| AUB Maroun Semaan Faculty of Engineering and Architecture logo | `university_identity/aub-faculty-logo.png` | Transparent PNG (2159 x 728 px) supplied by the team, used unchanged | AUB trademark; use under the faculty's brand rules | Added |
| CAP-SIS logo (cap + "CAP-SIS" lettering) | `capsis_identity/capsis-logo.png` | Transparent PNG (2170 x 725 px) exported by the team from its Canva design, used exactly as supplied | Team's own artwork | Added |
| Leaf shadows | `atmosphere/leaf-shadows.svg` | Simple leaf shapes generated for this page (no photo or traced artwork); painted in CSS at 7.5% opacity, olive-grey, blurred | Team's own | Added |
| Icons: user-round, lock-keyhole, eye, eye-off, arrow-right | `authentication_form/icons/*.svg` | https://github.com/lucide-icons/lucide (commit 20aef31), `icons/` folder, unmodified | ISC (`authentication_form/icons/LUCIDE-LICENSE.txt`) | Added |
| Crimson Pro 400 and 600 | `layout/fonts/crimson-pro-400.woff`, `layout/fonts/crimson-pro-600.woff` | https://github.com/google/fonts `ofl/crimsonpro` (commit e7db6ca); fixed weights, Latin subset | SIL Open Font License 1.1 (`layout/fonts/CrimsonPro-OFL.txt`) | Added |
| Oswald 600 | `layout/fonts/oswald-600.woff` | https://github.com/google/fonts `ofl/oswald` (commit e7db6ca); fixed weight, Latin subset | SIL Open Font License 1.1 (`layout/fonts/Oswald-OFL.txt`) | Added |

Fonts are served from the app itself (no Google Fonts or CDN requests), which keeps the page
inside the department network, as decided in Sprint 1 (data-protection point P7).

## Campus slideshow photographs

The original candidates, the active five-scene rotation and original sources are recorded in
[SLIDESHOW.md](SLIDESHOW.md). Images are stored unchanged and served locally.
Each entry's `data-position` in `templates/login_page/campus_background.html`
controls its CSS `object-position`; `object-fit: cover` preserves proportions.
This keeps the login form still throughout every transition.

The logo PNGs keep their transparent margins. CSS places each box on the visible artwork
(see the pixel numbers in `university_identity/university_identity.css` and
`capsis_identity/capsis_identity.css`). If a logo file
is replaced, update those numbers.

The active rotation now runs from daylight to night; its final original photograph
is credited to the Alumni Relations Office at AUB in SLIDESHOW.md.
