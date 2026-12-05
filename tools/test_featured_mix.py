#!/usr/bin/env python3
"""Unit tests for homepage mix scoring. Zero AI, no network."""
import unittest
import featured_mix as fm

def rec(**kw):
    base = dict(
        title='Sony WH-1000XM5 Wireless Headphones',
        path='/products/sony-wh-1000xm5',
        img='https://cdn.example.com/products/sony.jpg',
        price='349.00',
        currency='USD',
        stock='in',
        shopId='shop1',
        node='electronics/audio',
        flags=0,
        shopCategory='Electronics',
    )
    base.update(kw)
    return base


class FeaturedMixTest(unittest.TestCase):
    def test_keeps_headphones(self):
        r = fm.consider(rec())
        self.assertIsNotNone(r)
        self.assertEqual(r['cat'], 'headphones')
        self.assertGreaterEqual(r['score'], 90)

    def test_excludes_gift_cards(self):
        for title in (
            'Amazon Gift Card $50',
            'SweetSats Gift Card',
            'ASOS NL Online Gift Card (Electronic Delivery)',
            'Digi Romania Top-up Instant',
            'BitCash is an easy-to-use prepaid electronic money',
            'iTunes Gift Card 25',
            'Steam Wallet Code',
        ):
            self.assertIsNone(fm.consider(rec(title=title)), title)

    def test_excludes_gift_card_shop_category(self):
        self.assertIsNone(fm.consider(rec(title='Nike Air Max 90', shopCategory='Gift Cards', node='fashion/shoes')))

    def test_excludes_courses_and_ebooks(self):
        for title in (
            'Ready for the King — Course Book PDF',
            '[ONLINE KURZ] Kettlebell CPS',
            'Freedom Membership',
            'Loneliness Is a Choice (Ebook + Audiobook)',
            'Live Webinar: Trade Better',
        ):
            self.assertIsNone(fm.consider(rec(title=title, node='books', shopCategory='Education')), title)

    def test_excludes_fasteners(self):
        for title in (
            'SLOTBOUT DIN603/555 M16X 60 4.8 VERZINKT',
            '8x50 schroeven',
            'M10x130 hex bolt',
            'Wood screws 4.0x30mm pack',
        ):
            self.assertIsNone(fm.consider(rec(title=title, node='tools', shopCategory='Hardware')), title)

    def test_allows_no_screw_ups_name(self):
        # "No Screw-Ups" is a product name, not a fastener. It is not a
        # title-required smart-home product either, so it simply stays out of the mix.
        self.assertIsNone(fm.is_excluded('The No Screw-Ups Switch and Outlet Pocket', 'electronics/smarthome', 'Electronics', 0))
        r = fm.consider(rec(title='Philips Hue White and Color Ambiance Smart Bulb', node='electronics/smarthome', price='49.99'))
        self.assertIsNotNone(r)
        self.assertEqual(r['cat'], 'smart-home')

    def test_excludes_price_out_of_range(self):
        self.assertIsNone(fm.consider(rec(price='10.00')))
        self.assertIsNone(fm.consider(rec(price='18447.00')))
        # 7999 ZAR ≈ $460, in range
        r = fm.consider(rec(title='Ladies Amaze Puff Mid Hooded Jacket', price='7999.00', currency='ZAR', node='fashion/clothing'))
        self.assertIsNotNone(r)
        # 249 ZAR ≈ $14.30, just under $15
        self.assertIsNone(fm.consider(rec(title='Paratrooper Watch Strap Grey', price='249.00', currency='ZAR', node='fashion/watches')))

    def test_excludes_sold_out_never_guesses(self):
        self.assertIsNone(fm.consider(rec(stock='out')))
        # unknown stock is allowed
        r = fm.consider(rec(stock=''))
        self.assertIsNotNone(r)

    def test_excludes_placeholder_image(self):
        self.assertIsNone(fm.consider(rec(img='https://example.com/woocommerce-placeholder.png')))
        self.assertIsNone(fm.consider(rec(img='')))

    def test_excludes_trading_bulk_and_digital_subs(self):
        self.assertIsNone(fm.consider(rec(title='Prize Pack Series 6', node='toys')))
        self.assertIsNone(fm.consider(rec(title='Google AI Pro / Gemini Pro | 6 Months', node='electronics')))

    def test_excludes_sku_and_adult_and_services(self):
        self.assertIsNone(fm.consider(rec(title='SKU-99421', node='electronics/phones')))
        self.assertIsNone(fm.consider(rec(node='adult')))
        self.assertIsNone(fm.consider(rec(title='Book a consulting call', node='services')))

    def test_phone_case_is_not_a_phone(self):
        r = fm.consider(rec(title='iPhone 15 Pro Leather Case', node='electronics/phones'))
        self.assertIsNone(r)
        self.assertIsNone(fm.consider(rec(title='Capa para Iphone Couro Cru', node='electronics/phones', price='179.00')))

    def test_hardware_wallet(self):
        # the maintainer 2026-12-04: hardware wallets and their cases/accessories are not featured in the mix.
        for title in (
            'Trezor Safe 5 Hardware Wallet',
            'HardCase ColdCard Q',
            'ColdCard Q - HardCase',
            'Ledger Nano X Case',
            'Ledger Nano Gen5 Magnet Folio',
            'Housse de protection pour Trezor Safe 7',
            'Ovitek za Trezor Safe 7, črn',
            'Trezor Safe 7 Screen Protector',
            'Blockstream Jade Plus Grey',
            'BitBox02 Hardware Wallet - Multi Edition',
            'Keystone 3 Pro - Krypto Hardware Wallet',
            'SeedSigner+ Case & Electronics Kit – Pi & microSD Required',
            'Foundation Passport Prime',
            'Foundation Prime',
            'Cryptosteel Seed12 backup',
            'Coinkite Tapsigner - NFC Hardware Wallet',
            'Blockstream Jade Plus ハードウェアウォレット(国内正規品)',
        ):
            self.assertIsNone(fm.consider(rec(title=title, node='electronics/bitcoin', price='169.00')), title)
        # Not false positives: Jade Audio headphones, Keystone shirts, WD My Passport drive
        for title, node in (
            ('FiiO - Jade Audio JT3 High-Fidelity Over-Ear Headphones - Black', 'electronics/audio'),
            ('"Keystone" Pittsburgh Unisex T-Shirt', 'fashion/shirts'),
            ('2TB WD My Passport Portable External HDD', 'electronics'),
        ):
            t = fm._norm(title)
            self.assertIsNone(fm.HARDWARE_WALLET_RX.search(t), title)

    def test_coffee_and_wine(self):
        self.assertEqual(fm.consider(rec(title='Ethiopian Natural Sidamo Guji', node='food/coffee', price='17.69'))['cat'], 'coffee')
        self.assertEqual(fm.consider(rec(title='Malbec Reserva 2021', node='food/alcohol/wine', price='22.00'))['cat'], 'wine-spirits')

    def test_pool_caps_per_shop_and_prefers_score(self):
        cands = []
        for i in range(10):
            cands.append(rec(title=f'Sony WH-1000XM5 Wireless Headphones {i}', shopId='a', price=str(200 + i)))
        for i in range(3):
            cands.append(rec(title=f'Generic Cable {i}', shopId='a', node='electronics/accessories', price='19.00'))
        pool = fm.build_featured_pool(cands)
        self.assertLessEqual(len([x for x in pool if x['shopId'] == 'a']), fm.POOL_PER_SHOP)
        self.assertTrue(all(x['cat'] == 'headphones' for x in pool))


    def test_pool_reserves_lower_weight_buckets(self):
        cands = []
        for i in range(400):
            cands.append(rec(title=f'Google Pixel 9 Pro {i}', shopId=f'phone{i//6}', node='electronics/phones', price='799.00'))
        for i in range(80):
            cands.append(rec(title=f'Malbec Reserva {i}', shopId=f'wine{i//3}', node='food/alcohol/wine', price='22.00'))
        for i in range(80):
            cands.append(rec(title=f'Ethiopian Coffee Beans {i}', shopId=f'cof{i//3}', node='food/coffee', price='18.00'))
        pool = fm.build_featured_pool(cands)
        cats = {x['cat'] for x in pool}
        self.assertIn('phones', cats)
        self.assertIn('wine-spirits', cats)
        self.assertIn('coffee', cats)
        wine = sum(1 for x in pool if x['cat'] == 'wine-spirits')
        self.assertGreaterEqual(wine, 20)


    def test_node_alone_is_not_enough(self):
        # prodcat may file these under a tempting node; the title is not the product
        self.assertIsNone(fm.consider(rec(title='Fallout: Wasteland Warfare - Mr Handy', node='electronics/phones')))
        self.assertIsNone(fm.consider(rec(title='Magnetic Motorcycle Tank Bag with Clear Phone Pocket', node='electronics/phones')))
        self.assertIsNone(fm.consider(rec(title='vidaXL Shoe Rack 35.4 Solid Acacia Wood', node='fashion/shoes')))
        self.assertIsNone(fm.consider(rec(title='Leaf Miner Predator (Diglyphus isaea) Vial of 500 Adults', node='electronics/bitcoin')))
        self.assertIsNone(fm.consider(rec(title='Gastronorm posude GN 1/2 Hotel tava', node='travel')))
        self.assertIsNone(fm.consider(rec(title='1 oz Silver Rectangular Coin Lunar Year of the Horse', node='fashion/watches')))
        self.assertIsNone(fm.consider(rec(title='Coffee Cat Poster', node='food/coffee', price='120.00', currency='AUD')))
        self.assertIsNone(fm.consider(rec(title='Galaxy Trucker', node='electronics/phones', price='31.19', currency='GBP')))
        self.assertIsNone(fm.consider(rec(title='HDD 500GB SATA 2.5 used', node='electronics/computers', price='45', currency='EUR')))
        self.assertIsNone(fm.consider(rec(title='3D-Custom Fit Metpad Insoles', node='fashion/shoes', price='95.00')))


    def test_chocolate_sweater_is_fashion(self):
        r = fm.consider(rec(title='Represent Logo Sweater Chocolate', node='food/sweets', price='80.00', currency='USD'))
        self.assertIsNotNone(r)
        self.assertEqual(r['cat'], 'fashion')


    def test_furniture_is_not_coffee(self):
        self.assertIsNone(fm.consider(rec(
            title='Cadeira de Aço Estofada Vetra - PU Café c/ Preto',
            node='food/coffee', price='869.90', currency='BRL')))

    def test_game_pack_is_not_a_phone(self):
        self.assertIsNone(fm.consider(rec(
            title="Marvel: Crisis Protocol - Galaxy's Deadliest Affiliation Pack",
            node='electronics/phones', price='53.99', currency='GBP')))
        self.assertIsNone(fm.consider(rec(
            title='Super Mario Galaxy + Super Mario Galaxy 2 (NS)',
            node='electronics/phones', price='80.00', currency='USD')))
        self.assertIsNone(fm.consider(rec(
            title='Prusament PETG Galaxy Black 2kg',
            node='electronics/phones', price='46.74', currency='EUR')))

    def test_real_phone_and_laptop_kept(self):
        r = fm.consider(rec(title='Samsung Galaxy S23 Plus 256GB', node='electronics/phones', price='399.00'))
        self.assertIsNotNone(r)
        self.assertEqual(r['cat'], 'phones')
        r = fm.consider(rec(title='Lenovo ThinkPad T15 Gen 1 15.6 i7-10610U 32GB 512GB', node='electronics/computers', price='449.00', currency='EUR'))
        self.assertIsNotNone(r)
        self.assertEqual(r['cat'], 'laptops')

    def test_implausible_laptop_price_excluded(self):
        self.assertIsNone(fm.consider(rec(
            title='Lenovo ThinkPad T15 Gen 1 15.6 i7-10610U 32GB 512GB Intel UHD Graphics Windows 11 Pro',
            node='electronics/computers', price='40', currency='EUR')))

    def test_bucket_price_floors(self):
        self.assertIsNone(fm.consider(rec(title='Sony WH-1000XM5 Wireless Headphones', price='15.00')))  # below $20
        r = fm.consider(rec(title='Sony WH-1000XM5 Wireless Headphones', price='29.00'))
        self.assertIsNotNone(r)


    def test_more_false_positives(self):
        self.assertIsNone(fm.consider(rec(title='Cane Creek HCR EC44/44 Internal Routed Headset - Fits 1.5" Tapered Steerer', node='electronics/audio', price='149.99')))
        self.assertIsNone(fm.consider(rec(title='Mila Teddy bear in suitcase', node='travel', price='39.90', currency='EUR')))
        self.assertIsNone(fm.consider(rec(title='Gourde Inox – 50cl – couleur Eucalyptus', node='food/sweets', price='39.00', currency='EUR')))
        self.assertIsNone(fm.consider(rec(title='Rugged iPad Case', node='electronics/tablets', price='89.99')))
        self.assertIsNone(fm.consider(rec(title='Preludes Airs & Yodels by Penguin Cafe Orchestra (CD, 1997)', node='food/coffee', price='36.99')))
        self.assertIsNone(fm.consider(rec(title='EOTech XPS3-2 Holographic Weapon Sight', node='electronics/computers', price='755.00')))
        self.assertIsNone(fm.consider(rec(title='Chris Cornell - Carry On (180 Gram Vinyl) (2 Lp\'s)', node='travel', price='39.27')))
        self.assertIsNone(fm.consider(rec(title='Charnel Watch : Flesh-eater Courts - Spearhead - Warhammer: AoS', node='fashion/watches', price='76.00', currency='GBP')))
        self.assertIsNone(fm.consider(rec(title='Signature Leather Band (Black) - Apple Watch 42-49mm', node='fashion/watches', price='45.00')))
        self.assertIsNone(fm.consider(rec(title='Billstone Avanti Plus 4 Carbon - Watch Winder', node='fashion/watches', price='725.00')))
        self.assertIsNone(fm.consider(rec(title='Nokta Headphones Adapter (6.3mm 1/4")', node='electronics/audio', price='29.99')))
        # still keep real ones
        self.assertEqual(fm.consider(rec(title='14" ASUS Vivobook Go 14 E410KA', node='electronics/computers', price='229.99', currency='GBP'))['cat'], 'laptops')
        self.assertEqual(fm.consider(rec(title='Audio-Technica ATH-M50x Closed-Back Dynamic Headphones', node='electronics/audio', price='159.00'))['cat'], 'headphones')
        self.assertIsNone(fm.consider(rec(title='Holy Wine Poster', node='food/alcohol/wine', price='120.00', currency='AUD')))
        self.assertIsNone(fm.consider(rec(title='CHOCOLAT - Tss Tss ((CD))', node='food/sweets', price='15.51')))
        self.assertIsNone(fm.consider(rec(title='Latitude 8 Light Chandelier Brushed Gold', node='electronics/computers', price='367.50')))
        self.assertIsNone(fm.consider(rec(title='Flight Led 3 Blade Coffee Ceiling Fan', node='food/coffee', price='3699.00', currency='ZAR')))
        self.assertIsNone(fm.consider(rec(title='Zhiyun Smooth Q4 Combo Smartphone 3-Axis Gimbal', node='electronics/phones', price='83.99', currency='GBP')))


    def test_cafe_color_apparel_is_not_coffee(self):
        for title in (
            'Pantalón Outdoor Hombre Sendero Café',
            'Mochila Trekking Tronador 15 lt Café',
            'Cortaviento Ultraligero Declive Café',
            'Cooler Tapado 24 lt Café',
            'Polerón Algodón Pampa Café',
            'Coffee Brown Leather Tote Bag',
        ):
            self.assertIsNone(fm.consider(rec(title=title, node='food/coffee', price='49.00')), title)
        # real coffee still kept, including origin names and café brands with product words
        self.assertEqual(fm.consider(rec(title='Ethiopian Natural Sidamo Guji', node='food/coffee', price='17.69'))['cat'], 'coffee')
        self.assertEqual(fm.consider(rec(title='1Zpresso Q Air Manual Coffee Grinder', node='food/coffee', price='101.00'))['cat'], 'coffee')
        self.assertEqual(fm.consider(rec(title='Caffè Vergnano 1882 Espresso, 100 Capsule', node='food/coffee', price='26.00', currency='EUR'))['cat'], 'coffee')
        self.assertEqual(fm.consider(rec(title='Umoja Premium Select African Coffee - 1 kg Whole Bean', node='food/coffee', price='39.99'))['cat'], 'coffee')

    def test_chocolate_requires_food_not_collectible(self):
        self.assertIsNone(fm.consider(rec(
            title='Snow Village Santa Prefers Chocolate',
            node='food/sweets', price='49.24')))
        self.assertIsNone(fm.consider(rec(
            title='Chocolate Angel Ornament Figurine',
            node='food/sweets', price='29.00')))
        self.assertEqual(fm.consider(rec(
            title='MONTEZUMAS White Chocolate Caramel Snowballs',
            node='food/sweets', price='28.00'))['cat'], 'chocolate')
        self.assertEqual(fm.consider(rec(
            title='41% Milk Chocolate Flat Bars from Scharffen Berger',
            node='food/sweets', price='98.89'))['cat'], 'chocolate')

    def test_trainer_requires_shoe_signals(self):
        self.assertIsNone(fm.consider(rec(
            title='COMPOSITE / TI ORCA TRAINER',
            node='fashion/shoes', price='320.00')))
        self.assertIsNone(fm.consider(rec(
            title='Air Max Vaporizer + 2 Gratis Füllkissen',
            node='fashion/shoes', price='169.00', currency='EUR')))
        self.assertIsNone(fm.consider(rec(
            title='ME Perfect Order Elite Trainer Box',
            node='fashion/shoes', price='49.99')))
        self.assertEqual(fm.consider(rec(
            title='Community Goods Air Force 1 Low Sneakers',
            node='fashion/shoes', price='200.00'))['cat'], 'sneakers')
        self.assertEqual(fm.consider(rec(
            title='Nike Air Max 1 86 Jacquemus White (Women\'s)',
            node='fashion/shoes', price='192.00'))['cat'], 'sneakers')
        self.assertEqual(fm.consider(rec(
            title='Adidas trainers size 42',
            node='fashion/shoes', price='80.00'))['cat'], 'sneakers')

    def test_travel_keeps_real_gear(self):
        self.assertEqual(fm.consider(rec(
            title='Carry-On Reiseflaschen 4er Set',
            node='travel', price='29.00'))['cat'], 'travel')
        self.assertEqual(fm.consider(rec(
            title='Weekender Travel Duffel Bag',
            node='fashion', price='79.00'))['cat'], 'travel')
        self.assertEqual(fm.consider(rec(
            title='Universal Travel Adapter',
            node='electronics', price='24.00'))['cat'], 'travel')
        self.assertIsNone(fm.consider(rec(
            title='Mila Teddy bear in suitcase',
            node='travel', price='39.90', currency='EUR')))


    def test_coffee_drops_collectibles_and_mugs(self):
        self.assertIsNone(fm.consider(rec(
            title='Lemax Coffee Klatch', node='food/coffee', price='63.95')))
        self.assertIsNone(fm.consider(rec(
            title='Personalized Grandpa Photo Coffee Mug', node='food/coffee', price='29.99')))
        self.assertEqual(fm.consider(rec(
            title='1Zpresso Q Air Manual Coffee Grinder', node='food/coffee', price='101.00'))['cat'], 'coffee')
        self.assertEqual(fm.consider(rec(
            title='Ethiopian Natural Sidamo Guji', node='food/coffee', price='17.69'))['cat'], 'coffee')

    def test_gadgets_drops_pill_tablets(self):
        self.assertIsNone(fm.consider(rec(
            title='Solgar Menopause Relief - 30 Tablet', node='electronics', price='45.00')))
        self.assertEqual(fm.consider(rec(
            title='Apple iPad Air 11-inch Wi-Fi 128GB', node='electronics/tablets', price='599.00'))['cat'], 'gadgets')

    def test_desktop_and_gpu_price_floor(self):
        self.assertIsNone(fm.consider(rec(
            title='Nordic Gaming Asgard Loke V3 Gaming PC Ultra 5 16GB RTX 5060 Ti 1TB',
            node='electronics/gaming', price='60', currency='EUR')))
        self.assertIsNone(fm.consider(rec(
            title='AFOX GeForce G210 1GB DDR2 Graphics Card',
            node='electronics/gaming', price='33.00')))
        # plausibly priced PC / card still kept
        r = fm.consider(rec(
            title='Nordic Gaming Asgard Loke V3 Gaming PC Ultra 5 16GB RTX 5060 Ti 1TB',
            node='electronics/gaming', price='899', currency='EUR'))
        self.assertIsNotNone(r)
        self.assertEqual(r['cat'], 'gaming')
        # a game stays on the regular gaming floor
        r = fm.consider(rec(
            title='Hades II Nintendo Switch 2 Edition - NS2',
            node='electronics/gaming', price='37.99', currency='GBP'))
        self.assertIsNotNone(r)
        self.assertEqual(r['cat'], 'gaming')

    def test_usd_conversion(self):
        self.assertAlmostEqual(fm.to_usd(100, 'USD'), 100)
        eur = fm.to_usd(100, 'EUR')
        self.assertTrue(100 < eur < 130)


    def test_excludes_prop_money(self):
        for title in (
            '$500,000 Full Print New Series Stacks & Duffel Bag',
            '$500,000 BLANK FILLER New Series Prop Money Stacks & Duffle Bag',
            '$102,000 RealAged Full Print New Series Bundles & Duffel Bag',
            'Movie Money Replica Bills Stack',
        ):
            self.assertIsNone(fm.consider(rec(title=title, node='travel', shopCategory='Other')), title)
        # A plain duffel from a prop-money shop stays out of the mix only
        self.assertIsNone(fm.consider(rec(
            title='Duffel Bag', node='travel', shopCategory='Other',
            shopName='Prop Money', shopSells='Realistic prop money for film, TV and photography')))
        # A normal travel duffel from any other shop is still fine
        self.assertIsNotNone(fm.consider(rec(
            title='Weekender Travel Duffel Bag', node='travel', price='79.00')))

    def test_excludes_weapons_drugs_peptides(self):
        self.assertIsNone(fm.consider(rec(
            title='Glock 19 9mm Pistol', node='electronics', shopCategory='E-commerce')))
        self.assertIsNone(fm.consider(rec(
            title='Cacao White Kratom Tea Bags', node='food/sweets', shopCategory='Food & Beverages')))
        self.assertIsNone(fm.consider(rec(
            title='Retatrutide 10mg Pen', node='beauty', shopCategory='Health')))
        self.assertIsNone(fm.consider(rec(
            title='BPC-157 Research Peptide 5mg', node='beauty', shopCategory='Health')))
        # Whole-shop mix exclusion for a peptides catalogue, but not a watch from a gun shop
        self.assertIsNone(fm.consider(rec(
            title='Vitamin D3 5000 IU Softgels', node='beauty', price='24.00',
            shopName='Durham Peptides', shopSells='Peptides')))
        self.assertIsNotNone(fm.consider(rec(
            title='Casio G-Shock GD1001B Tactical Digital LED Black Watch',
            node='electronics/wearables', price='99.00',
            shopName='Dirty Bird Guns & Ammo', shopSells='Hunting & firearms')))
        # Not false positives: a game, a sneaker name, mushroom coffee, a normal tactical watch
        self.assertIsNotNone(fm.consider(rec(
            title='Gunvolt Chronicles: Luminous Avenger iX 1+2 Dual Collection Nintendo Switch 2 Edition',
            node='electronics/gaming', price='49.99')))
        self.assertIsNotNone(fm.consider(rec(
            title='LSD Nebula Winter Sneakers', node='fashion/shoes', price='80.00')))
        self.assertIsNotNone(fm.consider(rec(
            title="Lion's Mane Mushroom Coffee Pods", node='food/coffee', price='24.00')))
        self.assertIsNotNone(fm.consider(rec(
            title='Casio G-Shock GD1001B Tactical Digital LED Black Watch',
            node='electronics/wearables', price='99.00')))

    def test_good_image_rejects_placeholders_and_known_bad(self):
        self.assertTrue(fm.good_image('https://cdn.example.com/products/sony.jpg'))
        self.assertFalse(fm.good_image('https://cdn.example.com/woocommerce-placeholder.png'))
        self.assertFalse(fm.good_image(''))
        # image_fill marks HTTP failures as 'http404' in _imgcheck
        prev = fm._BAD_IMGS
        fm._BAD_IMGS = {'https://cdn.example.com/gone.jpg'}
        try:
            self.assertFalse(fm.good_image('https://cdn.example.com/gone.jpg'))
            self.assertTrue(fm.good_image('https://cdn.example.com/products/sony.jpg'))
        finally:
            fm._BAD_IMGS = prev


if __name__ == '__main__':
    unittest.main()
