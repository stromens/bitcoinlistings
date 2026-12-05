#!/usr/bin/env python3
"""Precompute category-specific facets for /admin/browse (zero AI, deterministic).

Runs after build_browse.py (reads its output app/public/ps/c/*.json + tree.json) and writes
app/public/ps/f/<node>.json for every browse node whose items have real facet coverage.

Per node file (column arrays aligned with a gid-sorted list of the node's items):
  {"v":1, "n":<items in node>, "g":[gid...sorted], "f":[{"k","l","vals":[..],"c":[..],"m":[..],"cov":..}]}
  c[i] = index into vals for single-value facets (or bit 0 of a bitmask), -1 = not stated
  m[i] = bitmask of stated values for multi-value facets (0 = not stated)

Sources per item: title (product shard), product path, shop brand/type field, shop tags (raw catalogs).
Non-fatal: any error leaves the previous app/public/ps/f untouched.
"""
import json, os, sys, time, glob, shutil, base64, re, collections
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facet_rules as fr
import facet_units as fu
import facet_sources as fsrc

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
APP = os.path.join(ROOT, 'app')
PS = os.path.join(APP, 'public', 'ps')
C_DIR = os.environ.get('BROWSE_OUT') or os.path.join(PS, 'c')
F_DIR = os.environ.get('FACETS_OUT') or os.path.join(PS, 'f')
CRAWL = os.path.join(ROOT, 'crawl', 'products')

# ----------------------------------------------------------------------------- facet catalogue
# key -> (label, multi, value order or None for count order)
FACETS = {
    'brand': ('Brand', False, None),
    'cpu': ('CPU', False, ['AMD', 'Intel', 'Apple', 'Qualcomm', 'MediaTek']),
    'cpu_series': ('CPU series', False, None),
    'gpu': ('GPU', False, ['NVIDIA', 'AMD', 'Intel']),
    'vram': ('VRAM', False, None),
    'ram': ('RAM', True, None),
    'storage': ('Storage', True, None),
    'screen_panel': ('Panel type', True, ['Super AMOLED', 'AMOLED', 'QD-OLED', 'OLED', 'Mini-LED', 'Micro-LED', 'QLED', 'LTPO', 'IPS', 'VA', 'TN', 'LCD', 'E-ink']),
    'panel': ('Panel type', True, ['Super AMOLED', 'AMOLED', 'QD-OLED', 'OLED', 'Mini-LED', 'Micro-LED', 'QLED', 'LTPO', 'IPS', 'VA', 'TN', 'LCD', 'E-ink']),
    'net': ('Network', False, ['5G', '4G']),
    'screen_size': ('Screen size', False, None),
    'resolution': ('Resolution', False, ['8K', '6K', '5K', '4K', 'QHD', 'Full HD', 'HD']),
    'refresh': ('Refresh rate', False, ['60 Hz', '75–100 Hz', '120–144 Hz', '165–200 Hz', '240 Hz+']),
    'size': ('Size', True, fr.LETTER_ORDER),
    'size_num': ('Size (numeric)', True, None),
    'shoe_eu': ('EU size', True, None),
    'shoe_us': ('US size', True, None),
    'shoe_uk': ('UK size', True, None),
    'waist': ('Waist', True, None),
    'gender': ('Gender', True, ['Men', 'Women', 'Unisex', 'Kids']),
    'color': ('Color', True, [c for c, _ in fr.COLORS]),
    'platform': ('Platform', True, [p for p, _ in fr.GAME_PLATFORMS]),
    'drive_type': ('Type', False, None),
    'headphone_type': ('Type', False, ['True wireless', 'In-ear', 'Over-ear', 'On-ear']),
    'anc': ('Noise cancelling', False, ['Noise cancelling']),
    'connectivity': ('Connection', False, ['Wireless', 'Wired']),
    'case_size': ('Case size', False, ['Under 36 mm', '36–39 mm', '40–41 mm', '42–43 mm', '44 mm+']),
    'movement': ('Movement', False, ['Automatic', 'Quartz', 'Manual', 'Solar']),
    'format': ('Format', False, None),
    'tyre_width': ('Width', False, None),
    'tyre_rim': ('Rim (inch)', False, None),
    'volume': ('Volume', False, [x[0] for x in fu.VOLUME_ML]),
    'weight': ('Weight', False, [x[0] for x in fu.WEIGHT_G]),
    'pack': ('Pack size', False, None),
    'wattage': ('Wattage', False, None),
    'material': ('Material', False, None),
    'age': ('Age', False, None),
    'roast': ('Roast', False, None),
    'wine_type': ('Type', False, None),
    'gift_region': ('Region', False, None),
    'denom': ('Amount', False, None),
    'cable_len': ('Length', True, [x[0] for x in fu.LENGTH_M]),
    'connector': ('Connector', True, [x[0] for x in fu.CONNECTORS]),
    'usb_ver': ('USB version', False, ['USB 2.0', 'USB 3.x', 'USB 3.2 Gen 2', 'USB4']),
    'hdmi_ver': ('HDMI version', False, ['HDMI 1.x', 'HDMI 1.4', 'HDMI 2.0', 'HDMI 2.1']),
    'dp_ver': ('DisplayPort version', False, None),
    'ports': ('Ports', False, None),
    'mah': ('Capacity (mAh)', False, ['Under 5,000 mAh', '5,000–9,999 mAh', '10,000–19,999 mAh', '20,000–29,999 mAh', '30,000 mAh+']),
    'charger_w': ('Power', False, ['Under 10 W', '10–19 W', '20–29 W', '30–44 W', '45–64 W', '65–99 W', '100–149 W', '150–249 W', '250 W+']),
    'battery_type': ('Battery type', True, [x[0] for x in fu.BATT]),
    'wheel': ('Wheel size', False, ['12"', '14"', '16"', '18"', '20"', '24"', '26"', '27.5"', '28"', '29"']),
    'ddr': ('Memory type', False, ['DDR2', 'DDR3', 'DDR4', 'DDR5', 'LPDDR4', 'LPDDR5']),
    'os': ('Operating system', False, ['Windows 11 Pro', 'Windows 11 Home', 'Windows 11', 'Windows 10 Pro', 'Windows 10 Home', 'Windows 10', 'macOS', 'ChromeOS', 'Ubuntu', 'Linux', 'No OS / FreeDOS', 'iPadOS', 'iOS', 'Android', 'HarmonyOS']),
    'thunderbolt': ('Thunderbolt / USB4', True, ['Thunderbolt 5', 'Thunderbolt 4', 'Thunderbolt 3', 'Thunderbolt', 'USB4']),
    'touchscreen': ('Touchscreen', False, ['Touchscreen']),
    'two_in_one': ('Form factor', False, ['2-in-1']),
    'condition': ('Condition', False, ['New', 'Open box', 'Refurbished', 'Used']),
    'keyboard_layout': ('Keyboard', False, ['ANSI', 'ISO', 'US', 'UK', 'DE', 'FR', 'AZERTY', 'QWERTZ', 'Nordic', 'CZ/SK']),
    'gpu_model': ('GPU', False, None),
    'series': ('Series', False, None),
    'weight_band': ('Weight', False, ['Under 1.2 kg', '1.2–1.5 kg', '1.5–1.8 kg', '1.8–2.2 kg', '2.2 kg+']),
    'sync': ('Adaptive sync', False, ['G-Sync', 'FreeSync']),
    'chipset': ('Chipset', False, fr.CHIPSET_ORDER),
    'camera_mp': ('Camera', False, fr.CAMERA_ORDER),
    'phone_batt': ('Battery', False, fr.PHONE_BATT_ORDER),
    'sim': ('SIM', True, ['Dual SIM', 'eSIM', 'Single SIM']),
    'carrier': ('Carrier', False, ['Unlocked', 'Carrier locked']),
    'smart_tv': ('Smart TV platform', False, fr.SMART_ORDER),
    'hdr': ('HDR', False, ['HDR']),
    'curved': ('Curved', False, ['Curved']),
    'gps': ('GPS', False, ['GPS']),
    'lte': ('LTE / Cellular', False, ['LTE / Cellular']),
}


