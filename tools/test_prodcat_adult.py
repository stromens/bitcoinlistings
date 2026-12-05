#!/usr/bin/env python3
"""Regression tests for the Adult product category rules (zero AI, rule-based)."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import prodcat

def eq(got, want, label):
    if got != want:
        raise SystemExit(f'FAIL {label}: got {got!r}, want {want!r}')

# True adult products
eq(prodcat.classify('Black Anal Plug - Large'), 'adult', 'anal plug')
eq(prodcat.classify('PRETTY LOVE - ELEMENTAL VIBRATORE G-SPOT 30 MODALIT NERO'), 'adult', 'vibratore')
eq(prodcat.classify('SKINS - PRESERVATIVI PREMIUM ALLA FRAGOLA'), 'adult', 'preservativi')
eq(prodcat.classify('Glow-in-the-Dark Silicone Vibrating Cock Ring'), 'adult', 'cock ring')
eq(prodcat.classify('AMSTERDAM Kondom Baggie 10er Pack'), 'adult', 'kondom')
eq(prodcat.classify('Quick Extender Pro Booster Penis Pump'), 'adult', 'penis pump')
eq(prodcat.classify('10 Inch Ultra Real Dual Layer Suction Cup Dildo'), 'adult', 'dildo')

# Ordinary clothes stay in fashion
eq(prodcat.classify('Sex Pistols Holidays in the Sun T-Shirt'), 'fashion/clothing', 'sex pistols')
eq(prodcat.classify('Logo Uni-sex Full Zip Hoodie'), 'fashion/clothing', 'uni-sex')
eq(prodcat.classify('Sexy Backless Halter Maxi Dress'), 'fashion/clothing', 'sexy dress')
eq(prodcat.classify('cotton underwear boxers'), 'fashion/clothing', 'underwear')
eq(prodcat.classify('swimwear bikini'), 'fashion/clothing', 'bikini')
eq(prodcat.classify('Cradle of Filth Vestal Masturbation Long Sleeve T-Shirt'), 'fashion/clothing', 'merch t-shirt')
eq(prodcat.classify('silk lingerie set') in ('', 'fashion/clothing'), True, 'lingerie at a normal shop is not Adult')

# Word-boundary / other-domain false positives
assert prodcat.classify('Essex tea towel') != 'adult'
assert prodcat.classify('brass sextant marine') != 'adult'
assert prodcat.classify('Sussex honey 500g') != 'adult'
assert prodcat.classify('chain lubricant 50ml') != 'adult'
assert prodcat.classify('Dr Listons - Remarkable Lubricant 50ml') != 'adult'
assert prodcat.classify('Richard Mille RM 69 Tourbillon Erotic Titanium') != 'adult'
assert prodcat.classify('Cigarettes After Sex - AFFECTION ((Vinyl))') != 'adult'
assert prodcat.classify('Porno For Pyros - Good God Urge vinyl') != 'adult'
assert prodcat.classify('The Vibrators - Mars Casino (Pink Vinyl)') != 'adult'
assert prodcat.classify('FW 2003 Bondage Bustier Gown') != 'adult'
assert prodcat.classify('Dogwood Armory Aluminum G Spot V2 Forced Reset Trigger') != 'adult'
assert prodcat.classify('XP Pinpointer MI-4 - Vibrator Unit') != 'adult'
assert prodcat.classify('Wibrator do betonu 2300W') != 'adult'
assert prodcat.classify('Gode Nacht slaap good Möwe') != 'adult'
assert prodcat.classify('Lustiger Penis Spruch Shirt') != 'adult'
assert prodcat.classify('adult large t-shirt') != 'adult'
assert prodcat.classify('HDMI and Analogue Cross Converter') != 'adult'

# Shop flags
assert prodcat.is_adult_shop(name='Lingerie Harness Boutique', sells='Lingerie, harnesses and adult toys',
                            website='https://lingerieharnessboutique.com/')
assert prodcat.is_adult_shop(name='Peachlip', sells='Sex dolls, sex toys, lingerie', website='https://peachlip.com')
assert prodcat.is_adult_shop(name='Desiree', sells='Private AI companion chat platform', website='https://desiree.io/')
assert prodcat.is_adult_shop(name='Sissylover Academy', sells='Online feminization courses', website='https://sissylover.com/')
assert prodcat.is_adult_shop(category='Adult', name='Anything')
assert not prodcat.is_adult_shop(name='Sun Transmissions', sells='Automatic transmission and power-steering parts',
                                tags=['sexual wellness & adult toys', 'lube'],
                                description='Automatic transmission and power-steering parts for a range of vehicles.',
                                website='https://suntransmissions.com/')
assert not prodcat.is_adult_shop(name='Justin Reed', sells='Contemporary and luxury streetwear consignment')
eq(prodcat.classify('a USB charger', adult_shop=True), 'adult', 'all items at a dedicated shop')
assert 'adult' in prodcat.BROAD
print('test_prodcat_adult: all passed')
