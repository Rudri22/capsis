# Login page (`login_page` app)

Everything for the CAP-SIS sign-in page lives in this folder. It is a UI-only Django app,
with no models or views. Django's built-in `LoginView` (`/login/` in `config/urls.py`) renders
`templates/registration/login.html` from here. Sign-in, CSRF, the `next` redirect and logout
are Django's own and unchanged.

The page is stand-alone. It does not extend `base.html`, and every CSS class starts with
`cl-`, so changing anything here cannot affect another CAP-SIS screen.

## One folder per feature

Each feature keeps its template, stylesheet, images and phone/tablet rules together.

| Feature | What it is | Template | Static folder (`static/login_page/…`) |
|---|---|---|---|
| Layout | Page grid, colour and size tokens, fonts, helpers, phone/tablet arrangement | `registration/login.html` (page shell) | `layout/` (`layout.css`, `asset_check.js`, `fonts/`) |
| Atmosphere | Corner haze, photo-to-panel blend, panel light, leaf shadows | none (CSS only) | `atmosphere/` (`atmosphere.css`, `leaf-shadows.svg`) |
| Campus background | Campus story slideshow | `login_page/campus_background.html` | `campus_background/` (`campus_background.css`, `slideshow.js`, campus photographs) |
| University identity | AUB faculty logo, top-left | `login_page/university_identity.html` | `university_identity/` (`university_identity.css`, `aub-faculty-logo.png`) |
| CAP-SIS identity | CAP-SIS logo, subtitle, "EECE" | `login_page/capsis_identity.html` | `capsis_identity/` (`capsis_identity.css`, `capsis-logo.png`) |
| Authentication form | Fields, show/hide password, Sign In, errors | `login_page/authentication_form.html` | `authentication_form/` (`authentication_form.css`, `password_toggle.js`, `icons/`) |

```
login_page/
├── README.md                 this guide
├── ASSETS.md                 source, licence and status of every image, icon and font
├── apps.py
├── templates/
│   ├── registration/login.html          page shell (Django's LoginView looks for this name)
│   └── login_page/
│       ├── campus_background.html
│       ├── university_identity.html
│       ├── capsis_identity.html
│       └── authentication_form.html
└── static/login_page/
    ├── layout/               layout.css, asset_check.js, fonts/
    ├── atmosphere/           atmosphere.css, leaf-shadows.svg
    ├── campus_background/    campus_background.css, slideshow.js, campus photographs
    ├── university_identity/  university_identity.css, aub-faculty-logo.png
    ├── capsis_identity/      capsis_identity.css, capsis-logo.png
    └── authentication_form/  authentication_form.css, password_toggle.js, icons/
```

## Common edits

| To change… | Edit |
|---|---|
| Colours, fonts, panel width, field height | the tokens at the top of `layout/layout.css` |
| Which part of the photo shows | `data-position` on each entry in `templates/login_page/campus_background.html` |
| Leaf shadow strength | `opacity` in block 4 of `atmosphere/atmosphere.css` |
| Remove an effect | delete its numbered block in `atmosphere/atmosphere.css` |
| Logo size or position | that logo's own CSS file |
| Wording, fields, error messages | `templates/login_page/authentication_form.html` |
| Replace an image | drop the new file into the feature's folder under the same name, then check `ASSETS.md` |

Tests: `web/tests/test_login.py`.

## Display typography

The subtitle and EECE 490 label use the team's supplied lettering as a transparent PNG.
There is no visible form heading; a hidden Sign in heading labels the section for screen readers.
Sign In, inputs and messages use Crimson Pro Regular. These serif styles keep the form distinct from the supplied comic-style
subtitle artwork. The earlier Bangers font and licence are retained but are no longer used.

![Comic-style typography preview](preview-typography.png)

## Campus slideshow

See [SLIDESHOW.md](SLIDESHOW.md) for the approved story sequence and photo sources.
Photos hold for eight seconds and crossfade for 2.4 seconds, looping from the final
view back to the panorama. The next image loads and decodes before fading in;
failed images are skipped. Two image layers keep memory and rendering predictable.
The small pause/play control is keyboard accessible. Reduced-motion preferences
start the slideshow paused, and hidden tabs stop scheduling transitions. Without
JavaScript the original panorama remains visible.

The active preview currently uses four landscape placeholders while the team takes
original campus photos. Small, soft and portrait sources are excluded from rotation;
the reviewed files remain saved. The final sequence and history copy will be set
when the team supplies its photographs.
