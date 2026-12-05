#!/usr/bin/env python3
"""Regression fixtures for facet extraction (zero AI). Run in the pipeline before publishing.

Fixtures (real catalog rows, looked up with the shared source layer tools/facet_sources.py):
  1. Rokform 'PowerTrip 100W USB-C Charging Cable'  -> Length 0.5-1 m, 1-2 m, 2-3 m (variant options 0.5 m / 1 m / 2 m)
  2. Scan UK MacBook Air with 'TB4' in the title      -> Thunderbolt 4
  3. '16 TB 3.5"' HDD (and slug '16-tb-3-5')          -> not Thunderbolt
  4. A clothing item with S / M / L variant options    -> Size S, M, L
Also unit checks on the Thunderbolt / USB4 extractor and on the '1 meter' query normalisation.
Exit code 1 on any failure. Writes logs/facet_regression.json.
"""
from __future__ import annotations
import json, os, sys, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_facets as bf
import facet_rules as fr
import facet_sources as fsrc
import xterms

CAT = fsrc.load_catalog(os.path.join(ROOT, 'crawl', 'products'))


def find(pred, sid=None):
    sids = [sid] if sid else list(CAT.by_title)
    for s in sids:
        for t, e in (CAT.by_title.get(s) or {}).items():
            if pred(t, e):
                return s, e
    return None, None


def run_extract(leaf, sid, e, shard_title=None, shard_path=None):
    """Simulate a shard row (title may be truncated to 90 chars, path prefix-compressed)."""
    st = shard_title if shard_title is not None else e[0][:90]
    sp = shard_path if shard_path is not None else enc(e[1])
    a = bf.aux_lookup(sid, st, sp) or ('', '', '', '', [])
    return bf.extract(leaf, st, a[1] or fsrc.decode_path(sp), a[2], a[3], a[4] if len(a) > 4 else [], catalog_title=a[0] or None)


def enc(p):
    P = fsrc.PREFIXES
    best = max((i for i, x in enumerate(P) if (p or '').startswith(x)), key=lambda i: len(P[i]), default=None)
    return p if best is None else str(best) + p[len(P[best]):]


