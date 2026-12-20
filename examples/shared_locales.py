"""The same locales/<lng>/translation.json files a React app loads with i18next, read on
the Python side (for example in a Django view, a FastAPI handler or a Celery task).

    python examples/shared_locales.py
"""

from pathlib import Path

from i18next_py import I18next

i18n = I18next(lng="en", fallback_lng="en")
i18n.load_directory(Path(__file__).parent / "locales")

print(i18n.t("welcome", name="Ada"))
print(i18n.t("cart.items", count=0))
print(i18n.t("cart.items", count=3))
print(i18n.t("order.shipped", id=1042, context="express"))
print(i18n.t("footer"))

# One translator per request or job keeps the language out of shared state.
de = i18n.get_fixed_t("de")
print(de("welcome", name="Jonas"))
print(de("cart.items", count=1))
print(de("footer"))  # falls back to English

ur = i18n.get_fixed_t("ur")
print(f"{ur('cart.items', count=2)} ({i18n.dir('ur')})")
