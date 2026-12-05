#!/usr/bin/env python3
"""Unit tests for the no-query browse-order builder. Zero AI tokens."""
import unittest, collections, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from write_product_search import build_browse_order, interleave_shop_ids, _is_browse_junk, BROWSE_SEED

def rec(title, path, img='x.jpg', price='10', currency='USD', stock='in', si=0, node=-1, flags=0):
    return [title, path, img, price, currency, stock, si, node, flags]

class InterleaveTests(unittest.TestCase):
    def test_round_robin_one_per_shop(self):
        rng = random.Random(1)
        shop_to_ids = {0: [1, 2, 3], 1: [10, 11], 2: [20]}
        ids = interleave_shop_ids(shop_to_ids, rng)
        self.assertEqual(sorted(ids), [1, 2, 3, 10, 11, 20])
        # first 3 (or as many shops) come from distinct shops
        first = ids[:3]
        owners = []
        inv = {i: s for s, lst in shop_to_ids.items() for i in lst}
        owners = [inv[i] for i in first]
        self.assertEqual(len(set(owners)), 3)

    def test_empty(self):
        self.assertEqual(interleave_shop_ids({}, random.Random(0)), [])


class JunkTests(unittest.TestCase):
    def test_collection_flag(self):
        self.assertTrue(_is_browse_junk('Hats', '/collections/hats', '', 2, 'https://shop.example/'))

    def test_no_path(self):
        self.assertTrue(_is_browse_junk('Hats', '', '', 0, 'https://shop.example/'))

    def test_blog_host(self):
        self.assertTrue(_is_browse_junk(
            'Conference discounts',
            'https://blog.bitvocation.com/p/bitcoin-conferences-with-discount',
            '',
            0,
            'https://blog.bitvocation.com/',
        ))

    def test_legal_path(self):
        self.assertTrue(_is_browse_junk('Privacy', '/privacy-policy', '', 0, 'https://shop.example/'))

    def test_real_product(self):
        self.assertFalse(_is_browse_junk('Coffee Mug', '/products/coffee-mug', '12', 0, 'https://shop.example/'))

    def test_shipping_addon_title(self):
        self.assertTrue(_is_browse_junk('Express shipping', '/products/express-shipping', '', 0, 'https://shop.example/'))


class BuildOrderTests(unittest.TestCase):
    def _shops(self, n=3):
        return [{'id': f's{i}', 'base': f'https://s{i}.example/'} for i in range(n)]

    def test_quality_first_and_interleaved(self):
        records = []
        # shop 0: quality, then no image
        records.append(rec('A good', '/products/a', si=0))
        records.append(rec('A bare', '/products/a2', img='', price='', currency='', si=0))
        # shop 1: quality
        records.append(rec('B good', '/products/b', si=1))
        # shop 2: quality + sold out + junk collection
        records.append(rec('C good', '/products/c', si=2))
        records.append(rec('C out', '/products/c-out', stock='out', si=2))
        records.append(rec('C coll', '/collections/all', flags=2, si=2))
        out = build_browse_order(records, self._shops(), 't')
        ids = out['ids']
        self.assertEqual(out['junkExcluded'], 1)
        self.assertEqual(out['soldOut'], 1)
        # quality (tier 0+1) are the three "good" items: ids 0, 2, 3
        quality = set(ids[:out['qualityCount']])
        self.assertEqual(quality, {0, 2, 3})
        # first three of the whole list should be one from each shop (the quality ones)
        self.assertEqual(out['qualityCount'], 3)
        first_shops = [records[i][6] for i in ids[:3]]
        self.assertEqual(sorted(first_shops), [0, 1, 2])
        # sold out last
        self.assertEqual(ids[-1], 4)
        # collection excluded
        self.assertNotIn(5, ids)

    def test_deterministic(self):
        records = [rec(f'P{i}', f'/products/p{i}', si=i % 5) for i in range(40)]
        a = build_browse_order(records, self._shops(5), 't')
        b = build_browse_order(records, self._shops(5), 't')
        self.assertEqual(a['ids'], b['ids'])
        self.assertEqual(BROWSE_SEED, 20261126)

    def test_no_duplicates(self):
        records = [rec(f'P{i}', f'/products/p{i}', si=i % 7) for i in range(200)]
        ids = build_browse_order(records, self._shops(7), 't')['ids']
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 200)


if __name__ == '__main__':
    unittest.main()
