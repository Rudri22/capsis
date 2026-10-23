# Login page assets

The login page (`web/templates/registration/login.html`) uses only the files below.
Images that are not in the repository yet show a labelled empty slot ("Missing asset: …").
Nothing is drawn or generated in their place.

| Asset | Local path (`web/static/login/…`) | Source | Licence / permission | Status |
|---|---|---|---|---|
| Campus photograph by Kaoutar Nasser | `images/aub-campus.jpg` | https://bpb-eu-w2.wpmucdn.com/sites.aub.edu.lb/dist/d/225/files/2022/11/CAMPUS-Kaoutar-Nasser.jpg (named on https://sites.aub.edu.lb/outlook/campus/) | **Not cleared.** The publisher's (AUB Outlook) footer says: no part may be reproduced without its written consent. | **Missing.** Needs written consent from Outlook / the photographer, then the original file. |
| AUB Maroun Semaan Faculty of Engineering and Architecture logo | `images/aub-faculty-logo.svg` | Official faculty brand files (AUB / MSFEA communications) | AUB trademark; use under the faculty's brand rules | **Missing.** Add the official file. Do not redraw. |
| CAP-SIS logo (cap + "CAP-SIS" lettering) | `images/capsis-logo.svg` | Team's Canva design (DAHXmKqk9us) | Team's own artwork | **Missing.** Export from Canva (SVG, or transparent PNG at 2x or more, and rename the path in `capsis_identity.html`). Export the cap and the wordmark only: the subtitle and "EECE" are live text. |
| Icons: user-round, lock-keyhole, eye, eye-off, arrow-right | `icons/*.svg` | https://github.com/lucide-icons/lucide (commit 20aef31), `icons/` folder, unmodified | ISC (`icons/LUCIDE-LICENSE.txt`) | Added |
| Crimson Pro 400 and 600 | `fonts/crimson-pro-400.woff`, `fonts/crimson-pro-600.woff` | https://github.com/google/fonts `ofl/crimsonpro` (commit e7db6ca); fixed weights, Latin subset | SIL Open Font License 1.1 (`fonts/CrimsonPro-OFL.txt`) | Added |
| Oswald 600 | `fonts/oswald-600.woff` | https://github.com/google/fonts `ofl/oswald` (commit e7db6ca); fixed weight, Latin subset | SIL Open Font License 1.1 (`fonts/Oswald-OFL.txt`) | Added |

Fonts are served from the app itself (no Google Fonts or CDN requests), which keeps the page
inside the department network, as decided in Sprint 1 (data-protection point P7).

## Framing the photograph

When `aub-campus.jpg` is added, frame it only through the two variables in
`web/static/login/css/background.css`:

```css
.cl-campus { --cl-photo-x: 50%; --cl-photo-y: 50%; }
```

The image is shown with `object-fit: cover`, so it is never stretched. Moving it never moves the form.
