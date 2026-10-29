# CAP-SIS login UI

The final campus photography, compact CAP-SIS mark, AUB/EECE signature, warm veil and form styling are shared with the reviewed hosted preview. `django_signin.js` progressively switches from username to password without reloading or touching the slideshow. With JavaScript disabled, both fields remain available in a normal Django login form. CSRF, credential validation, safe `next` redirects, session timeout and permission checks remain Django-owned. No password is stored in the browser.

The fully reviewed interactive Google/account-picker preview is preserved in [`login-preview/`](../../login-preview/README.md). Its Google session is for that separately hosted owner-private preview; it does not log users into Django. The Django page does not show a non-working Google button. Connecting Google to real departmental accounts requires explicit account-linking and authorization work in the Django backend.

Help and password-reset requests go to `capsis.aub@gmail.com`.

Validation: `ruff check .`, `python manage.py check`, `python manage.py makemigrations --check --dry-run`, `pytest` from `web/`.

The login header uses the static `capsis-logo.png` image. The character animation, rig, motion scripts and pause control have been removed.