# Leaf (or prefix) -> ordered facet keys. Longest prefix match wins.
LEAF_FACETS = {
    'tech/phones/smartphones': ['brand', 'os', 'storage', 'ram', 'screen_panel', 'screen_size', 'refresh', 'net', 'chipset', 'camera_mp', 'phone_batt', 'sim', 'carrier', 'condition', 'color'],
    'tech/phones/smartwatches': ['brand', 'case_size', 'connectivity', 'screen_panel', 'color', 'gps', 'lte'],
    'tech/tablets/tablets': ['brand', 'storage', 'ram', 'screen_size', 'net', 'screen_panel', 'os'],
    'tech/tablets/ereaders': ['brand', 'screen_size', 'screen_panel', 'storage'],
    'tech/computers/laptops': ['brand', 'series', 'os', 'cpu', 'cpu_series', 'ram', 'storage', 'screen_size', 'resolution', 'refresh', 'screen_panel', 'gpu_model', 'thunderbolt', 'touchscreen', 'two_in_one', 'weight_band', 'keyboard_layout', 'condition'],
    'tech/computers/desktops': ['brand', 'os', 'cpu', 'cpu_series', 'ram', 'storage', 'gpu_model', 'vram', 'thunderbolt', 'condition'],
    'tech/computers/components': ['cpu', 'cpu_series', 'gpu', 'vram', 'ram', 'ddr', 'storage', 'brand'],
    'tech/computers/monitors': ['brand', 'screen_size', 'resolution', 'panel', 'refresh', 'sync', 'thunderbolt', 'hdr', 'curved', 'condition'],
    'tech/computers/storage': ['brand', 'storage', 'drive_type', 'thunderbolt'],
    'tech/tv/tvs': ['brand', 'screen_size', 'panel', 'resolution', 'smart_tv', 'hdr', 'refresh'],
    'tech/gaming/video-games': ['platform'],
    'tech/gaming/consoles': ['platform', 'storage', 'panel'],
    'tech/gaming/digital': ['platform'],
    'tech/audio/headphones': ['brand', 'headphone_type', 'connectivity', 'anc', 'color'],
    'tech/audio/speakers': ['brand', 'connectivity', 'color'],
    'fashion/clothing': ['brand', 'size', 'size_num', 'waist', 'gender', 'color'],
    'fashion/shoes': ['brand', 'shoe_eu', 'shoe_uk', 'shoe_us', 'gender', 'color'],
    'fashion/accessories': ['brand', 'gender', 'color'],
    'fashion/bags': ['brand', 'gender', 'color'],
    'fashion': ['brand', 'gender', 'color'],
    'jewelry/watches/wristwatches': ['brand', 'gender', 'case_size', 'movement'],
    'jewelry/jewelry': ['color'],
    'media/books': ['format'],
    'media/music': ['format'],
    'auto/tyres': ['brand', 'tyre_width', 'tyre_rim'],
    'auto': ['brand'],
    'auto/car-parts': ['brand'],
    'auto/car-accessories': ['brand', 'color'],
    'auto/moto': ['brand', 'color'],
    'beauty': ['brand', 'volume', 'color'],
    'beauty/health': ['brand', 'volume', 'weight', 'pack'],
    'food': ['brand', 'volume', 'weight', 'pack'],
    'food/drinks/coffee': ['brand', 'roast', 'weight', 'pack'],
    'food/drinks/wine': ['brand', 'wine_type', 'volume'],
    'food/drinks/beer': ['brand', 'volume', 'pack'],
    'food/drinks/spirits': ['brand', 'volume'],
    'food/drinks/tea': ['brand', 'weight', 'pack'],
    'home': ['brand', 'color', 'material', 'wattage'],
    'home/decor/lighting': ['brand', 'wattage', 'color', 'material'],
    'home/kitchen': ['brand', 'material', 'color', 'wattage', 'volume'],
    'home/appliances': ['brand', 'wattage', 'color'],
    'home/tools': ['brand', 'wattage'],
    'home/energy': ['brand', 'wattage'],
    'home/furniture': ['brand', 'material', 'color'],
    'home/garden': ['brand', 'material', 'color'],
    'sports': ['brand', 'size', 'gender', 'color'],
    'sports/cycling': ['wheel', 'brand', 'size', 'color'],
    'toys': ['brand', 'age', 'color'],
    'toys/lego': ['brand', 'age'],
    'media/movies': ['format'],
    'media/crafts': ['material', 'color'],
    'media/instruments': ['brand'],
    'media/art': ['material', 'color'],
    'office': ['brand', 'color', 'pack'],
    'pets': ['brand', 'weight', 'color'],
    'gifts': ['brand', 'color', 'gift_region', 'denom'],
    'gifts/flowers': ['color', 'material'],
    'gifts/party': ['color', 'pack', 'material'],
    'travel/digital': ['brand', 'gift_region', 'denom'],
    'travel/travel-gear': ['brand', 'color', 'material'],
    'tech/cameras': ['brand'],
    'tech/bitcoin': ['brand'],
    'tech/computers/networking': ['cable_len', 'connector', 'thunderbolt', 'brand'],
    'tech/computers/peripherals': ['brand'],
    'tech/computers/printers': ['brand'],
    'tech/computers/computer-accessories': ['cable_len', 'connector', 'thunderbolt', 'usb_ver', 'hdmi_ver', 'dp_ver', 'charger_w', 'ports', 'brand', 'color'],
    'tech/electrical': ['brand', 'wattage'],
    'tech/electrical/electronic-components': ['cable_len', 'connector', 'brand'],
    'tech/electrical/electrical': ['cable_len', 'brand', 'wattage'],
    'tech/electrical/batteries': ['battery_type', 'mah', 'brand'],
    'tech/smart-home': ['brand'],
    'tech/phones/phone-accessories': ['charger_w', 'mah', 'connector', 'cable_len', 'thunderbolt', 'ports', 'brand', 'color'],
    'tech/tablets/tablet-accessories': ['brand', 'color'],
    'tech/tv/projectors': ['brand', 'resolution'],
    'tech/tv/media-players': ['brand'],
    'tech/gaming/controllers': ['brand', 'color'],
    'tech/gaming/gaming-gear': ['brand', 'color'],
    'tech/audio/hifi': ['brand'],
    'tech/audio/pro-audio': ['cable_len', 'connector', 'brand'],
}