def main():
    bf.load_aux()
    results = []

    def check(name, ok, detail):
        results.append({'fixture': name, 'ok': bool(ok), 'detail': detail})

    # 1 Rokform
    sid, e = find(lambda t, e: t == 'PowerTrip 100W USB-C Charging Cable', 'cmwtdlqnq009dk1077j4g8dsd')
    if e:
        fx = run_extract('tech/computers/computer-accessories', sid, e)
        got = fx.get('cable_len') or []
        want = ['0.5–1 m', '1–2 m', '2–3 m']
        check('rokform_powertrip_length', sorted(got) == sorted(want), {'got': got, 'want': want, 'options': e[4]})
    else:
        check('rokform_powertrip_length', False, 'fixture product not in catalog')

    # 2 Scan UK MacBook TB4
    sid, e = find(lambda t, e: 'macbook' in t.lower() and 'tb4' in t.lower(), 'cmj43wu0m000jpl08amuc4di1')
    if e:
        fx = run_extract('tech/computers/laptops', sid, e)
        got = fx.get('thunderbolt') or []
        check('scanuk_macbook_tb4', 'Thunderbolt 4' in got, {'title': e[0], 'got': got})
    else:
        check('scanuk_macbook_tb4', False, 'fixture product not in catalog')

    # 3 capacity + form factor is not Thunderbolt (synthetic, plus real storage rows)
    cases = ['16 TB 3.5" HDD', 'Dysk HDD WD Red Pro WD161KFGX (16 TB ; 3.5"; 512 MB; 7200 obr/min)',
             'Western Digital My Passport external hard drive 4 TB 3.2 Gen 1 (3.1 Gen 1)']
    bad = {c: fr.thunderbolt(c + ' | ' + fsrc.path_text('0' + c.lower().replace(' ', '-').replace('.', '-').replace('"', ''))) for c in cases}
    slug_case = fr.thunderbolt(fsrc.path_text('0dysk-hdd-wd-red-pro-wd161kfgx-16-tb-3-5-512-mb'))
    check('hdd_capacity_not_thunderbolt', all(not v for v in bad.values()) and not slug_case, {'cases': bad, 'slug': slug_case})

    # 4 clothing S/M/L options
    sid, e = find(lambda t, e: len(e) > 4 and {'S', 'M', 'L'} <= set(e[4]) and 'tee' in t.lower())
    if e:
        fx = run_extract('fashion/clothing', sid, e)
        got = fx.get('size') or []
        check('clothing_sml_options', {'S', 'M', 'L'} <= set(got), {'title': e[0], 'options': e[4], 'got': got})
    else:
        check('clothing_sml_options', False, 'fixture product not in catalog')

    # extractor unit checks
    unit = {
        'Thunderbolt4 dock': ['Thunderbolt 4'], 'TB4': ['Thunderbolt 4'], 'TB5 /': ['Thunderbolt 5'], 'Apple TB 3 cable': ['Thunderbolt 3'],
        'USB4': ['USB4'], 'USB 4.0': ['USB4'], 'USB 4K cable': [], 'usb-4k monitor': [], 'Vivolink USB 4-port Extender Kit': [],
        'Z Ubiquiti UACC-G4-INS-Cable-USB-4.5M': [],
    }
    wrong = {k: fr.thunderbolt(k) for k, v in unit.items() if fr.thunderbolt(k) != v}
    check('thunderbolt_usb4_extractor', not wrong, wrong)

    q = {s: xterms.spec_query(s) for s in ['1m usb c cable', '1 meter cable', '1 metre cable']}
    check('query_1_meter', q['1 meter cable'] == '1m cable' and q['1 metre cable'] == '1m cable', q)

    # 7 shoe sizes: combined labelled option + glued half sizes ('uk55' = UK 5.5), 'UK15' stays 15
    comb = fr.shoe_sizes('', '', ['US 8.5 - EU 41.5 - UK 7.5 (in the sole)', 'US 6 / EU36'])
    glued = fr.shoe_sizes('', '', ['uk5', 'uk55', 'uk65', 'uk7', 'uk8', 'uk85', 'uk105'])
    whole = fr.shoe_sizes('', '', ['UK7', 'UK8', 'UK8.5', 'UK15'])
    check('shoe_combined_and_glued_half',
          set(comb[0]) >= {'41.5', '36'} and set(comb[1]) >= {'8.5', '6'} and '7.5' in comb[2]
          and set(glued[2]) == {'5', '5.5', '6.5', '7', '8', '8.5', '10.5'} and '15' in whole[2],
          {'combined': comb, 'glued': glued, 'whole': whole})

    # 8 panel type (stated only)
    pt = {
        'Samsung Galaxy S24 Ultra 6.8" Dynamic AMOLED 2X': ['AMOLED'], 'Galaxy A15 Super AMOLED': ['Super AMOLED'],
        'LG TV OLED evo': ['OLED'], 'ASUS ROG Swift PG27AQDM QD-OLED': ['QD-OLED'], 'Apple Watch Ultra LTPO OLED': ['OLED', 'LTPO'],
        'Kindle Paperwhite 6.8" glare-free display with E Ink': ['E-ink'], 'Dell monitor IPS panel': ['IPS'], 'Samsung QLED 4K': ['QLED'],
        'Eva bag': [], 'Tennessee whiskey': [],
    }
    wrong = {k: fr.panel_type(k) for k, v in pt.items() if fr.panel_type(k) != v}
    check('panel_type_extractor', not wrong, wrong)

    # 9 resolution: 'Intel UHD Graphics' is not 4K; 1920x1200 = WUXGA; ultrawide pixel pairs
    res = {
        '15.6" ASUS Vivobook 15 X1502, Silver, FHD, i3 1220P, 8GB DDR4, 256GB NVMe SSD, Intel UHD Graphics': ['Full HD'],
        'Refurbished N14 HP EliteBook 840 G7 / Intel 10310U Core i5 4x1.70 GHz / Intel UHD Graphics SM': [],
        'SAMSUNG ViewFinity S70H 27inch UHD IPS Monitor 60Hz': ['4K'],
        'EIZO FlexScan EV2456-BK computer monitor 61.2 cm (24.1") 1920 x 1200 pixels WUXGA LED Black': ['WUXGA'],
        '49" Samsung Odyssey OLED G93SD Monitor, OLED, 5120 x 1440, 240Hz': ['DQHD'],
        '29" LG 29U511A-B Ultrawide Monitor, IPS, WFHD 2560x1080': ['WFHD'],
        'iiyama G-MASTER GB2791QSU-B1 computer monitor 68.6 cm (27") 2560 x 1440 pixels Wide Quad HD': ['QHD'],
        '32" LG 32U990A-S UltraFine EVO Monitor, Nano IPS, 6144x3456, 60Hz': ['6K'],
    }
    wrong = {k: fr.resolution_stated(k) for k, v in res.items() if fr.resolution_stated(k) != v}
    check('resolution_uhd_graphics_wuxga_ultrawide', not wrong, wrong)

    # 10 CPU 'Ultra N' / 'Ryzen(tm)', OS 'W11P', iPadOS separate from iOS
    cpu = {'Intel Ultra 7 268V': ['Intel'], 'Surface Pro 11 13" Intel Ultra 7 - EP2-20226': ['Intel'], 'Core Ultra X7 368H': ['Intel'],
           'MSI Cyborg A17 AI AMD Ryzen\u2122 7 260 Laptop': ['AMD'], 'Microsoft Surface Laptop Ultra, Black, NVIDIA RTX Spark': []}
    wrong = {k: fr.cpu_detailed(k)[0] for k, v in cpu.items() if fr.cpu_detailed(k)[0] != v}
    os_ = {'Win11pro': ['Windows 11 Pro'], 'W11P': ['Windows 11 Pro'], 'W11H': ['Windows 11'], 'iPadOS 26': ['iPadOS'], 'iOS 18': ['iOS']}
    wrong.update({k: fr.operating_system(k) for k, v in os_.items() if fr.operating_system(k) != v})
    check('cpu_ultra_ryzen_os_w11p_ipados', not wrong, wrong)

    # 11 storage devices: large and decimal TB capacities
    sto = {'3.84TB Synology SAT5221 Drive, 2.5" NAS SSD': ['3.84 TB'], '6TB Seagate SkyHawk ST6000VX009 NVR Hard Drive': ['6 TB'],
           'Dysk HDD WD Red Plus WD100EFGX (10 TB ; 3.5"; 512 MB)': ['10 TB'], 'Synology RackStation RS2423RP+ 0 TB DiskStation': []}
    wrong = {k: fr.memory(k, 'storage-device')[1] for k, v in sto.items() if fr.memory(k, 'storage-device')[1] != v}
    check('storage_device_large_decimal_tb', not wrong, wrong)

    # 12 TV screen size from Samsung / LG / Sony model codes; category ranges are not sizes
    tv = {'QE75LS03HWUXZU The Frame Pro (2026)': [75.0], 'OLED83C67LA.AVS': [83.0], 'UE32F6000FUXXN': [32.0],
          'SONY TV K77XR8APAEP BRAVIA 8 / OLED': [77.0], 'LED-/ QLED-TV (70 - 79 Zoll, 177 - 201cm)': [], 'SRT 420 Android TV': []}
    wrong = {k: fr.tv_model_inch(k) for k, v in tv.items() if fr.tv_model_inch(k) != v}
    check('tv_model_code_size', not wrong, wrong)

    # 13 tablet brand only on the device itself
    acc = {'Apple USB-C to SD Card Reader, UHS-II, Mac, iPad Pro': True, 'APPLE Care for Enterprise iPad Pro 13inch (M4)': True,
           'Allen & Heath - QU-BRACKET, Tablet Bracket for QU Mixers': True, 'MicW i825 Omni Lavelier Mic + Accessory Kit for iPhone, iPad & Android': True,
           '11" iPad Pro (M5) Wi-Fi, Black, 1TB, Ultra Retina XDR Display, Nano-Texture Glass': False,
           'APPLE iPad mini Wi-Fi 256GB with standard glass - Midnight': False, 'Tablet Apple iPad Air 13 7 Gen (2025) M3 128GB WiFi': False}
    wrong = {k: fr.tablet_accessory(k) for k, v in acc.items() if fr.tablet_accessory(k) != v}
    if wrong == {}:
        fx = bf.extract('tech/tablets/tablets', 'Apple USB-C to SD Card Reader, UHS-II, Mac, iPad Pro', '', '', '', [])
        if fx.get('brand'):
            wrong['extract reader'] = fx.get('brand')
        fx = bf.extract('tech/tablets/tablets', '11" iPad Pro (M5) Wi-Fi, Black, 1TB', '', '', '', [])
        if fx.get('brand') != ['Apple']:
            wrong['extract ipad'] = fx.get('brand')
    check('tablet_brand_device_only', not wrong, wrong)

    # 14 e-reader storage incl 8 GB; phones do not get 8 GB storage
    er = {'PocketBook Verse 629 6" 8GB Wi-Fi Szary': ('ereader', ['8 GB']), 'Amazon Kindle 2026 16GB graphite': ('ereader', ['16 GB']),
          'OnePlus 9 - 6.55-inch - 8GB - 128GB - 5G': ('phone', ['128 GB'])}
    wrong = {k: fr.memory(k, kind)[1] for k, (kind, v) in er.items() if fr.memory(k, kind)[1] != v}
    if 'storage' not in bf.facets_for('tech/tablets/ereaders'):
        wrong['ereaders storage facet'] = 'missing'
    check('ereader_storage', not wrong, wrong)

    # 15 headphone type: clip-on / bone conduction are not True wireless; 'conduction ear' is not on-ear
    hp = {'JBL Soundgear Clips Open-Ear Clip-On Wireless Earbuds (32H Battery)': [], 'X22 Bluetooth Bone Conduction Ear Clip Headset': [],
          'Havit TW931 \u2013 TWS wireless headphones, white': ['True wireless'], 'Urbanista Santa Monica Wireless Earbuds': ['True wireless']}
    wrong = {k: fr.headphone_type(k) for k, v in hp.items() if fr.headphone_type(k) != v}
    check('headphone_type_clip_bone', not wrong, wrong)

    # 16 smartwatch GPS / LTE stated
    if not {'gps', 'lte'} <= set(bf.facets_for('tech/phones/smartwatches')):
        check('smartwatch_gps_lte', False, 'facet missing')
    else:
        fx = bf.extract('tech/phones/smartwatches', 'Apple Watch Ultra 4 49mm GPS + Cellular Titanium Smartwatch', '', '', '', [])
        fx2 = bf.extract('tech/phones/smartwatches', 'Samsung Galaxy Watch 8 40 mm Digital Wi-Fi', '', '', '', [])
        check('smartwatch_gps_lte', fx.get('gps') == ['GPS'] and fx.get('lte') == ['LTE / Cellular'] and not fx2.get('gps') and not fx2.get('lte'),
              {'ultra': {k: fx.get(k) for k in ('gps', 'lte')}, 'wifi': {k: fx2.get(k) for k in ('gps', 'lte')}})

    # 17 storage devices: interface speeds in the decoded path are not capacities; per-drive size dropped when total stated
    sd = ['256GB Kingston KC600, SSD, mSATA 3.0 (6Gb/s) | products 256gb kingston kc600 ssd msata 30.6gb s 3d tlc nand',
          '16TB Toshiba MG11SCA16TE Hard Disk Drive, 3.5", SAS-3 (12Gb/s) | products 16tb toshiba mg11sca16te hard disk drive 35 sas 3.12gb s cmr',
          '32TB OWC ThunderBlade X8, 8 x 4TB NVMe M.2', '3.84TB Synology SAT5221 Drive, 2.5" NAS SSD', '6TB Seagate SkyHawk ST6000VX009']
    want = [['256 GB'], ['16 TB'], ['32 TB'], ['3.84 TB'], ['6 TB']]
    got = [fr.drop_per_drive(x, fr.memory(x, 'storage-device')[1]) for x in sd]
    wrong = {x[:50]: g for x, g, w in zip(sd, got, want) if g != w}
    check('storage_speed_and_per_drive', not wrong, wrong)

    # 18 tablet accessory rule does not hit e-readers or tablet+keyboard bundles
    ta = {'PocketBook Verse reader (629) light blue': False, 'Samsung Galaxy Tab S10 Plus 5G + Keyboard |12GB RAM + 256 GB ROM': False,
          'Apple USB-C to SD Card Reader, UHS-II, Mac, iPad Pro': True}
    wrong = {k: fr.tablet_accessory(k) for k, v in ta.items() if fr.tablet_accessory(k) != v}
    check('tablet_accessory_reader_bundle', not wrong, wrong)

    # 19 storage noise: USB 3.0 / Ethernet speed / decimal restatement; RAM repeated as storage in a tag
    def _sd(x):
        n = fr._norm(x)
        return fr.drop_iface_noise(n, fr.drop_per_drive(n, fr.memory(n, 'storage-device')[1]))
    sn = {'USB 3.0 to Micro-B HDD Cable - 3m': [],
          'M5 Pro Silver/M5Pro-18C-CPU,20C-GPU/48GB/2TB SSD/2,5GB Ethernet': ['2 TB'],
          'Synology HAT3300-4T NAS 4TB SATA 3.5 HDD 3.5" 4.1 TB Serial ATA': ['4 TB'],
          '4TB Glyph Atom EX40 External SSD, Black, USB-C, 4000MB/s Read, 4000MB/s Write, USB4': ['4 TB'],
          '3.84TB Synology SAT5221 Drive': ['3.84 TB']}
    wrong = {k: _sd(k) for k, v in sn.items() if _sd(k) != v}
    lt = 'Notebook Lenovo V15 G4 83A100PBUS 15.6" Core i3-1315U 16 GB 512 GB SSD M.2 NVMe'
    r_, s_ = fr.memory(fr._norm(lt + ' | notebook 16gb ssd 512gb'), 'computer')
    got = fr.drop_ram_as_storage(fr._norm(lt), r_, s_)
    if got != ['512 GB']:
        wrong[lt] = got
    check('storage_noise_usb_ethernet_ram_tag', not wrong, wrong)

    # 20 Sony model codes carry the TV size (KD32W804P1AEP, Sony 55 – 55X7500H)
    tv = {'KD32W804P1AEP': [32.0], 'Sony 55 – 55X7500H HDR Smart Android LED Ultra HD 4K TV': [55.0]}
    wrong = {k: fr.tv_model_inch(k) for k, v in tv.items() if fr.tv_model_inch(k) != v}
    check('tv_sony_model_code_size', not wrong, wrong)

    # 21 clip-on / open-ear never True wireless, even when 'TWS' is stated; shop category 'Headphones & Earbuds' is not a type
    hp = {'Lenovo X500 Headset True Wireless Stereo (TWS) Ear-clip-on, Open-ear': [], 'Honor Choice Earbuds Clip In-Ear - Black': [],
          'JBL SoundGear Clips True Wirless Open Ear Earphones': [], 'Freeclip Wireless Bluetooth Earbuds': [],
          'Polaroid Bluetooth 35 Hour Headphones | Headphones & Earbuds': [], 'Sony WF-1000XM5 earbuds': ['True wireless']}
    wrong = {k: fr.headphone_type(k) for k, v in hp.items() if fr.headphone_type(k) != v}
    check('headphone_type_clip_always_and_category', not wrong, wrong)

    ok = all(r['ok'] for r in results)
    out = {'at': dt.datetime.now().astimezone().isoformat(timespec='seconds'), 'ok': ok, 'results': results}
    try:
        json.dump(out, open(os.path.join(ROOT, 'logs', 'facet_regression.json'), 'w'), ensure_ascii=False, indent=1)
    except Exception:
        pass
    for r in results:
        print(('PASS ' if r['ok'] else 'FAIL ') + r['fixture'] + '  ' + json.dumps(r['detail'], ensure_ascii=False)[:300])
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
