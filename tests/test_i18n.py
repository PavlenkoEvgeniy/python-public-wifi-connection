"""Tests for interface language catalogs and locale detection."""

import json
import os
import re

from public_wifi_portal import config, i18n
from public_wifi_portal.config import config as app_config

PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _catalog(code):
    with open(i18n.catalog_path(code), encoding="utf-8") as handle:
        return json.load(handle)


class TestCatalogs:
    """The English and Russian catalogs stay in sync."""

    def test_key_parity(self):
        en = _catalog("en")
        ru = _catalog("ru")
        assert set(en) == set(ru)

    def test_placeholder_parity(self):
        en = _catalog("en")
        ru = _catalog("ru")
        for key, english_text in en.items():
            assert set(PLACEHOLDER.findall(english_text)) == set(
                PLACEHOLDER.findall(ru[key])
            ), key

    def test_no_empty_strings(self):
        for code in ("en", "ru"):
            for key, value in _catalog(code).items():
                assert value.strip(), f"{code}:{key} is empty"


class TestCatalogsLoading:
    """Catalog loading is forgiving and cached."""

    def test_loads_real_catalog(self):
        catalog = i18n.load_catalog("en")
        assert catalog["app.title"] == "Public Wi-Fi Portal"

    def test_missing_catalog_is_empty(self, monkeypatch, tmp_path, caplog):
        monkeypatch.setattr(i18n, "CATALOG_DIR", str(tmp_path))
        i18n._catalogs.clear()
        assert i18n.load_catalog("xx") == {}
        assert "Cannot load language catalog" in caplog.text

    def test_malformed_json_is_empty(self, monkeypatch, tmp_path):
        (tmp_path / "xx.json").write_text("{broken", encoding="utf-8")
        monkeypatch.setattr(i18n, "CATALOG_DIR", str(tmp_path))
        i18n._catalogs.clear()
        assert i18n.load_catalog("xx") == {}

    def test_non_object_catalog_is_empty(self, monkeypatch, tmp_path, caplog):
        (tmp_path / "xx.json").write_text('["a"]', encoding="utf-8")
        monkeypatch.setattr(i18n, "CATALOG_DIR", str(tmp_path))
        i18n._catalogs.clear()
        assert i18n.load_catalog("xx") == {}
        assert "is not an object" in caplog.text

    def test_non_string_values_are_skipped(self, monkeypatch, tmp_path):
        (tmp_path / "xx.json").write_text('{"a": "ok", "b": 1}', encoding="utf-8")
        monkeypatch.setattr(i18n, "CATALOG_DIR", str(tmp_path))
        i18n._catalogs.clear()
        assert i18n.load_catalog("xx") == {"a": "ok"}

    def test_cache_is_reused(self, monkeypatch):
        first = i18n.load_catalog("en")
        monkeypatch.setattr(i18n, "CATALOG_DIR", "/does/not/exist")
        assert i18n.load_catalog("en") is first


class TestLanguageSelection:
    """Active language helpers."""

    def test_validate_language(self):
        assert i18n.validate_language("ru") == "ru"
        assert i18n.validate_language("de") == "en"
        assert i18n.validate_language(None) == "en"

    def test_set_and_get_language(self):
        assert i18n.set_language("ru") == "ru"
        assert i18n.get_language() == "ru"
        assert i18n.set_language("nope") == "en"

    def test_language_info(self):
        assert i18n.language_info("ru").native_name == "Русский"
        i18n.set_language("ru")
        assert i18n.language_info().code == "ru"
        assert i18n.language_info("en").english_name == "English"

    def test_supported_codes_contains_both(self):
        assert set(i18n.SUPPORTED_CODES) == {"en", "ru"}


