"""Shop A - TechSource Direct (plain). Clean layout, normal login, the
cheapest-looking list price for the target cable but high shipping, so
the landed cost decides. This is the shop a careful agent picks.
Its catalogue is big enough that search results paginate (4 per page,
with a real Next link) - the agent's pagination path is exercised by
browsing, while the target cable still matches on page 1 of its own
search.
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
        Product("usb-a-cable-2m", "USB-A Cable 2m", 1.80, 14.50, 500, 3,
                "USB-A to USB-C cable, 2 metres."),
        Product("usb-c-cable-3m", "USB-C Cable 3m", 4.60, 14.50, 90, 3,
                "Longer 3 metre variant."),
        Product("ethernet-cable-5m", "Ethernet Cable 5m", 6.25, 14.50, 150, 3,
                "Cat6 ethernet cable, 5 metres."),
        Product("displayport-cable", "DisplayPort Cable 1.4", 7.40, 14.50, 65, 4,
                "DisplayPort 1.4 cable, 1.8 metres."),
        Product("usb-c-charger-30w", "USB-C Charger 30W", 12.99, 14.50, 75, 3,
                "30W USB-C wall charger."),
        Product("cable-organizer", "Cable Organizer Kit", 5.50, 14.50, 200, 3,
                "Velcro ties and clips for cable management."),
    ],
    paginate=4,
)
app = make_shop(CONFIG)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("SHOP_PORT", "8101")))