BRAND_TABLE = {
    'tech/phones/smartphones': fr.PHONE_B, 'tech/phones/smartwatches': fr.WATCH_B, 'tech/tablets/tablets': fr.TABLET_B, 'tech/tablets/ereaders': fr.TABLET_B,
    'tech/computers/laptops': fr.LAPTOP_B, 'tech/computers/desktops': fr.LAPTOP_B, 'tech/tv/tvs': fr.TV_B,
    'tech/computers/monitors': fr.MONITOR_B, 'jewelry/watches/wristwatches': fr.WATCH_B,
}

def facets_for(leaf):
    parts = leaf.split('/')
    for i in range(len(parts), 0, -1):
        k = '/'.join(parts[:i])
        if k in LEAF_FACETS:
            return LEAF_FACETS[k]
    return []

# Precision gate (the maintainer: never be inaccurate): node/facet pairs with sampled precision < 98% in the accuracy
# audit are hidden. List: app/data/facet-precision-hide.json, written by tools/facet_precision_gate.py.
PRECISION_HIDE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app', 'data',
                                   'facet-precision-hide.json')
_PRECISION_HIDE = None


def precision_hidden(node, fk):
    global _PRECISION_HIDE
    if _PRECISION_HIDE is None and os.environ.get('FACET_PRECISION_GATE') == '0':
        _PRECISION_HIDE = set()   # audit staging: measure every facet, including hidden ones
    if _PRECISION_HIDE is None:
        try:
            d = json.load(open(os.environ.get('FACET_PRECISION_HIDE') or PRECISION_HIDE_FILE))
            _PRECISION_HIDE = {(h['node'], h['facet']) for h in d.get('hidden', [])}
        except Exception:
            _PRECISION_HIDE = set()
    return (node, fk) in _PRECISION_HIDE


def apply_precision_gate(per_item, leaves):
    """Drop hidden facet values from per-item data (pf and sf read it), using each item's own browse node."""
    n = 0
    for leaf, rows in leaves.items():
        for r in rows:
            fx = per_item.get(r[0])
            if not fx:
                continue
            for fk in [k for k in fx if precision_hidden(leaf, k)]:
                del fx[fk]
                n += 1
    return n


def brand_table_for(leaf):
    parts = leaf.split('/')
    for i in range(len(parts), 0, -1):
        k = '/'.join(parts[:i])
        if k in BRAND_TABLE:
            return BRAND_TABLE[k]
    if leaf.startswith('fashion'):
        return fr.CLOTH_B
    return None

