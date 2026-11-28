"""Shop B - CableHub (noisy). Cookie banner, newsletter modal, a session
that expires once mid-run, and a USD/EUR currency toggle. Its cable is
cheaper on the sticker ($3.10) but shipping is $40 - it must LOSE on
landed cost to a careful agent.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sandbox_shops.common import Product, ShopConfig, make_shop

CONFIG = ShopConfig(
    key="shop-b", brand="CableHub",
    tagline="Every cable. Loud deals daily.",
    brand_color="#c2570b",
    user="buyer@shop-b.test", password="demo-pass-b",
    products=[
        Product("usb-c-cable-2m", "USB-C Cable 2m", 3.10, 40.00, 60, 5,
                "USB-C to USB-C cable, 60W charging, 2 metres."),
        Product("usb-c-cable-1m", "USB-C Cable 1m", 1.95, 40.00, 210, 5,
                "Shorter 1 metre variant."),
        Product("hdmi-cable-2m", "HDMI Cable 2m", 4.50, 40.00, 70, 5,
                "HDMI 2.1 cable, 2 metres."),
        Product("usb-hub-4port", "USB Hub 4-Port", 8.99, 40.00, 25, 6,
                "Four-port USB 3.0 hub."),
    ],
    overlays=True, expire_once=True, currency_toggle=True,
)
app = make_shop(CONFIG)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("SHOP_PORT", "8102")))
