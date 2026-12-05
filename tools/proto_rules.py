#!/usr/bin/env python3
"""Category rules for the admin-only comparison pages (/best/<slug>). Title regexes, case-insensitive."""
from __future__ import annotations
import re

FOR_RE = re.compile(r"\b(for|für|fur|pour|para|per|voor|za)\b.{0,40}\b(headphones?|earphones?|earbuds?|airpods|watch(es)?|smartwatch|iphone|ipad|macbook|laptop|notebook|galaxy watch|apple watch)\b", re.I)
CARD_RE = re.compile(r"\b(psa|bgs|sgc|cgc)\s?\d|\b\d{2,3}/\d{2,3}\b|\b(holo|foil|reverse holo|trading card|booster)\b", re.I)
GENERIC_EXC = re.compile(r"\b(gift cards?|vouchers?|e-?gift|subscriptions?|mystery box|mystery bundle|tickets?|workshop|course|experience|t-?shirts?|hoodie|mug|sticker|poster)\b", re.I)

CATEGORIES = {
 'headphones': dict(source='node', node=13, label='headphones',
    inc=r"\b(headphones?|earphones?|earbuds?|headset|iems?|in-ear|airpods)\b",
    exc=r"headphone saver|wireless headphones for deus|micro-speaker earphone|straps?|capra|ear ?pads?|\b(splitters?|adapters?|adaptors?|cables?|cases?|stands?|holders?|pads?|cushions?|ear ?tips?|tips|amplifiers?|amp|dac|covers?|hangers?|hooks?|mounts?|replacement|repair|upgrade kit|extensions?|dongles?|jack|pouch|bags?|skin|cleaning|cleaner|converters?|transmitters?|receivers?|clips?|exchangeable|musics?|intercom|therapy|protection|hearing protection|ear ?muffs?|earplugs?)\b|\bearphone microphone\b|\(\((cd|vinyl|lp|cassette)"),
 'watches': dict(source='node', node=28, label='watches',
    inc=r"\b(watch|watches|uhr|uhren|reloj|montre|horloge|zegarek|orologio|hodinky)\b",
    exc=r"^watch$|rio grande|deathwatch|watch master|\bhuawei watch|redmi watch|xiaomi watch|oneplus watch|amazfit|fitbit|garmin|apple watch|galaxy watch|smartwatch|watch towers?|voice recorder|nerdclock|chinchilla|steampunk|watch parts|first watch|officer|reptilian|spruch|krankenschwester|du arbeitest|gatecrash|knight watch|reloj inteligente|kids|smart ?watch(es)?|\buhr\b(?= find)|night'?s watch|death watch|dice|buttons?|watch movements?|beads|game of thrones|star wars|warhammer|aoS|set a watch|merchants of magick|\(\((cd|vinyl|lp)|\bcds?\b|board game|miniatures?|action figure|\b(bands?|straps?|box(es)?|winder|cases?|pouch|roll|tools?|stand|holder|display|remover|polish|links?|clasp|buckle|ring watch|smart ?watch(es)?|apple watch|galaxy watch)\b"),
 'smartwatches': dict(source='node', node=22, label='smartwatches',
    inc=r"\b(smart ?watch(es)?|apple watch|galaxy watch\d*|garmin (venu|forerunner|instinct|fenix|lily|vivoactive)|amazfit|fitbit|huawei watch|oneplus watch|oraimo watch|colmi|cmf (watch|smartwatch))\b",
    exc=r"\b(bands?|straps?|loops?|chargers?|charging|cases?|screen protectors?|protectors?|cables?|docks?|holders?|stands?|aria air|scale|smart ?ring|ring)\b"),
 'coffee': dict(source='node', node=34, label='coffee',
    pos=r"\b(beans?|ground|grounds|blend|roast(ed)?|drip|sachets?|capsules?|pods?|instant|arabica|robusta|espresso|filter|decaf|single origin|specialty|speciality|\d+\s?(g|kg|oz|lb)\b|bohnen|grani|grano)\b",
    inc=r"\b(coffee|kaffee|caf[eé]|caff[eè]|espresso|arabica|robusta)\b",
    exc=r"schokolade|chocolates?|cioccolat\w*|šalice|salice|cups?|liquore|liqueurs?|martini|cocktail|sirup|syrup|\b(mugs?|tasse|tassen|cups?|grinders?|machines?|makers?|tampers?|headcover|glass(es)?|mirror|cushions?|shim|mod|tubes?|cellar|kettle|scales?|pitchers?|jugs?|tumbler|thermos|brew(er)?s?|dripper|portafilter|baskets?|scoop|canisters?|jars?|storage|press|plunger|filtration|kit|refractometer|roaster|kolica|stroller|burger|cheeseburger|meal|salad|eatery|fries|for 2|t-?shirts?|hoodie|soap|scrub|syrup|liqueur)\b"),
 'lego': dict(source='brand', brand='lego', label='LEGO sets',
    inc=r"\blego\b",
    exc=r"\b(recruitment bag|keychains?|key rings?|storage|book|minifigure only|šećern\w*|secern\w*|sugar|icing|póló|polo|crocs|clogs?|bygglek|box with lid|the lego[®™]? engineer|t-?shirts?|shirt|hoodie|mug|lamp|light kit)\b"),
 'airpods': dict(source='brand', brand='airpods', label='AirPods',
    inc=r"\bairpods\b",
    exc=r"\b(cases?|covers?|tips|skins?|straps?|hooks?|ear ?hooks?|chargers?|cleaning)\b"),
 'ipad': dict(source='brand', brand='ipad', label='iPads',
    inc=r"\bipad\b",
    exc=r"panzerglass|displayschutz\w*|schutzfolie|screen ?guard|\b(cases?|covers?|keyboards?|pencil|folio|schutz\w*|screen protectors?|protectors?|glass|stands?|holders?|sleeves?|chargers?|cables?|adapters?|hubs?|card reader|bags?|stylus)\b"),
 'macbook': dict(source='brand', brand='macbook', label='MacBooks',
    inc=r"\bmacbook\b",
    exc=r"\b(cases?|covers?|sleeves?|chargers?|adapters?|hubs?|docks?|keyboards?|skins?|bags?|stands?|protectors?|schutz\w*|cables?|shell)\b"),
 'laptops': dict(source='node', node=17, label='laptops',
    inc=r"\b(laptops?|notebooks?|chromebooks?|macbook|surface laptop|ultrabook|thinkpad|ideapad|vivobook|zenbook|aspire|pavilion|elitebook|probook|latitude|inspiron)\b",
    exc=r"\brato\b|inalambrico|\bloci [a-z]\b|\bhdd\b|hard ?drive|2\.5\" laptop|laptop deck|tethergear|stol|dj desk|desk|nanokey|kvm|befestigung\w*|trays?|laptop trays|lader|rucksack|back ?pack|speaker set|def\w*pad|shield|expansion shelf|cloud access|privacy|lapdesk|briefcases?|tas|torba|rugzak|schoudertas|privacy screen|lapdesk|locks?|memory|so-dimm|ddr\d|laturi|lader|st[äa]nder|direct box|network card|chargers?|keyboards?|mouse|mice|rucksack|messenger|sleeves?|\b(bags?|backpacks?|sleeves?|chargers?|adapters?|stands?|coolers?|cooling|keyboards?|mouse|mice|docks?|hubs?|cases?|covers?|skins?|protectors?|cables?|batter(y|ies)|screens? replacement|ram|ssd|desktop|mini pc|monitor)\b"),
 'hardware wallets': dict(source='node', node=14, label='Bitcoin hardware wallets',
    pos=r"\b(hardware[ -]?wallet|denarnic\w*|signing device|ledger (nano|flex|stax)|trezor (safe|model|one)|coldcard ?(mk\d|q)|bitbox ?\d*|seedsigner\+?|blockstream jade|jade (plus|core)\b.*wallet|tapsigner|onekey (classic|pro|touch))\b",
    inc=r"\b(ledger|trezor|jade|coldcard|bitbox|seedsigner|keystone|tangem|passport|foundation|keepkey|safepal|ngrave|coolwallet|onekey|ellipal|cobo|blockstream|tapsigner|hardware wallet|signing device)\b",
    exc=r"enclosure|\(\((cd|vinyl|lp)|dice|warcry|warhammer|infinity|zvečka|passport wallet|rfid|hardcase|hard case|kupplung|patch panel|keystone korner|jadelink|trezor keep|varnostne|gehäuse|gehaeuse|ovitek|carving|plug african|fantasy & games|scalecolor|quick markers|vallejo|elodie|hazy jade|ovitek|zaščitni|cachette|ruksak|torba|patch panel|keystone jack|acrylic|pro acryl|paints?|\d+ml|wallpaper|sample|backpack|bag|fly on|thin coats|candy ink|do\b|stone washed|\b(connectivity pack|extension kit|smartcard|cases?|cables?|otg|stickers?|t-?shirts?|recovery sheets?|seed plates?|plates?|capsules?|backup|billfodl|cryptosteel|hodlr|book|poster)\b"),
}