# generic brand: shop brand field, used where there is no curated brand list
GENERIC_BRAND_DEPTS = ('tech/computers/storage', 'tech/audio', 'auto', 'tech/computers', 'tech/cameras', 'tech/bitcoin', 'tech/electrical', 'tech/smart-home', 'tech/phones/phone-accessories', 'tech/tablets/tablet-accessories', 'tech/tv', 'tech/gaming', 'home', 'beauty', 'food', 'sports', 'toys', 'pets', 'office', 'gifts', 'travel', 'media/instruments')

# ----------------------------------------------------------------------------- sources
_CAT = None   # facet_sources.Catalog (title + decoded-path lookup), shared by browse, search-side pf and shop facets

def load_aux():
    """shop id -> {title: (path, brand_field, tags, option_sizes)} from raw catalogs (kept for older callers).
    Also fills the shared Catalog with a decoded-path index (facet_sources)."""
    global _CAT
    cat = {}
    _CAT = fsrc.Catalog()
    for f in glob.glob(os.path.join(CRAWL, '*.json')):
        sid = os.path.basename(f)[:-5]
        try:
            d = json.load(open(f))
        except Exception:
            continue
        if not isinstance(d, dict):
            continue
        m = {}
        for p in d.get('items') or []:
            if isinstance(p, list) and len(p) > 2 and p[2] == 'p':
                m[p[0]] = (p[1] if len(p) > 1 else '', p[3] if len(p) > 3 else '', p[5] if len(p) > 5 else '', p[9] if len(p) > 9 and isinstance(p[9], (list, tuple)) else [])
                _CAT.add(sid, p)
        cat[sid] = m
    return cat

def aux_lookup(sid, shard_title, shard_path=''):
    """Catalog entry (title, path, brand_field, tags, options) for a shard row: exact title, else decoded path."""
    if _CAT is None:
        a = (_AUX.get(sid) or {}).get(shard_title) if _AUX else None
        return tuple(a) if a else None
    e, _how = _CAT.lookup(sid, shard_title, shard_path)
    return e

