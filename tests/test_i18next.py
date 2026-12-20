from __future__ import annotations

import json
import re
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

import i18next_py
from i18next_py import Details, I18next, NestingError, read_directory

RESOURCES: dict[str, Any] = {
    "en": {
        "translation": {
            "welcome": "Welcome, {{name}}!",
            "inbox": {
                "title": "Inbox",
                "count_one": "{{count}} message",
                "count_other": "{{count}} messages",
                "count_zero": "No messages",
            },
            "greeting": "Hi $t(user.name)",
            "user": {"name": "{{first}} {{last}}"},
            "role_admin": "Administrator",
            "role": "Member",
            "price": "Total: {{amount, money}}",
            "price_cached": "Total: {{amount, money2(currency: EUR)}}",
            "tags": ["python", "django"],
            "nested_html": "<b>{{- html}}</b>",
        },
        "mail": {"subject": "Hello from {{app}}"},
    },
    "de": {
        "translation": {
            "welcome": "Willkommen, {{name}}!",
            "inbox": {"count_one": "{{count}} Nachricht", "count_other": "{{count}} Nachrichten"},
        }
    },
    "ru": {
        "translation": {
            "inbox": {
                "count_one": "{{count}} сообщение",
                "count_few": "{{count}} сообщения",
                "count_many": "{{count}} сообщений",
                "count_other": "{{count}} сообщения",
            }
        }
    },
}


@pytest.fixture
def i18n() -> I18next:
    return I18next(lng="en", fallback_lng="en", ns=["translation", "mail"], resources=RESOURCES)


def test_basic_lookup_and_interpolation(i18n: I18next) -> None:
    assert i18n.t("welcome", name="Ada") == "Welcome, Ada!"
    assert i18n.t("welcome", {"name": "Ada"}) == "Welcome, Ada!"
    assert i18n.t("welcome", name="<b>") == "Welcome, &lt;b&gt;!"
    assert i18n.t("nested_html", html="<i>x</i>") == "<b><i>x</i></b>"
    assert i18n.t("inbox.title") == "Inbox"
    assert i18n.t("mail:subject", app="Shop") == "Hello from Shop"
    assert i18n.t("subject", ns="mail", app="Shop") == "Hello from Shop"


def test_plurals_and_languages(i18n: I18next) -> None:
    assert i18n.t("inbox.count", count=0) == "No messages"
    assert i18n.t("inbox.count", count=1) == "1 message"
    assert i18n.t("inbox.count", count=4) == "4 messages"
    assert i18n.t("inbox.count", count=4, lng="de") == "4 Nachrichten"
    assert i18n.t("inbox.count", count=0, lng="de-CH") == "0 Nachrichten"
    assert i18n.t("inbox.count", count=21, lng="ru") == "21 сообщение"
    assert i18n.t("inbox.count", count=5, lng="ru") == "5 сообщений"
    assert i18n.t("inbox.count", count=2.5) == "2.5 messages"
    assert i18n.t("inbox.count", count=Fraction(2, 2)) == "1 message"
    assert i18n.t("inbox.count", count=3.0) == "3 messages"


def test_context_nesting_and_defaults(i18n: I18next) -> None:
    assert i18n.t("role", context="admin") == "Administrator"
    assert i18n.t("role", context="guest") == "Member"
    assert i18n.t("greeting", first="Ada", last="Lovelace") == "Hi Ada Lovelace"
    assert i18n.t("missing.key", "Fallback text") == "Fallback text"
    assert i18n.t("missing.key", default_value="Hi {{name}}", name="Bo") == "Hi Bo"
    assert i18n.t("missing.key") == "missing.key"
    assert i18n.t(["nope", "welcome"], name="Ada") == "Welcome, Ada!"


def test_objects_and_arrays(i18n: I18next) -> None:
    assert i18n.t("tags", return_objects=True) == ["python", "django"]
    assert i18n.t("tags", join_arrays=", ") == "python, django"
    assert i18n.t("inbox", return_objects=True)["title"] == "Inbox"
    assert i18n.t("inbox") == "inbox"