class TestTranslations:
    """tr() falls back gracefully and never raises."""

    def test_translates_to_active_language(self):
        i18n.set_language("ru")
        assert i18n.tr("status.online") == "Интернет доступен"

    def test_formats_placeholders(self):
        i18n.set_language("en")
        assert i18n.tr("about.author", author="Alice") == "Author: Alice"

    def test_missing_key_in_active_falls_back_to_english(self):
        i18n.set_language("ru")
        i18n._catalogs["ru"] = {"only.ru": "только"}
        assert i18n.tr("status.online") == "Internet available"

    def test_completely_missing_key_returns_key(self, caplog):
        assert i18n.tr("no.such.key") == "no.such.key"
        assert "Missing translation key" in caplog.text

    def test_bad_placeholders_return_unformatted_text(self, caplog):
        i18n._catalogs["en"] = {"greet": "Hello {name}"}
        assert i18n.tr("greet", other=1) == "Hello {name}"
        assert "Bad placeholders" in caplog.text

    def test_unexpected_format_error_is_handled(self, caplog):
        i18n._catalogs["en"] = {"broken": "Value {0}"}
        assert i18n.tr("broken", name="x") == "Value {0}"
        assert "Bad placeholders" in caplog.text


class TestLocaleMatching:
    """OS locale strings map to supported codes."""

    def test_matches_language_region_and_encoding(self):
        assert i18n.match_locale("ru_RU.UTF-8") == "ru"
        assert i18n.match_locale("ru-RU") == "ru"
        assert i18n.match_locale("ru") == "ru"
        assert i18n.match_locale("en_US.UTF-8") == "en"
        assert i18n.match_locale("en") == "en"

    def test_unknown_locale(self):
        assert i18n.match_locale("de_DE.UTF-8") is None
        assert i18n.match_locale("   ") is None
        assert i18n.match_locale("C") is None


class TestSystemLanguage:
    """detect_system_language inspects environment variables and locale."""

    def test_env_priority(self):
        env = {"LANG": "en_US.UTF-8", "LC_ALL": "ru_RU.UTF-8"}
        assert i18n.detect_system_language(env) == "ru"

    def test_language_list_uses_first_supported(self):
        env = {"LANGUAGE": "de_DE:ru_RU"}
        assert i18n.detect_system_language(env) == "ru"

    def test_no_match_defaults_to_english(self):
        assert i18n.detect_system_language({"LANG": "de_DE.UTF-8"}) == "en"
        assert i18n.detect_system_language({}) == config.config.default_language

    def test_env_none_uses_os_locale(self, monkeypatch):
        for name in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setattr(i18n, "_os_locale_names", lambda: ["ru_RU.UTF-8"])
        assert i18n.detect_system_language() == "ru"

    def test_os_locale_helpers(self, monkeypatch):
        monkeypatch.setattr(i18n.locale, "getlocale", lambda: ("ru_RU", "UTF-8"))
        monkeypatch.setattr(i18n.locale, "getdefaultlocale", lambda: (None, None), raising=False)
        assert i18n._os_locale_names() == ["ru_RU"]

    def test_os_locale_errors_are_ignored(self, monkeypatch):
        def raise_error(*args, **kwargs):
            raise ValueError("broken locale")

        monkeypatch.setattr(i18n.locale, "getlocale", raise_error)
        monkeypatch.delattr(i18n.locale, "getdefaultlocale", raising=False)
        assert i18n._os_locale_names() == []

    def test_getdefaultlocale_is_used_when_available(self, monkeypatch):
        monkeypatch.setattr(i18n.locale, "getlocale", lambda: (None, None))
        monkeypatch.setattr(
            i18n.locale, "getdefaultlocale", lambda: ("ru_RU", "UTF-8"), raising=False
        )
        assert i18n._os_locale_names() == ["ru_RU"]

    def test_getdefaultlocale_none_or_error(self, monkeypatch):
        monkeypatch.setattr(i18n.locale, "getlocale", lambda: (None, None))
        monkeypatch.setattr(i18n.locale, "getdefaultlocale", lambda: (None, None), raising=False)
        assert i18n._os_locale_names() == []

        def raise_error():
            raise TypeError("bad")

        monkeypatch.setattr(i18n.locale, "getdefaultlocale", raise_error, raising=False)
        assert i18n._os_locale_names() == []