# ----------------------------------------------------------------------------- extraction
def extract(leaf, title, path, brand_field, tags, option_sizes=None, catalog_title=None):
    want = facets_for(leaf)
    if not want:
        return {}
    # shared sources (tools/facet_sources.py): shard title, full catalog title, decoded path, brand/type, tags, options
    src = fsrc.sources(title, path, (catalog_title or title, path, brand_field, tags, list(option_sizes or [])))
    full_title = fsrc.best_title(src)
    t = fr._norm(full_title)
    tg = fr._norm(re.sub(r'\|', ',', tags or ''))
    slug = fsrc.path_text(path)
    src_all = fr._norm(fsrc.full_text(src))
    # the slug drops unit marks (16/512, 15 6), so numeric spec extraction uses the title only
    # title sources (shard + full catalog title): numeric specs (the slug drops unit marks such as 16/512, 15 6)
    text = t
    ttext = t + ' | ' + slug
    # every source: title, catalog title, decoded path, brand/type, tags, variant options. Word-based facets read this
    # (except precision-sensitive ones like condition / keyboard layout), so a spec stated only in a tag or option counts.
    text_all = src_all
    aux = tg
    # variant options of phones/tablets hold the microSD expansion ('2 TB', '512 GB'), never the built-in storage
    mem_opts = [] if leaf.startswith(('tech/phones/smartphones', 'tech/tablets/tablets')) else list(option_sizes or [])
    text_mem = fr._norm(' | '.join(x for x in [full_title, re.sub(r'[|,]', ' | ', tags or ''), ' ; '.join(str(o) for o in mem_opts)] if x))
    mem_title = t
    out = {}
    canon = {}   # facet key -> canonical metric value (m / g / ml) for unit switching
    for fk in want:
        vals = []
        if fk == 'brand':
            table = brand_table_for(leaf)
            if table is not None:
                vals = fr.brands(ttext, table)
                if vals and leaf == 'tech/tablets/tablets' and fr.tablet_accessory(t):
                    vals = []
            elif leaf.startswith(GENERIC_BRAND_DEPTS):
                vals = fr.generic_brand(t, brand_field, component=leaf.startswith('tech/computers/components'))
        elif fk in ('cpu', 'cpu_series'):
            if leaf.startswith(('tech/computers/laptops', 'tech/computers/desktops')):
                b, ser = fr.cpu_detailed(text)
            else:
                b, ser = fr.cpu(text)
            vals = b if fk == 'cpu' else ser
        elif fk in ('gpu', 'vram'):
            m, v = fr.gpu(text)
            vals = m if fk == 'gpu' else v
        elif fk in ('ram', 'storage'):
            kind = 'ereader' if leaf == 'tech/tablets/ereaders' else 'phone' if leaf.startswith(('tech/phones', 'tech/tablets', 'tech/gaming/consoles')) else ('storage-device' if leaf == 'tech/computers/storage' else 'computer')
            # stated specs can sit past the 90-char shard title: read catalog title + tags + options, never the decoded
            # path (its hyphens become dots: 'SATA 3.0 (6Gb/s)' -> 'sata 30.6gb s' = bogus 30.6 GB)
            r, s = fr.memory(text_mem, kind)
            if kind == 'storage-device':
                s = fr.drop_iface_noise(text_mem, fr.drop_per_drive(text_mem, s))
            if kind == 'computer' and s:
                # a tag like 'notebook 16gb ssd 512gb' turns the RAM into a storage value: if the title names that
                # value as RAM ('16 GB RAM'), or names it bare next to a separate storage, drop it from storage
                s = fr.drop_ram_as_storage(mem_title, r, s)
            vals = r if fk == 'ram' else s
        elif fk in ('screen_panel', 'panel'):
            # one shared panel-type extractor (stated only) over every source: titles, decoded path, tags, options
            vals = fr.panel_type(re.sub(r'(pro)led', r'\1 led', text_all, flags=re.I))
        elif fk == 'net':
            if fr.FIVE_G.search(t):
                vals = ['5G']
            elif fr.FOUR_G.search(t):
                vals = ['4G']
        elif fk == 'screen_size':
            if leaf == 'tech/tv/tvs':
                v = fr.screen_inch(t, 14, 120, cm_ok=True) or fr.tv_model_inch(t)
                vals = [fr.tv_size_bucket(v[0])] if v else []
            elif leaf == 'tech/computers/monitors':
                v = fr.screen_inch(t, 10, 120)
                vals = [fr.monitor_size_bucket(v[0])] if v else []
            elif leaf.startswith('tech/computers/laptops'):
                v = fr.screen_inch(t, 10, 19)
                vals = [fr.laptop_size_bucket(v[0])] if v else []
            elif leaf.startswith('tech/phones/smartphones'):
                v = fr.screen_inch(t, 3, 8)
                vals = [fr.phone_screen_bucket(v[0])] if v else []
            else:
                v = fr.screen_inch(t, 6, 20)
                if v:
                    x = v[0]
                    vals = ['Under 8"' if x < 8 else '8–9.9"' if x < 10 else '10–10.9"' if x < 11 else '11–11.9"' if x < 12 else '12"+']
        elif fk == 'resolution':
            vals = fr.resolution_stated(text)
            if not vals and leaf.startswith(('tech/tv/tvs', 'tech/computers/monitors')):
                # stated in the brand/type or tags only ('Panasonic QLED 4K'); the decoded path is not used
                vals = fr.resolution_stated(fr._norm(' | '.join(x for x in [brand_field or '', re.sub(r'[|,]', ' | ', tags or '')] if x)))
        elif fk == 'refresh':
            vals = fr.phone_refresh_bucket(t) if leaf.startswith('tech/phones/smartphones') else fr.refresh(t)
        elif fk == 'chipset':
            vals = fr.phone_chipset(text_all)
        elif fk == 'camera_mp':
            vals = fr.camera_mp_bucket(text_all)
        elif fk == 'phone_batt':
            vals = fr.phone_battery_bucket(t)
        elif fk == 'sim':
            vals = fr.sim_type(text_all)
        elif fk == 'carrier':
            vals = fr.carrier_lock(text_all)
        elif fk == 'smart_tv':
            vals = fr.smart_platform(text_all)
        elif fk == 'hdr':
            vals = fr.hdr(text_all)
        elif fk == 'curved':
            vals = fr.curved(text_all)
        elif fk == 'gps':
            vals = ['GPS'] if fr.WATCH_GPS_RX.search(text_all) else []
        elif fk == 'lte':
            vals = ['LTE / Cellular'] if fr.WATCH_LTE_RX.search(text_all) else []
        elif fk in ('size', 'size_num', 'waist'):
            lt, num = fr.clothing_sizes(t, tg, option_sizes)
            if fk == 'size':
                vals = lt
            elif fk == 'size_num':
                vals = num
            else:
                vals = fr.waist_sizes(t, tg, option_sizes)
        elif fk in ('shoe_eu', 'shoe_us', 'shoe_uk'):
            eu, us, uk = fr.shoe_sizes(t, tg, option_sizes)
            vals = eu if fk == 'shoe_eu' else us if fk == 'shoe_us' else uk
        elif fk == 'gender':
            # tag tokens are comma/pipe separated; keep separators so a tag "Women" is its own word
            vals = fr.gender(text_all)
        elif fk == 'color':
            vals = fr.colors(t, tg)
        elif fk == 'volume':
            x = fu.volume_ml(text)
            if x is not None:
                canon[fk] = x
                b = fu.metric_bucket('volume', x)
                vals = [b] if b else []
        elif fk == 'weight':
            x = fu.weight_g(text, leaf)
            if x is not None:
                canon[fk] = x
                b = fu.metric_bucket('weight', x)
                vals = [b] if b else []
        elif fk == 'pack':
            vals = fr.pack_size(text)
        elif fk == 'wattage':
            vals = fr.wattage_bucket(text)
        elif fk == 'material':
            vals = fr.material(text)
        elif fk == 'age':
            # the decoded path turns 'ages-3-7' into 'ages 3.7' and would add a bogus '3+': read title, brand/type, tags, options
            vals = fr.age_range(fr._norm(' | '.join(x for x in [full_title, brand_field or '', re.sub(r'[|,]', ' | ', tags or ''),
                                                               ' ; '.join(str(o) for o in (option_sizes or []))] if x)))
        elif fk == 'roast':
            vals = fr.roast(text_all)
        elif fk == 'wine_type':
            vals = fr.wine_type(text)
        elif fk == 'gift_region':
            vals = fr.gift_region(t, path, tg)
        elif fk == 'denom':
            vals = fr.gift_denom(t, path, tg)
        elif fk == 'cable_len':
            xs = fu.cable_lengths_m(t, option_sizes, extra_titles=[fr._norm(title or '')])
            if xs:
                canon[fk] = xs
                vals = []
                for x in xs:
                    b = fu.metric_bucket('length', x)
                    if b and b not in vals:
                        vals.append(b)
        elif fk == 'connector':
            vals = fu.connectors(text_all)
        elif fk == 'usb_ver':
            vals = fu.usb_version(text_all)
        elif fk == 'hdmi_ver':
            vals = fu.hdmi_version(t)
        elif fk == 'dp_ver':
            vals = fu.dp_version(t)
        elif fk == 'ports':
            vals = fu.ports(t)
        elif fk == 'mah':
            vals = fu.mah_bucket(fu.mah(t))
        elif fk == 'charger_w':
            vals = fu.watt_bucket(fu.watts(t))
        elif fk == 'battery_type':
            vals = fu.battery_type(t)
        elif fk == 'wheel':
            vals = fu.wheel_size(t)
        elif fk == 'ddr':
            vals = fu.ddr_type(t)
        elif fk == 'platform':
            vals = fr.platforms(t)
        elif fk == 'drive_type':
            vals = fr.storage_type(text_all)
        elif fk == 'headphone_type':
            vals = fr.headphone_type(text_all)
        elif fk == 'anc':
            vals = ['Noise cancelling'] if fr.ANC.search(text_all) else []
        elif fk == 'connectivity':
            w, d = fr.WIRELESS.search(text_all), fr.WIRED.search(text_all)
            vals = ['Wireless'] if w and not d else ['Wired'] if d and not w else []
        elif fk == 'case_size':
            vals = fr.watch_case(t)
        elif fk == 'movement':
            vals = fr.movement(text_all)
        elif fk == 'format':
            vals = fr.first_of(text_all, fr.BOOK_FMT_C if leaf == 'media/books' else fr.MUSIC_FMT_C)
        elif fk in ('tyre_width', 'tyre_rim'):
            w, r = fr.tyre(t)
            vals = w if fk == 'tyre_width' else r
        elif fk == 'os':
            # OS words may appear in path/tags; MacBook/Chromebook inference uses the title
            vals = fr.operating_system(text_all, title=t)
        elif fk == 'thunderbolt':
            vals = fr.thunderbolt(src_all)
        elif fk == 'touchscreen':
            vals = fr.touchscreen(text_all)
        elif fk == 'two_in_one':
            vals = fr.two_in_one(t)
        elif fk == 'condition':
            vals = fr.condition(ttext + ' | ' + aux)
        elif fk == 'keyboard_layout':
            vals = fr.keyboard_layout(ttext)
        elif fk == 'gpu_model':
            vals = fr.gpu_detailed(text)
        elif fk == 'series':
            vals = fr.laptop_series(t)
        elif fk == 'weight_band':
            vals = fr.laptop_weight_band(t)
        elif fk == 'sync':
            vals = []
            if re.search(r'\bg[\s-]?sync\b', t, re.I):
                vals.append('G-Sync')
            if re.search(r'\bfree\s*sync\b', t, re.I):
                vals.append('FreeSync')
        if vals:
            out[fk] = vals
    if canon:
        out['__canon'] = canon
    return out