PAGES = [
 dict(slug='headphones-under-500000-sats', category='headphones', maxSats=500_000),
 dict(slug='airpods-under-1000000-sats', category='airpods', maxSats=1_000_000),
 dict(slug='watches-under-500000-sats', category='watches', maxSats=500_000),
 dict(slug='smartwatches-under-1000000-sats', category='smartwatches', maxSats=1_000_000),
 dict(slug='laptops-under-5000000-sats', category='laptops', maxSats=5_000_000),
 dict(slug='macbooks-under-5000000-sats', category='macbook', maxSats=5_000_000),
 dict(slug='ipads-under-2500000-sats', category='ipad', maxSats=2_500_000),
 dict(slug='lego-under-250000-sats', category='lego', maxSats=250_000),
 dict(slug='coffee-under-50000-sats', category='coffee', maxSats=50_000),
]

_compiled = {}


def _c(p):
    if p not in _compiled:
        _compiled[p] = re.compile(p, re.I)
    return _compiled[p]


# the maintainer, 2026-12-03: never recommend hardware wallets on comparison pages (some get hacked).
WALLET_EXC = re.compile(r"\b(ledger|trezor|coldcard|bitbox\d*|seedsigner\+?|tapsigner|hardware[ -]?wallets?|onekey|keystone|jade (plus|core)|blockstream jade|ngrave|coolwallet|safepal|ellipal)\b", re.I)


def title_ok(cat: str, title: str) -> bool:
    c = CATEGORIES[cat]
    t = title or ''
    if not t or not _c(c['inc']).search(t):
        return False
    if c.get('pos') and not _c(c['pos']).search(t):
        return False
    if c.get('exc') and _c(c['exc']).search(t):
        return False
    if WALLET_EXC.search(t):
        return False
    if FOR_RE.search(t) or CARD_RE.search(t) or GENERIC_EXC.search(t):
        return False
    return True


def sats_text(n: int) -> str:
    return f'{n:,}'


def page_title(p: dict) -> str:
    return f"Best {CATEGORIES[p['category']]['label']} under {sats_text(p['maxSats'])} sats you can buy with bitcoin"
