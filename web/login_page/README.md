# CAP-SIS login page

The standalone `login_page` app supplies Django's `/login/` template. The design
follows the team's institutional reference: full-screen campus photography, a fine
burgundy rule, live serif CAP-SIS lettering, letter-spaced university/department
labels and a restrained sign-in form. Shared application pages are unaffected.

## Files by feature

| Feature | Template | Static folder under `static/login_page/` |
|---|---|---|
| Page layout and local font | `registration/login.html` | `layout/` |
| Readability gradient | none | `atmosphere/` |
| Campus image and optional slideshow | `login_page/campus_background.html` | `campus_background/` |
| University/department masthead | `login_page/university_identity.html` | `university_identity/` |
| Live wordmark and department label | `login_page/capsis_identity.html` | `capsis_identity/` |
| Django form and password toggle | `login_page/authentication_form.html` | `authentication_form/` |

The photograph covers the entire viewport; the gradient keeps the form readable.
At widths below 700px the form centers above a quieter photographic backdrop.
Inputs use a 16px font on phones to avoid automatic browser zoom.

The opening panorama is followed by College Hall arches, the ivy lawn, College Hall at
sunset, and its warmly illuminated arches at night. The five scenes are listed explicitly in
`campus_background.html`; the two image layers are only for crossfading, not a
limit on the number of scenes. Each photo stays visible for eight seconds before
a 1.8-second dissolve. Pause/play and five scene buttons allow direct selection,
including when reduced motion pauses automatic playback. The original photo
files remain unchanged. The live wordmark has no opaque tile behind it.

Failed photos are skipped with a loading deadline; the current photo stays
visible while another decodes. Hidden tabs pause automatic advancement.
See SLIDESHOW.md for the source inventory and current rotation.

Authentication remains Django's own LoginView: CSRF, field names, errors, safe
`next` redirects and password visibility behaviour are preserved.

Validation: `web/tests/test_login.py`. Current design: preview-professional.png.
