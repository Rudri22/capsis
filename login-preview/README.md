# CAP-SIS Login Preview

The existing campus slideshow and login design are served by a Vinext Worker. Static assets live in `public/`; the homepage HTML lives in `app/login-html.ts`.

Google Identity Services renders the sign-in button. `lib/google-auth.mjs` verifies Google JWTs with rotating public keys and establishes an eight-hour signed, HttpOnly, Secure session. Google identities are keyed by `sub` and bound to the authenticated Sites viewer. The Google client ID is public configuration. No OAuth client secret or Google password is needed or stored.

The preview remains owner-private through Sites authentication. Its Google session does not authorize the separate Django CAPSIS dashboard. The username/password interaction remains explicitly a design preview.

Production secret: `GOOGLE_SESSION_SECRET`, configured through Sites runtime secrets. Never commit its value. Changing this secret invalidates Google preview sessions.

Validation: `node --test tests/google-auth.test.mjs`; build with the Sites build helper.
