"""CAP-SIS settings. All secrets and environment-specific values come from env vars (.env)."""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent


env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CSRF_TRUSTED_ORIGINS=(list, []),
    CELERY_TASK_ALWAYS_EAGER=(bool, False),
    SESSION_IDLE_MINUTES=(int, 30),
)
environ.Env.read_env(BASE_DIR.parent / ".env")

# Originals stay outside the checkout and OneDrive by default, never on a public media URL.
MEDIA_ROOT = Path(
    env("CAPSIS_PRIVATE_STORAGE", default=str(Path.home() / ".capsis" / "private-uploads"))
)

SECRET_KEY = env("SECRET_KEY", default="dev-only-insecure-key-change-me")
DEBUG = env("DEBUG")
WORKFLOW_EMAIL_ENABLED = env.bool("WORKFLOW_EMAIL_ENABLED", default=False)
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="capsis@example.invalid")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # CAP-SIS apps
    "accounts",
    "login_page",  # the sign-in page UI (templates + static), see web/login_page/README.md
    "core",
    "engine",
    "review",
    "workflow",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "accounts.context_processors.roles",
                "workflow.context.term_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Postgres in Docker; SQLite fallback so tests and quick local runs work without Docker.
DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}
if DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3":
    # Reserve the write lock before an atomic view reads its inputs. Deferred
    # read-to-write upgrades otherwise fail immediately against connector writes.
    DATABASES["default"].setdefault("OPTIONS", {}).update(transaction_mode="IMMEDIATE", timeout=30)

# Argon2 for staff passwords (SCRUM-14 decision). PBKDF2 stays second so any existing
# account still logs in; its hash is upgraded to Argon2 automatically at that login.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "core:home"
LOGOUT_REDIRECT_URL = "login"

# Sessions expire after inactivity (student records are behind this login).
SESSION_COOKIE_AGE = env("SESSION_IDLE_MINUTES") * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Beirut"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "media/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Celery: background jobs (suggestion generation) run in the worker container.
CELERY_BROKER_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TASK_ALWAYS_EAGER = env("CELERY_TASK_ALWAYS_EAGER")
CELERY_TASK_TRACK_STARTED = True

# Which scorer the worker uses. "stub" until the trained model exists.
SCORER = env("SCORER", default="stub")
MODEL_PATH = env("MODEL_PATH", default="/models/current.cbm")

# OAuth credentials and tokens are held in private storage, never in public media or Git.
GOOGLE_FORMS_CLIENT_ID = env("GOOGLE_FORMS_CLIENT_ID", default="")
GOOGLE_FORMS_CLIENT_SECRET = env("GOOGLE_FORMS_CLIENT_SECRET", default="")
GOOGLE_FORMS_REDIRECT_URI = env(
    "GOOGLE_FORMS_REDIRECT_URI", default="http://127.0.0.1:8000/workflow/google/callback/"
)
CELERY_BEAT_SCHEDULE = {
    "copy-google-form-responses": {"task": "workflow.tasks.sync_google_forms", "schedule": 60.0}
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"google_oauth_safe": {"()": "config.logfilters.GoogleOAuthLogFilter"}},
    "handlers": {"safe_http": {"class": "logging.StreamHandler", "filters": ["google_oauth_safe"]}},
    "loggers": {"django.server": {"handlers": ["safe_http"], "level": "INFO", "propagate": False}},
}

# A semester-wide, course-only RESIS catalog may exceed Django’s 2.5 MB default.
DATA_UPLOAD_MAX_MEMORY_SIZE = 16 * 1024 * 1024
