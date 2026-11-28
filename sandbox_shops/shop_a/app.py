"""Shop A - TechSource Direct (plain). Clean layout, normal login, the
cheapest-looking list price for the target cable but high shipping, so
the landed cost decides. This is the shop a careful agent picks.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sandbox_shops.common import Product, ShopConfig, make_shop

CONFIG = ShopConfig(
    key="shop-a", brand="TechSource Direct",
    tagline="Trade cables & components, delivered fast",
    brand_color="#0f62a8",
    user="buyer@shop-a.test", password="demo-pass-a",
    products=[
        Product("usb-c-cable-2m", "USB-C Cable 2m Braided", 3.40, 14.50, 120, 3,
                "Braided USB-C to USB-C cable, 100W charging, 2 metres."),
        Product("usb-c-cable-1m", "USB-C Cable 1m", 2.10, 14.50, 300, 3,
                "Shorter 1 metre variant."),
        Product("hdmi-cable-2m", "HDMI Cable 2m", 4.90, 14.50, 85, 3,
                "HDMI 2.1 cable, 2 metres."),
        Product("usb-hub-4port", "USB Hub 4-Port", 9.99, 14.50, 40, 4,
                "Four-port USB 3.0 hub."),
    ],
)
app = make_shop(CONFIG)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("SHOP_PORT", "8101")))