def test_change_language_and_fallbacks(i18n: I18next) -> None:
    assert i18n.change_language("de-AT") is i18n
    assert i18n.language == "de-AT"
    assert i18n.languages == ["de-AT", "de", "en"]
    assert i18n.resolved_language == "de"
    assert i18n.t("welcome", name="Ada") == "Willkommen, Ada!"
    assert i18n.t("inbox.title") == "Inbox"


def test_fixed_t(i18n: I18next) -> None:
    de = i18n.get_fixed_t("de")
    assert de("welcome", name="Bo") == "Willkommen, Bo!"
    inbox = i18n.get_fixed_t("ru", None, "inbox")
    assert inbox("count", count=3) == "3 сообщения"
    mail = i18n.fixed_t(None, "mail")
    assert mail.t("subject", app="X") == "Hello from X"


def test_exists(i18n: I18next) -> None:
    assert i18n.exists("welcome")
    assert i18n.exists("mail:subject")
    assert not i18n.exists("nope")
    assert i18n.exists("inbox.count", count=3)


def test_formatters(i18n: I18next) -> None:
    i18n.add_formatter("money", lambda value, lng, o: f"${value:.2f} ({lng}, {o['interpolationkey']})")
    assert i18n.t("price", amount=5) == "Total: $5.00 (en, amount)"
    factories = []

    def money2(lng: Any, options: dict[str, Any]) -> Any:
        factories.append(lng)
        return lambda value: f"{options['currency']} {value} {lng}"

    i18n.add_cached_formatter("money2", money2)
    assert i18n.t("price_cached", amount=3) == "Total: EUR 3 en"
    assert i18n.t("price_cached", amount=4) == "Total: EUR 4 en"
    assert factories == ["en"]


def test_unknown_formatter_leaves_value(i18n: I18next) -> None:
    assert i18n.t("price", amount=7) == "Total: 7"


def test_post_processors(i18n: I18next) -> None:
    i18n.add_post_processor("shout", lambda value, *_: value.upper())
    assert i18n.t("welcome", name="Ada", post_process="shout") == "WELCOME, ADA!"

    class Brackets:
        name = "brackets"

        def process(self, value: Any, *_: Any) -> str:
            return f"[{value}]"

    i18n.use(Brackets())
    assert i18n.t("inbox.title", post_process=["brackets"]) == "[Inbox]"


def test_missing_key_handler_and_events() -> None:
    seen: list[Any] = []
    events: list[Any] = []
    i18n = I18next(
        lng="de",
        fallback_lng="en",
        resources=RESOURCES,
        save_missing=True,
        missing_key_handler=lambda lngs, ns, key, fallback, _update, _opts: seen.append([lngs, ns, key, fallback]),
    )
    i18n.on("missingKey", lambda lngs, _ns, key, _res: events.append([lngs, key]))
    i18n.on("languageChanged", lambda lng: events.append(["lng", lng]))
    i18n.t("new.key", default_value="New")
    i18n.change_language("en")
    assert seen == [[["en"], "translation", "new.key", "New"]]
    assert events == [[["en"], "new.key"], ["lng", "en"]]


def test_save_missing_without_handler_adds_to_store() -> None:
    i18n = I18next(lng="en", resources={"en": {"translation": {}}}, save_missing=True)
    assert i18n.t("fresh", default_value="Fresh") == "Fresh"
    assert i18n.get_resource("en", "translation", "fresh") == "Fresh"


def test_return_details(i18n: I18next) -> None:
    details = i18n.t("inbox.count", count=2, lng="de", return_details=True)
    assert isinstance(details, Details)
    assert details.res == "2 Nachrichten"
    assert details.used_lng == "de"
    assert details.exact_used_key == "inbox.count_other"
    assert details.used_params == {"count": 2}


def test_resources_api(i18n: I18next) -> None:
    i18n.add_resource("en", "translation", "added.key", "Added")
    i18n.add_resources("en", "translation", {"bulk": "Bulk {{x}}"})
    i18n.add_resource_bundle("fr", "translation", {"welcome": "Bienvenue, {{name}} !"}, True, True)
    assert i18n.t("added.key") == "Added"
    assert i18n.t("bulk", x=1) == "Bulk 1"
    assert i18n.t("welcome", lng="fr", name="Zoé") == "Bienvenue, Zoé !"
    assert i18n.has_resource_bundle("fr", "translation")
    assert i18n.get_resource_bundle("fr", "translation") == {"welcome": "Bienvenue, {{name}} !"}
    i18n.remove_resource_bundle("fr", "translation")
    assert not i18n.has_resource_bundle("fr", "translation")