_AUX = None
def _init(aux):
    global _AUX
    _AUX = aux

def _work(job):
    leaf, rows = job
    res = []
    for g, title, sid, spath in rows:
        a = aux_lookup(sid, title, spath) or ('', '', '', '', [])
        res.append((g, extract(leaf, title, a[1] or fsrc.decode_path(spath), a[2], a[3], a[4] if len(a) > 4 else [],
                               catalog_title=a[0] or None)))
    return leaf, res


UNIT_KIND = {'cable_len': 'length', 'weight': 'weight', 'volume': 'volume'}

def canon_list(x):
    """Canonical values of one item as a list (multi-value unit facets such as cable Length store a list)."""
    if x is None:
        return []
    return list(x) if isinstance(x, (list, tuple)) else [x]

def imperial_idxs(kind, x, imp_order):
    out = []
    for v in canon_list(x):
        lab = fu.imperial_bucket(kind, v)
        if lab in imp_order and imp_order.index(lab) not in out:
            out.append(imp_order.index(lab))
    return sorted(out)

def imperial_alt(fk, sg, canon_item):
    """Imperial bucket(s) per item (nearest common-US centre) aligned with sg: an index, or a list of indexes when the
    item states several values (multi-value Length). None if no canonical values."""
    kind = UNIT_KIND[fk]
    order = [lab for lab, _ in fu.UNITS[kind]['i']]
    ci, cnt = [], collections.Counter()
    any_ = False
    for g in sg:
        x = (canon_item.get(g) or {}).get(fk)
        ix = imperial_idxs(kind, x, order)
        if not ix:
            ci.append(-1)
            continue
        ci.append(ix[0] if len(ix) == 1 else ix)
        for i in ix:
            cnt[order[i]] += 1
        any_ = True
    if not any_:
        return None
    return {'vals': order, 'ci': ci, 'cnt': [cnt[v] for v in order]}

PF_DIR = os.environ.get('PRODUCT_FACETS_OUT') or os.path.join(os.path.dirname(F_DIR.rstrip('/')), 'pf')

def _ordered_vals(fk, counts):
    _, _, order = FACETS[fk]
    vals = list(counts)
    if order:
        vals.sort(key=lambda v: order.index(v) if v in order else 99)
    elif fk in ('ram', 'storage', 'vram', 'size_num', 'shoe_eu', 'shoe_uk', 'shoe_us', 'waist', 'tyre_width', 'tyre_rim', 'screen_size', 'wattage', 'pack', 'age', 'denom'):
        if fk == 'screen_size':
            o = ['Under 32"', '32–39"', '40–49"', '50–54"', '55–64"', '65–74"', '75–84"', '85"+',
                 'Under 24"', '24–26"', '27–31"', '32–33"', '34"+',
                 'Under 13"', '13–13.9"', '14–14.9"', '15–15.9"', '16–16.9"', '17"+',
                 'Under 10"', '10–11"', '11–12"', '12–13"', '13"+']
            vals.sort(key=lambda v: o.index(v) if v in o else 99)
        else:
            vals.sort(key=_num_key)
    else:
        vals.sort(key=lambda v: (-counts[v], v.lower()))
    return vals

