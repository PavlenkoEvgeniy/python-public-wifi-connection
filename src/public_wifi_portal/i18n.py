"""Interface language catalogs and translation helpers.

Catalogs are JSON files in ``locales/`` keyed by symbolic message IDs. English
is the source catalog and the fallback for any missing key. The module is free
of Tkinter so the network modules can use it too.
"""

import json
import locale
import logging
import os
import warnings
from dataclasses import dataclass
from typing import Dict, Mapping, Optional, Tuple

from .config import config

logger = logging.getLogger(__name__)

CATALOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locales")


@dataclass(frozen=True)
class Language:
    """A supported interface language."""

    code: str
    native_name: str
    english_name: str
    preferred_fonts: Tuple[str, ...] = ()


LANGUAGES: Tuple[Language, ...] = (
    Language("en", "English", "English"),
    Language("ru", "Русский", "Russian"),
)

LANGUAGES_BY_CODE: Dict[str, Language] = {
    language.code: language for language in LANGUAGES
}
SUPPORTED_CODES: Tuple[str, ...] = tuple(LANGUAGES_BY_CODE)

_catalogs: Dict[str, Dict[str, str]] = {}
_active_language: str = config.default_language


def catalog_path(code: str) -> str:
    """Absolute path to a language catalog file."""
    return os.path.join(CATALOG_DIR, f"{code}.json")


def load_catalog(code: str) -> Dict[str, str]:
    """Load and cache a catalog; a broken file yields an empty catalog."""
    if code in _catalogs:
        return _catalogs[code]

    catalog: Dict[str, str] = {}
    try:
        with open(catalog_path(code), encoding="utf-8") as handle:
            raw = json.load(handle)
        if isinstance(raw, dict):
            catalog = {
                str(key): str(value)
                for key, value in raw.items()
                if isinstance(value, str)
            }
        else:
            logger.warning("Language catalog %s is not an object", code)
    except (OSError, ValueError) as exc:
        logger.warning("Cannot load language catalog %s: %s", code, exc)

    _catalogs[code] = catalog
    return catalog


def validate_language(value: object) -> str:
    """Return a supported language code, falling back to the default."""
    if isinstance(value, str) and value in LANGUAGES_BY_CODE:
        return value
    return config.default_language


def set_language(code: str) -> str:
    """Activate a language for every later ``tr()`` call."""
    global _active_language
    _active_language = validate_language(code)
    return _active_language


def get_language() -> str:
    """The language code currently used by ``tr()``."""
    return _active_language


def language_info(code: Optional[str] = None) -> Language:
    """Return the Language record for a code (or for the active language)."""
    return LANGUAGES_BY_CODE[
        validate_language(code if code is not None else _active_language)
    ]


def tr(key: str, **kwargs: object) -> str:
    """Translate a message ID, falling back to English and then to the key.

    Keyword arguments are substituted into ``{name}`` placeholders. A missing
    catalog or key never raises: the English text or the key itself is shown.
    """
    text = load_catalog(_active_language).get(key)
    if text is None:
        text = load_catalog(config.default_language).get(key)
    if text is None:
        logger.warning("Missing translation key: %s", key)
        return key

    try:
        return text.format(**kwargs)
    except (KeyError, IndexError, ValueError) as exc:
        logger.warning("Bad placeholders for %s: %s", key, exc)
    return text


def _normalize_locale(value: str) -> str:
    """Reduce ``ru_RU.UTF-8`` / ``ru-RU`` to a ``language_REGION`` form."""
    return value.split(".", 1)[0].split("@", 1)[0].replace("-", "_")


def match_locale(value: str) -> Optional[str]:
    """Map an OS locale string to a supported language code, or None."""
    normalized = _normalize_locale(value.strip())
    if not normalized:
        return None
    if normalized in LANGUAGES_BY_CODE:
        return normalized

    language, _, _region = normalized.partition("_")
    language = language.lower()
    if language in LANGUAGES_BY_CODE:
        return language
    return None


def _os_locale_names() -> list:
    """Best-effort list of locale names reported by the interpreter."""
    names = []
    try:
        current = locale.getlocale()[0]
        if current:
            names.append(current)
    except (TypeError, ValueError):
        pass

    getdefaultlocale = getattr(locale, "getdefaultlocale", None)
    if getdefaultlocale is not None:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                default = getdefaultlocale()[0]
            if default:
                names.append(default)
        except (TypeError, ValueError):
            pass
    return names


def detect_system_language(env: Optional[Mapping[str, str]] = None) -> str:
    """Pick the initial language from the OS locale.

    Args:
        env: Environment mapping to inspect; when given, the interpreter's own
            locale is not consulted, which keeps tests deterministic.

    Returns:
        A supported language code; the default when nothing matches.
    """
    environment = os.environ if env is None else env
    candidates = []
    for name in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        value = environment.get(name)
        if value:
            candidates.extend(value.split(":"))

    if env is None:
        candidates.extend(_os_locale_names())

    for candidate in candidates:
        code = match_locale(candidate)
        if code:
            return code
    return config.default_language
