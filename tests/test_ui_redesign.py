r"""UI redesign tests: Tailwind/PWA/a11y/responsive structure (static).

Run: .\.venv\Scripts\python.exe -m pytest tests/test_ui_redesign.py -q
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps" / "web"


def read(rel):
    return (WEB / rel).read_text(encoding="utf-8")


def all_tsx():
    parts = []
    for base in [WEB / "app", WEB / "components"]:
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.suffix in {".tsx", ".ts", ".css"}:
                parts.append(p.read_text(encoding="utf-8"))
    return "\n".join(parts)


def test_tailwind_setup():
    assert "@tailwindcss/postcss" in read("postcss.config.mjs")
    assert '@import "tailwindcss"' in read("app/globals.css")
    pkg = json.loads(read("package.json"))
    deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    assert "tailwindcss" in deps and "lucide-react" in pkg["dependencies"]


def test_pwa_assets_exist():
    assert (WEB / "app" / "manifest.ts").is_file()
    assert (WEB / "public" / "sw.js").is_file()
    assert (WEB / "public" / "icon-192.png").is_file()
    assert (WEB / "public" / "icon-512.png").is_file()
    assert (WEB / "app" / "icon.svg").is_file()
    manifest = read("app/manifest.ts")
    assert "theme_color" in manifest and "standalone" in manifest
    layout = read("app/layout.tsx")
    assert "themeColor" in layout and "Twiggy Genie" in layout


def test_responsive_layout_hooks():
    page = read("app/page.tsx")
    assert "h-dvh" in page  # dynamic viewport height for mobile keyboards
    assert "lg:grid-cols-" in page or "lg:grid" in page  # desktop two-column
    assert "cartOpen" in page  # mobile bottom-sheet/slide-over cart
    assert "lg:hidden" in page  # floating cart button below desktop
    assert "min-h-[44px]" in all_tsx()  # touch targets


def test_auth_card_collects_profile():
    auth = read("components/AuthCard.tsx")
    for field in ["Name", "Email", "Password", "City", "Diet", "Allergens", "budget"]:
        assert field.lower() in auth.lower(), field
    assert "Try with a test profile" in auth
    assert "eggetarian" in auth


def test_a11y_and_motion_basics():
    src = all_tsx()
    assert "aria-label" in src
    assert "aria-expanded" in src
    globals_css = read("app/globals.css")
    assert "prefers-reduced-motion" in globals_css
    assert ":focus-visible" in globals_css


def test_no_emoji_icons_in_ui_chrome():
    src = all_tsx()
    # common emoji ranges used as icons (food/misc symbols pictographs)
    emoji = re.findall(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", src)
    assert emoji == [], f"emoji found in UI source: {emoji[:10]}"


def test_tracking_and_cards_components():
    stepper = read("components/TrackingStepper.tsx")
    assert "OUT_FOR_DELIVERY" in (WEB / "components" / "types.ts").read_text(encoding="utf-8")
    assert "Cancel order" in stepper
    cards = read("components/Cards.tsx")
    assert "VegDot" in cards and "SpiceLevel" in cards and "Add" in cards
    page = read("app/page.tsx")
    assert "addFromCard" in page and "/cart/items" in page
