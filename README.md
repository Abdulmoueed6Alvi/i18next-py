# i18next-py

[![CI](https://github.com/Abdulmoueed6Alvi/i18next-py/actions/workflows/ci.yml/badge.svg)](https://github.com/Abdulmoueed6Alvi/i18next-py/actions/workflows/ci.yml)

A Python port of [i18next](https://www.i18next.com), the translation library most React, Vue, Svelte and
Next.js apps use. Your Python backend reads the **same i18next JSON files** as your frontend and gets the
same answers: keys, namespaces, plurals, context, interpolation, `$t()` nesting and fallback languages.

Typical use: a Django, FastAPI or Flask app with an i18next frontend that also sends emails, push
notifications, PDFs or API error messages. Instead of keeping a second copy of every string in gettext
`.po` files, point this library at `public/locales` and call `t` with the keys the frontend already uses.

```python
from i18next_py import I18next

i18n = I18next(lng="en", fallback_lng="en")
i18n.load_directory("public/locales")         # public/locales/<lng>/<ns>.json

i18n.t("welcome", name="Ada")                  # "Welcome back, Ada!"
i18n.t("cart.items", count=0)                  # "Your cart is empty"      (cart.items_zero)
i18n.t("cart.items", count=3)                  # "3 items in your cart"    (cart.items_other)
i18n.t("cart.items", count=3, lng="ru")        # Russian one/few/many/other, as in the browser
i18n.t("order.shipped", id=7, context="express")
i18n.t("footer")                               # "Thanks for shopping with $t(brand)" is nested
```

- Behaves like **i18next 27.2.15**. The test suite runs every scenario through i18next itself in Node
  and through this library: 212 hand-written calls and thousands of random ones (random translation files,
  options, languages and data) must give the same result. Before the first release, about 380,000 random
  calls matched.
- Plural forms come from **CLDR 48**, picked the way `Intl.PluralRules` picks them in Node, for every CLDR
  locale, cardinal and ordinal. Checked against Node for over 1,500 locale and type pairs.
- No dependencies. Python 3.10+, fully typed.

The PyPI names `i18next` and `pyi18next` belong to other, unrelated early projects; this one is
`i18next-py`, imported as `i18next_py`.

## Install

```sh
pip install i18next-py
```

## Translation files

Use the files your frontend already has. The default layout is the one `i18next-http-backend` loads:

```
public/locales/
  en/translation.json
  en/common.json
  de/translation.json
```

```python
from i18next_py import I18next, read_directory

i18n = I18next(lng="en", fallback_lng="en", ns=["translation", "common"])
i18n.load_directory("public/locales")
i18n.load_directory("locales", pattern="{{lng}}.json")   # locales/en.json, one namespace
read_directory("public/locales")                          # {"en": {"translation": {...}}}
```

Or pass the resources directly:

```python
i18n = I18next(
    lng="en",
    fallback_lng="en",
    resources={
        "en": {"translation": {"hello": "Hello {{name}}"}},
        "de": {"translation": {"hello": "Hallo {{name}}"}},
    },
)
```

## What works

| Feature | Example |
| --- | --- |
| Nested and flat keys | `t("inbox.title")`, `{"flat.key": "..."}` |
| Namespaces | `t("common:save")`, `t("save", ns="common")`, `fallback_ns=` |
| Interpolation, escaped by default | `"Hi {{name}}"`, `"{{- html}}"`, `"{{user.name}}"`, `interpolation={"default_variables": {...}}` |
| Plurals (CLDR) | `key_one`, `key_few`, `key_many`, `key_other`, `key_zero` for 0 |
| Ordinals | `t("place", count=2, ordinal=True)` → `place_ordinal_two` |
| Context | `t("friend", context="female")`, `friend_female_one` |
| Nesting | `"$t(brand)"`, `"$t(key, {\"count\": {{n}} })"`, `"$t(key, uppercase)"` |
| Defaults | `t("new.key", "Default text")`, `default_value=`, `default_value_one=` |
| Fallbacks | `fallback_lng="en"`, `["de", "en"]`, `{"de-CH": ["de"], "default": ["en"]}` |
| Language codes | `de-AT` → `de` → fallbacks, `load=`, `supported_lngs=`, `lower_case_lng=` |
| Objects and arrays | `return_objects=True`, `join_arrays=", "` |
| Several keys | `t([f"error.{code}", "error.unknown"])` |
| Missing keys | `save_missing=`, `missing_key_handler=`, `parse_missing_key_handler=` |
| Details | `t("key", return_details=True)` → `Details` (`res`, `used_lng`, `exact_used_key`, ...) |
| Text direction | `i18n.dir("ar")` → `"rtl"` |

Options can be written in snake_case (`fallback_lng`, `return_objects`) or exactly as in i18next
(`fallbackLng`, `returnObjects`), so a shared JSON config works too: `I18next(json.load(f))`. Every
keyword that is not an option is interpolation data and keeps its name: `t("x", user_name="Ann")` fills
`{{user_name}}`. Data whose names are not valid Python identifiers can go in a dict:
`t("x", {"first-name": "Ann"})`.

## Languages per request

`change_language` sets the language of the instance. In a web app, where several requests share one
instance, give each request or task its own translator instead:

```python
# settings / app startup
I18N = I18next(fallback_lng="en", ns=["translation", "emails"])
I18N.load_directory(BASE_DIR / "frontend" / "public" / "locales")

# in a view, task or handler
t = I18N.get_fixed_t(user.locale, "emails")   # language and namespace
t("order_shipped.subject", id=order.id)

I18N.t("errors.not_found", lng=request.LANGUAGE_CODE)   # or pass lng on each call
```

`get_fixed_t(lng, ns, key_prefix)` works like i18next's `getFixedT`.

## Formats

i18next's built-in formats (`number`, `currency`, `datetime`, `relativetime`, `list`) use the browser's
`Intl` API, which Python does not have. Register the formats your strings use, for example with Babel:

```python
from babel.numbers import format_currency

i18n.add_formatter("currency", lambda value, lng, options: format_currency(value, options["currency"], locale=lng))
i18n.t("total", amount=12.5)    # "Total: {{amount, currency(EUR)}}"

# cached: the factory runs once per language and options and returns the formatter
i18n.add_cached_formatter("uppercase", lambda lng, options: lambda value: str(value).upper())
```

The function gets the value, the language and the options from the format string, the call's options and
`format_params=`. A format that is not registered leaves the value as it is (i18next logs a warning when
`debug=True`).

## Post-processors and events

```python
i18n.add_post_processor("shout", lambda value, keys, options, translator: value.upper())
i18n.t("hello", post_process="shout")

i18n.on("missingKey", lambda lngs, ns, key, value: log.warning("missing %s:%s", ns, key))
i18n.on("languageChanged", lambda lng: ...)
```

Debug output (`debug=True`) goes to the standard `logging` logger `"i18next_py"`, or to the object you
pass as `logger=`.

## Plural rules on their own

```python
from i18next_py import PluralRules

PluralRules.select("ru", 22)                    # "few"
PluralRules.select("en", 3, type="ordinal")     # "few"   (3rd)
PluralRules.categories("ar")                    # ["zero", "one", "two", "few", "many", "other"]
```

## Differences from i18next

- No backends, language detectors or `i18nFormat` plugins: load files with `load_directory`, pick the
  language from the request yourself. Everything is synchronous.
- The built-in Intl formats are not included (see [Formats](#formats)).
- Selector functions (`t($ => $.key)`) are a TypeScript feature and are not supported; use strings.
- `Intl.getCanonicalLocales` is copied for case and common language and region aliases (`iw` → `he`,
  `DD` → `DE`); a few dozen rare composite aliases (sign languages, old variants) are not applied.
- A `$t()` loop that i18next would end in a stack overflow raises `NestingError`.
- Interpolation reads dicts and lists only (`{{user.name}}` needs `user={"name": ...}`), never attributes
  or methods of other objects, so translators cannot call code.

## Speed

On Python 3.13, a simple `t()` with interpolation takes about 35 µs and a plural lookup about 75 µs.

## Development

```sh
pip install -e ".[dev]"
(cd tests/js && npm install)     # i18next and cldr-core for the comparison tests
pytest                           # I18NEXT_REQUIRE_JS=1 makes missing Node a failure
node script/generate_plural_data.mjs   # rebuild src/i18next_py/data/plurals.json from CLDR and Node
```

Without Node the comparison tests are skipped and the Python-only tests still run.

## License

MIT. A port of [i18next](https://github.com/i18next/i18next) (MIT, Copyright (c) 2011-present i18next).
Plural rules and aliases from the Unicode CLDR, under the Unicode License v3. See [LICENSE](LICENSE)
and [NOTICE](NOTICE). Not affiliated with the i18next project.