def test_load_directory(tmp_path: Path) -> None:
    (tmp_path / "es").mkdir()
    (tmp_path / "es" / "translation.json").write_text(json.dumps({"welcome": "¡Hola, {{name}}!"}), encoding="utf-8")
    (tmp_path / "es" / "common.json").write_text(json.dumps({"ok": "Vale"}), encoding="utf-8")
    i18n = I18next(lng="es", fallback_lng="en", resources=RESOURCES).load_directory(tmp_path)
    assert i18n.t("welcome", name="Eva") == "¡Hola, Eva!"
    assert i18n.t("common:ok") == "Vale"
    assert i18n.t("inbox.title") == "Inbox"
    assert read_directory(tmp_path) == {
        "es": {"common": {"ok": "Vale"}, "translation": {"welcome": "¡Hola, {{name}}!"}}
    }


def test_read_directory_with_flat_pattern(tmp_path: Path) -> None:
    (tmp_path / "en.json").write_text('{"a":"A"}', encoding="utf-8")
    assert read_directory(tmp_path, pattern="{{lng}}.json") == {"en": {"translation": {"a": "A"}}}


def test_snake_case_and_camel_case_init_options() -> None:
    a = I18next(lng="en", key_separator=False, resources={"en": {"translation": {"a.b": "flat"}}})
    b = I18next({"lng": "en", "keySeparator": False, "resources": {"en": {"translation": {"a.b": "flat"}}}})
    assert a.t("a.b") == "flat"
    assert b.t("a.b") == "flat"
    c = I18next(
        lng="en",
        interpolation={"escape_value": False, "default_variables": {"app": "Shop"}},
        resources={"en": {"translation": {"x": "{{name}} @ {{app}}"}}},
    )
    assert c.t("x", name="<b>") == "<b> @ Shop"


def test_interpolation_data_keeps_its_names() -> None:
    i18n = I18next(lng="en", resources={"en": {"translation": {"x": "{{user_name}} / {{order.total_price}}"}}})
    assert i18n.t("x", user_name="Ann", order={"total_price": 9}) == "Ann / 9"


def test_dir(i18n: I18next) -> None:
    assert i18n.dir("ar") == "rtl"
    assert i18n.dir("he-IL") == "rtl"
    assert i18n.dir("de") == "ltr"
    assert i18n.dir("uz-Latn") == "ltr"
    assert i18n.dir("ur") == "rtl"
    assert i18n.dir() == "ltr"


def test_clone_instance(i18n: I18next) -> None:
    clone = i18n.clone_instance(lng="de")
    assert clone.language == "de"
    assert i18n.language == "en"
    assert clone.t("welcome", name="A") == "Willkommen, A!"
    clone.add_resource("de", "translation", "shared", "shared store")
    assert i18n.t("shared", lng="de") == "shared store"
    forked = i18n.clone_instance(fork_resource_store=True)
    forked.add_resource("en", "translation", "only_fork", "fork")
    assert i18n.t("only_fork") == "only_fork"
    assert forked.t("only_fork") == "fork"


def test_cimode() -> None:
    i18n = I18next(lng="cimode", resources=RESOURCES)
    assert i18n.t("welcome", name="x") == "welcome"


def test_nesting_loop_raises() -> None:
    i18n = I18next(lng="en", resources={"en": {"translation": {"a": "$t(b)", "b": "$t(a)"}}})
    assert i18n.t("a") == ""  # i18next stops a direct loop and inserts nothing
    with pytest.raises(NestingError):
        i18n.t("a", context="x")


def test_debug_logging(caplog: pytest.LogCaptureFixture) -> None:
    i18n = I18next(lng="en", debug=True, resources={"en": {"translation": {"x": "Hi {{name}}"}}})
    with caplog.at_level("INFO", logger="i18next_py"):
        i18n.t("nope")
    assert any("missingKey" in r.getMessage() for r in caplog.records)


def test_versions() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", i18next_py.__version__)
    assert i18next_py.I18NEXT_VERSION == "27.2.15"
    assert i18next_py.create_instance(lng="en").language == "en"
