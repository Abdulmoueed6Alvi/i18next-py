# Changelog

All notable changes to this project are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-20

First release, following i18next 27.2.15.

### Added

- `I18next` with `t`, `exists`, `change_language`, `get_fixed_t` (language, namespace, key prefix), `dir`,
  `clone_instance`, resource methods and events (`on`, `off`, `once`).
- Keys, nested objects, flat keys, namespaces (`ns:key`, `ns=`, `fallback_ns`), natural-language keys, custom key
  and namespace separators.
- Plurals with the CLDR 48 rules that Node's `Intl.PluralRules` uses (cardinal and ordinal, `_zero` for 0),
  context, plural context, default values per plural form. `PluralRules` can be used on its own.
- Interpolation (`{{var}}`, `{{- unescaped}}`, nested data, default variables, custom prefix and suffix,
  `skipOnVariables`), formats with your own formatters, `$t()` nesting with options and formats, post-processors.
- Fallback languages (string, list, per-language dict), `load`, `supported_lngs`, `lower_case_lng`, cimode,
  `return_objects`, `join_arrays`, `return_details`, missing-key handlers and `save_missing`.
- `load_directory` / `read_directory` for `locales/<lng>/<ns>.json`.
- Options in snake_case or camelCase.
- Tests that run hand-written and random scenarios through i18next in Node and through this library and compare
  every answer, and that check the plural rules against `Intl.PluralRules` for every CLDR locale.

[0.1.0]: https://github.com/Abdulmoueed6Alvi/i18next-py/releases/tag/v0.1.0