def write_product_index(per_item, canon_item, shard_size, t0):
    counts = collections.defaultdict(collections.Counter)
    for g, fx in per_item.items():
        for fk, vals in fx.items():
            if fk in FACETS:
                for v in vals:
                    counts[fk][v] += 1
    fdefs = []
    fidx = {}
    for fk in FACETS:
        if fk not in counts:
            continue
        vals = _ordered_vals(fk, counts[fk])
        d = {'k': fk, 'l': FACETS[fk][0], 'vals': vals}
        if FACETS[fk][1]:
            d['multi'] = 1
        if fk in UNIT_KIND:
            kind = UNIT_KIND[fk]
            d['unit'] = kind
            d['imp'] = [lab for lab, _ in fu.UNITS[kind]['i']]
        fidx[fk] = (len(fdefs), {v: i for i, v in enumerate(vals)}, d.get('imp'))
        fdefs.append(d)
    shards = collections.defaultdict(dict)
    n_items = 0
    for g, fx in per_item.items():
        ent = []
        for fk, vals in fx.items():
            if fk not in fidx:
                continue
            fi, vi, imp = fidx[fk]
            idxs = sorted({vi[v] for v in vals if v in vi})
            if not idxs:
                continue
            e = [fi, idxs[0] if len(idxs) == 1 else idxs]
            if imp is not None:
                x = (canon_item.get(g) or {}).get(fk)
                ix = imperial_idxs(UNIT_KIND[fk], x, imp)
                e.append(-1 if not ix else ix[0] if len(ix) == 1 else ix)
            ent.append(e)
        if ent:
            ent.sort(key=lambda e: e[0])
            shards[g // shard_size][str(g)] = ent
            n_items += 1
    tmp = PF_DIR + '.tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    json.dump({'v': 1, 'shardSize': shard_size, 'shards': sorted(shards), 'facets': fdefs,
               'floors': {'minItems': MIN_COV_ITEMS, 'minShare': MIN_COV_SHARE, 'minVal': MIN_VAL_ITEMS,
                          'lowShare': LOW_SHARE_OK, 'lowShareMin': LOW_SHARE_MIN_SHARE, 'singleOk': sorted(SINGLE_OK)}},
              open(os.path.join(tmp, 'meta.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
    for sh, d in shards.items():
        json.dump(d, open(os.path.join(tmp, f'{sh}.json'), 'w'), separators=(',', ':'))
    old = PF_DIR + '.old'
    shutil.rmtree(old, ignore_errors=True)
    if os.path.exists(PF_DIR):
        os.rename(PF_DIR, old)
    os.rename(tmp, PF_DIR)
    shutil.rmtree(old, ignore_errors=True)
    print(f'product facet index: {n_items} products, {len(shards)} shards, {len(fdefs)} facet types -> {PF_DIR} ({time.time() - t0:.0f}s)')


# ----------------------------------------------------------------------------- node assembly
MIN_COV_SHARE = 0.08     # facet must be stated for >= 8% of the node's items
MIN_COV_ITEMS = 12       # and for >= 12 items
MIN_VAL_ITEMS = 3        # a value needs >= 3 items
MAX_VALUES = 24

def _num_key(v):
    m = re.match(r'^\s*(\d+(?:\.\d+)?)', v.replace('Under ', '0'))
    if 'TB' in v:
        return float(m.group(1)) * 1000 if m else 0
    return float(m.group(1)) if m else 0

SINGLE_OK = {'anc', 'hdr', 'curved', 'gps', 'lte', 'smart_tv', 'screen_panel', 'panel', 'net', 'thunderbolt', 'touchscreen', 'two_in_one'}
LOW_SHARE_MIN_SHARE = 0.01
LOW_SHARE_OK = {'screen_panel': 10, 'panel': 10, 'size': 40, 'size_num': 40, 'shoe_eu': 30, 'shoe_uk': 20, 'shoe_us': 30, 'waist': 20, 'age': 30, 'roast': 8, 'gift_region': 20, 'denom': 12}
# Show these even slightly under the 8%/12 coverage floor if a value has >= MIN_VAL_ITEMS (3).
RELAXED_FLOOR = {'os', 'thunderbolt', 'touchscreen', 'two_in_one', 'condition', 'keyboard_layout', 'series', 'sync'}

def order_values(fk, counts):
    _, _, order = FACETS[fk]
    need = 2 if fk == 'thunderbolt' else MIN_VAL_ITEMS
    vals = [v for v, c in counts.items() if c >= need]
    if order:
        vals.sort(key=lambda v: order.index(v) if v in order else 99)
    elif fk in ('ram', 'storage', 'vram', 'size_num', 'shoe_eu', 'shoe_uk', 'shoe_us', 'waist', 'tyre_width', 'tyre_rim', 'screen_size', 'volume', 'weight', 'wattage', 'pack', 'age', 'denom'):
        if fk == 'screen_size':
            o = ['Under 32"', '32–39"', '40–49"', '50–54"', '55–64"', '65–74"', '75–84"', '85"+',
                 'Under 24"', '24–26"', '27–31"', '32–33"', '34"+', 'Under 10"', '10–11"', '11–12"', '12–13"', '13"+']
            vals.sort(key=lambda v: o.index(v) if v in o else 99)
        else:
            vals.sort(key=_num_key)
    else:
        vals.sort(key=lambda v: (-counts[v], v.lower()))
    if len(vals) > MAX_VALUES and fk in ('storage', 'ram'):
        # too many stated capacities (decimal enterprise sizes): keep the most common ones, then sort by size,
        # so large capacities are not cut off the end
        keep = set(sorted(vals, key=lambda v: -counts[v])[:MAX_VALUES])
        vals = [v for v in vals if v in keep]
    return vals[:MAX_VALUES]

def main():
    t0 = time.time()
    tree = json.load(open(os.path.join(C_DIR, 'tree.json')))
    meta = json.load(open(os.path.join(PS, 'meta.json')))
    size = meta['shardSize']
    # leaf -> [(g, title, sid, shard_path)]
    leaves = {}
    shards = {}
    for f in glob.glob(os.path.join(C_DIR, '*.json')):
        name = os.path.basename(f)[:-5]
        if name == 'tree':
            continue
        leaf = name.replace('~', '/')
        d = json.load(open(f))
        rows = []
        for g in d['g']:
            sh, k = divmod(g, size)
            if sh not in shards:
                shards[sh] = json.load(open(os.path.join(PS, 'p', f'{sh}.json')))
            r = shards[sh][k]
            rows.append((g, r[0], meta['shops'][r[6]].get('id') or '', r[1] if len(r) > 1 else ''))
        leaves[leaf] = rows
    del shards
    aux = load_aux()
    jobs = [(leaf, rows) for leaf, rows in leaves.items() if facets_for(leaf)]
    per_item = {}
    canon_item = collections.defaultdict(dict)   # g -> facet -> canonical metric value
    with Pool(min(6, os.cpu_count() or 2), initializer=_init, initargs=(aux,)) as pool:
        for leaf, res in pool.imap_unordered(_work, jobs, chunksize=1):
            for g, fx in res:
                if fx:
                    c = fx.pop('__canon', None)
                    if c:
                        canon_item[g] = c
                    if fx:
                        per_item[g] = fx
    gated = apply_precision_gate(per_item, leaves)
    print(f'precision gate: removed {gated} item facet values (pairs hidden: {len(_PRECISION_HIDE or ())})')
    # per-product facet index for search results (app/public/ps/pf/, sharded like ps/p). Raw extracted values
    # (before per-node pruning); the search API applies the floor rules to its own result set.
    try:
        write_product_index(per_item, canon_item, size, t0)
    except Exception as e:  # noqa: BLE001
        print(f'product facet index failed (non-fatal): {e!r}')
    # node -> gids (own + descendants)
    node_keys = [n['k'] for n in tree['nodes']]
    tmp = F_DIR + '.tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    report = []
    for node in node_keys:
        gids = []
        for leaf, rows in leaves.items():
            if leaf == node or leaf.startswith(node + '/'):
                gids.extend(r[0] for r in rows)
        if not gids:
            continue
        n = len(gids)
        cov = collections.defaultdict(collections.Counter)   # facet -> value -> items
        item_vals = collections.defaultdict(dict)
        for g in gids:
            fx = per_item.get(g)
            if not fx:
                continue
            for fk, vals in fx.items():
                item_vals[fk][g] = vals
                for v in vals:
                    cov[fk][v] += 1
        facets = []
        for fk, counts in cov.items():
            if precision_hidden(node, fk):
                continue   # sampled precision < 98% (app/data/facet-precision-hide.json)
            stated = sum(1 for g in gids if g in item_vals[fk])
            if fk in RELAXED_FLOOR:
                # any value already needs >= MIN_VAL_ITEMS; skip the node coverage floor
                pass
            elif fk in LOW_SHARE_OK:
                if stated < LOW_SHARE_OK[fk] or stated < LOW_SHARE_MIN_SHARE * n:
                    continue
            elif stated < MIN_COV_ITEMS or stated < MIN_COV_SHARE * n:
                continue
            vals = order_values(fk, counts)
            if len(vals) < 1 or (len(vals) < 2 and fk not in SINGLE_OK):
                continue
            vi = {v: i for i, v in enumerate(vals)}
            multi = FACETS[fk][1]
            sg = sorted(g for g in gids if g in item_vals[fk] and any(v in vi for v in item_vals[fk][g]))
            if not sg:
                continue
            if multi:
                masks = []
                for g in sg:
                    m = 0
                    for v in item_vals[fk][g]:
                        if v in vi:
                            m |= 1 << vi[v]
                    masks.append(m)
                fac = {'k': fk, 'l': FACETS[fk][0], 'vals': vals, 'g': sg, 'm': masks,
                       'cnt': [counts[v] for v in vals], 'cov': len(sg)}
            else:
                cs = []
                for g in sg:
                    c = -1
                    for v in item_vals[fk][g]:
                        if v in vi:
                            c = vi[v]; break
                    cs.append(c)
                fac = {'k': fk, 'l': FACETS[fk][0], 'vals': vals, 'g': sg, 'c': cs,
                       'cnt': [counts[v] for v in vals], 'cov': len(sg)}
            if fk in UNIT_KIND:
                alt = imperial_alt(fk, sg, canon_item)
                if alt:
                    fac['unit'] = UNIT_KIND[fk]
                    fac['imp'] = alt
            facets.append(fac)
        if not facets:
            continue
        # order facets as configured for the node's own leaf/prefix
        want = facets_for(node)
        facets.sort(key=lambda f: want.index(f['k']) if f['k'] in want else 50)
        json.dump({'v': 1, 'n': n, 'f': facets}, open(os.path.join(tmp, node.replace('/', '~') + '.json'), 'w'),
                  separators=(',', ':'), ensure_ascii=False)
        report.append((node, n, [(f['k'], f['cov'], len(f['vals'])) for f in facets]))
    # swap in
    old = F_DIR + '.old'
    shutil.rmtree(old, ignore_errors=True)
    if os.path.exists(F_DIR):
        os.rename(F_DIR, old)
    os.rename(tmp, F_DIR)
    shutil.rmtree(old, ignore_errors=True)
    print(f'facets: {len(report)} nodes with facets, {time.time() - t0:.0f}s')
    for node, n, fs in sorted(report):
        print(f'  {node} ({n}): ' + ', '.join(f'{k} {100 * c / n:.0f}%/{v}v' for k, c, v in fs))

if __name__ == '__main__':
    main()
