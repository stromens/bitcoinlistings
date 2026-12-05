#!/usr/bin/env python3
"""Unit tests for tools/esim_coverage.py (zero AI, deterministic)."""
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import esim_coverage as cov


def pc(title, category='', tags='', path=''):
    return cov.parse_coverage(title, category, tags, path)


class ParseCoverage(unittest.TestCase):
    def test_sweden_title(self):
        r = pc('eSIM, 10GB, 30 Days, Sweden')
        self.assertEqual(r['countries'], ['SE'])
        self.assertEqual(r['regions'], [])

    def test_sweden_swedish_name(self):
        r = pc('eSIM Sverige 10 GB 30 dagar')
        self.assertEqual(r['countries'], ['SE'])

    def test_sweden_german_french_spanish(self):
        self.assertEqual(pc('eSIM Schweden 5GB')['countries'], ['SE'])
        self.assertEqual(pc('Forfait Suède 10 Go')['countries'], ['SE'])
        self.assertEqual(pc('eSIM Suecia 10GB')['countries'], ['SE'])

    def test_asuncion_paraguay(self):
        r = pc('eSIM Paraguay – 5 GB – 30 days')
        self.assertEqual(r['countries'], ['PY'])
        r = pc('eSIM Paraguai 10GB')
        self.assertEqual(r['countries'], ['PY'])

    def test_iso3_query(self):
        r = pc('eSIM Sweden 10GB - 10 GB, 30 days', category='Sweden', path='/?c=SWE')
        self.assertEqual(r['countries'], ['SE'])
        r = pc('eSIM Afghanistan 1GB', path='/?c=AFG')
        self.assertEqual(r['countries'], ['AF'])

    def test_iso2_path(self):
        r = pc('United States eSIM', path='/esim/us')
        self.assertEqual(r['countries'], ['US'])
        r = pc('UAE eSIM', path='/esim/ae')
        self.assertEqual(r['countries'], ['AE'])

    def test_nadanada_suffix(self):
        r = pc('eSIM, 3GB, 30 Days, Liberia', category='fixed_3GB_30D_LR', path='/esim/liberia?bundle=fixed_3GB_30D_LR')
        self.assertEqual(r['countries'], ['LR'])
        r = pc('eSIM, 1GB, 7 Days, Europe Extra', category='fixed_1GB_7D_EUROPE')
        self.assertEqual(r['countries'], [])
        self.assertIn('europe', r['regions'])

    def test_europe_not_expanded_to_sweden(self):
        r = pc('eSIM Europe - 10 GB, 30 days', path='/destinations/europe')
        self.assertEqual(r['countries'], [])
        self.assertIn('europe', r['regions'])

    def test_global_not_assigned_to_countries(self):
        r = pc('Buy eSIM Unlimited Lite — Global, 10 Days', category='Global eSim', tags='Global eSim|')
        self.assertEqual(r['countries'], [])
        self.assertIn('global', r['regions'])

    def test_africa_areas_is_region_only(self):
        r = pc('Africa (21 areas) eSIM', path='/esims/africa-21-areas')
        self.assertEqual(r['countries'], [])
        self.assertIn('africa', r['regions'])

    def test_structured_country_list_assigned(self):
        r = pc(
            'Buy eSIM Unlimited 30 Days Balkans',
            category='Albania Bosnia and Herzegovina Bulgaria Croatia Greece Macedonia',
            tags='Albania|Bosnia and Herzegovina,Bulgaria,Croatia,Greece,Macedonia',
        )
        self.assertEqual(r['countries'], ['AL', 'BA', 'BG', 'GR', 'HR', 'MK'])
        # title also says Balkans
        self.assertIn('balkans', r['regions'])

    def test_china_hk_macau(self):
        r = pc(
            'Buy eSIM 3HK China / Hong Kong / Macau 30 GB, 365 days',
            category='China Hong Kong Local eSim Macau',
            tags='China|Hong Kong,Local eSim,Macau',
        )
        self.assertEqual(r['countries'], ['CN', 'HK', 'MO'])

    def test_south_africa_not_africa_only(self):
        r = pc('South Africa 1GB 30 Days')
        self.assertEqual(r['countries'], ['ZA'])
        self.assertNotIn('africa', r['regions'])

    def test_papua_new_guinea_not_guinea(self):
        r = pc('eSIM Papua New Guinea 5GB')
        self.assertEqual(r['countries'], ['PG'])
        self.assertNotIn('GN', r['countries'])

    def test_dominican_not_dominica(self):
        r = pc('eSIM Dominican Republic 5GB')
        self.assertEqual(r['countries'], ['DO'])
        self.assertNotIn('DM', r['countries'])

    def test_guinea_variants(self):
        self.assertEqual(pc('eSIM Equatorial Guinea 1GB')['countries'], ['GQ'])
        self.assertEqual(pc('eSIM Guinea-Bissau 1GB')['countries'], ['GW'])
        self.assertEqual(pc('eSIM Guinea 1GB')['countries'], ['GN'])

    def test_congo_variants(self):
        self.assertEqual(pc('eSIM Democratic Republic of the Congo 1GB')['countries'], ['CD'])
        self.assertEqual(pc('eSIM Republic of the Congo 1GB')['countries'], ['CG'])

    def test_korea_sudan(self):
        self.assertEqual(pc('eSIM South Korea 5GB')['countries'], ['KR'])
        self.assertEqual(pc('eSIM North Korea 5GB')['countries'], ['KP'])
        self.assertEqual(pc('eSIM South Sudan 5GB')['countries'], ['SS'])
        self.assertEqual(pc('eSIM Sudan 5GB')['countries'], ['SD'])

    def test_uk_usa_uae_aliases(self):
        self.assertEqual(pc('UK 1GB 7 Days')['countries'], ['GB'])
        self.assertEqual(pc('USA 1GB 7 Days')['countries'], ['US'])
        self.assertEqual(pc('UAE eSIM')['countries'], ['AE'])

    def test_usip_not_a_country_code_false_positive(self):
        r = pc('United States 1GB 7Days (USIP)')
        self.assertEqual(r['countries'], ['US'])

    def test_it_in_title_is_not_italy_unless_named(self):
        r = pc('Buy eSIM Premium Unlimited 5 Days China')
        self.assertEqual(r['countries'], ['CN'])
        self.assertNotIn('IT', r['countries'])

    def test_n_countries_count_is_not_coverage(self):
        r = pc('eSIM Global Package 10GB - 10 GB, 30 days', category='120 countries', path='/?pg=Global%20Package%2010GB')
        self.assertEqual(r['countries'], [])
        self.assertIn('global', r['regions'])

    def test_encryptsim_slug(self):
        r = pc('eSIM Sweden - 10 GB, 30 days', path='/destinations/sweden#foo')
        self.assertEqual(r['countries'], ['SE'])

    def test_aland(self):
        r = pc('eSIM, 1GB, 7 Days, Aaland Islands')
        self.assertEqual(r['countries'], ['AX'])

    def test_canary_islands(self):
        r = pc('eSIM Canary Islands 5GB', tags='Canary Islands|')
        self.assertEqual(r['countries'], ['IC'])

    def test_macedonia_alias(self):
        r = pc('eSIM Macedonia 5GB')
        self.assertEqual(r['countries'], ['MK'])

    def test_ivory_coast(self):
        self.assertEqual(pc('eSIM Ivory Coast 5GB')['countries'], ['CI'])
        self.assertEqual(pc('eSIM Côte d\'Ivoire 5GB')['countries'], ['CI'])

    def test_unknown_device_is_empty(self):
        r = pc('Mikrotik Chateau 5G R17 ax – eSIM, Smart aggregation + wide regional FDD+TDD')
        self.assertEqual(r['countries'], [])
        self.assertEqual(r['regions'], [])

    def test_eu_and_uk(self):
        r = pc('eSIM European Union and United Kingdom – 10 GB – 30 days', category='European Union and United Kingdom')
        self.assertIn('GB', r['countries'])
        self.assertTrue('eu' in r['regions'] or 'europe' in r['regions'])

    def test_size_and_days(self):
        self.assertEqual(cov.parse_size('eSIM Sudan – 10 GB – 30 days'), (10, 30))
        self.assertEqual(cov.parse_size('United States 1GB 7Days (USIP)'), (1, 7))
        self.assertEqual(cov.parse_size('eSIM Sudan – Unlimited – 10 days')[0], -1.0)
        self.assertEqual(cov.parse_size('eSIM Sudan – Unlimited – 10 days')[1], 10)
        gb, days = cov.parse_size('eSIM Afghanistan 0.49GB - 502 MB, 1 days')
        self.assertAlmostEqual(gb, 0.49, places=2)
        self.assertEqual(days, 1)
        self.assertEqual(cov.parse_size('Mystery product')[0], None)



    def test_eu_uk_not_bosnia(self):
        r = pc('eSIM European Union and United Kingdom – Unlimited – 30 days',
               path='2esim-european-union-and-united-12/')
        self.assertEqual(r['countries'], ['GB'])
        self.assertIn('eu', r['regions'])
        self.assertNotIn('BA', r['countries'])
        self.assertNotIn('AD', r['countries'])

    def test_non_latin_sweden(self):
        self.assertEqual(pc('eSIM Швеция 10GB')['countries'], ['SE'])
        self.assertEqual(pc('eSIM 瑞典 10GB')['countries'], ['SE'])
        self.assertEqual(pc('eSIM السويد 10GB')['countries'], ['SE'])

    def test_and_not_andorra(self):
        r = pc('Buy eSIM Premium Unlimited 5 Days China')
        self.assertNotIn('AD', r['countries'])
        self.assertNotIn('BA', r['countries'])


class PlaceUniqueness(unittest.TestCase):
    """Grid, catalog and plan-list duplicates must not creep back in."""

    ALIAS_GROUPS = [
        ['Czechia', 'Czech Republic'],
        ['Türkiye', 'Turkey', 'Turkiye'],
        ['Korea', 'South Korea', 'Republic of Korea', 'Korea, Republic of'],
        ['North Korea', "Korea, Democratic People's Republic of", 'DPRK'],
        ['Russia', 'Russian Federation'],
        ['Vietnam', 'Viet Nam'],
        ['Taiwan', 'Taiwan, Province of China'],
        ['Iran', 'Iran, Islamic Republic of'],
        ['Syria', 'Syrian Arab Republic'],
        ['Laos', "Lao People's Democratic Republic"],
        ['Moldova', 'Republic of Moldova'],
        ['Tanzania', 'United Republic of Tanzania'],
        ['North Macedonia', 'Macedonia'],
        ['Eswatini', 'Swaziland'],
        ['Cabo Verde', 'Cape Verde'],
        ["Côte d'Ivoire", 'Ivory Coast', "Cote d'Ivoire"],
        ['Timor-Leste', 'East Timor', 'Timor Leste'],
        ['Myanmar', 'Burma'],
        ['United States', 'USA', 'United States of America'],
        ['United Kingdom', 'UK', 'Great Britain'],
        ['United Arab Emirates', 'UAE'],
        ['Palestine', 'Palestinian Territory', 'Palestinian Territories'],
        ['Macao', 'Macau'],
        ['Vatican City', 'Holy See', 'Vatican'],
    ]

    def _places(self):
        return cov.places()

    def test_places_json_unique_slugs_and_codes(self):
        data = self._places()
        for kind, rows, slug_key, code_key in (
            ('country', data['countries'], 'slug', 'code'),
            ('region', data['regions'], 'slug', 'id'),
        ):
            slugs = [r[slug_key] for r in rows]
            codes = [r[code_key] for r in rows]
            names = [r['name'].strip().lower() for r in rows]
            self.assertEqual(len(slugs), len(set(slugs)), f'duplicate {kind} slugs')
            self.assertEqual(len(codes), len(set(codes)), f'duplicate {kind} codes')
            self.assertEqual(len(names), len(set(names)), f'duplicate {kind} names: {[n for n in names if names.count(n)>1]}')

    def test_alias_variants_map_to_one_country(self):
        data = self._places()
        by_alias = {}
        for c in data['countries']:
            for a in c['aliases'] + [c['name'], c['slug'].replace('-', ' ')]:
                by_alias.setdefault(a.strip().lower(), set()).add(c['code'])
        for group in self.ALIAS_GROUPS:
            codes = set()
            hit = []
            for name in group:
                key = name.strip().lower()
                if key in by_alias:
                    codes |= by_alias[key]
                    hit.append(name)
            self.assertLessEqual(len(codes), 1, f'alias group split across countries {group} -> {codes} (matched {hit})')

    def test_coverage_places_unique_slug_code_name(self):
        path = Path(__file__).resolve().parent.parent / 'app' / 'data' / 'esim-coverage.json'
        if not path.exists():
            self.skipTest('esim-coverage.json missing')
        import json
        places = json.loads(path.read_text())['places']
        slugs = [p['slug'] for p in places]
        self.assertEqual(len(slugs), len(set(slugs)), 'duplicate coverage slugs')
        for kind in ('country', 'region'):
            rows = [p for p in places if p['kind'] == kind]
            codes = [p['code'] for p in rows]
            names = [p['name'].strip().lower() for p in rows]
            self.assertEqual(len(codes), len(set(codes)), f'duplicate coverage {kind} codes')
            self.assertEqual(len(names), len(set(names)), f'duplicate coverage {kind} names')

    def test_plan_lists_unique_shop_title_price(self):
        """Same shop + bundle (title+price) must not appear twice on one /esim/<slug> page."""
        root = Path(__file__).resolve().parent.parent
        cov_path = root / 'app' / 'data' / 'esim-coverage.json'
        meta_path = root / 'app' / 'public' / 'es' / 'meta.json'
        if not cov_path.exists() or not meta_path.exists():
            self.skipTest('esim coverage or shards missing')
        import json, collections
        covj = json.loads(cov_path.read_text())
        meta = json.loads(meta_path.read_text())
        recs = []
        for i in range(meta['shardCount']):
            recs.extend(json.loads((root / 'app' / 'public' / 'es' / 'p' / f'{i}.json').read_text()))
        dup_places = []
        for p in covj['places']:
            bag = collections.defaultdict(list)
            for gid in p['ids']:
                rec = recs[gid]
                shop = meta['shops'][rec[6]]['id']
                bag[(shop, (rec[0] or '').strip().lower(), str(rec[3] or ''), rec[4] or '')].append(gid)
            dups = {k: v for k, v in bag.items() if len(v) > 1}
            if dups:
                dup_places.append((p['slug'], len(dups)))
        self.assertEqual(dup_places, [], f'plan-list dups in {len(dup_places)} places')

    def test_gridSections_excludes_popular_from_countries(self):
        src = (Path(__file__).resolve().parent.parent / 'app' / 'lib' / 'esim.ts').read_text()
        self.assertIn('popularSlugs', src)
        self.assertIn('!popularSlugs.has(c.slug)', src)


class NadanadaPaths(unittest.TestCase):
    def setUp(self):
        import shop_adapters as sa
        self.sa = sa

    def test_country_and_region_use_data_plans(self):
        self.assertEqual(
            self.sa._nadanada_esim_path('el-salvador', 'fixed_2GB_15D_SV'),
            '/esim/data-plans/el-salvador?bundle=fixed_2GB_15D_SV',
        )
        self.assertEqual(
            self.sa._nadanada_esim_path('europe', 'fixed_1GB_7D_EU'),
            '/esim/data-plans/europe?bundle=fixed_1GB_7D_EU',
        )
        self.assertEqual(
            self.sa._nadanada_esim_path('global-lite', 'fixed_1GB_7D_GLOBALLITE'),
            '/esim/data-plans/global-lite?bundle=fixed_1GB_7D_GLOBALLITE',
        )

    def test_specials_keep_dedicated_pages(self):
        self.assertEqual(
            self.sa._nadanada_esim_path('nadaeuro', 'travelg_2GB_50SMS_50MIN_7D_EU'),
            '/esim/nadaeuro?bundle=travelg_2GB_50SMS_50MIN_7D_EU',
        )
        self.assertEqual(
            self.sa._nadanada_esim_path('nadaworld', 'global-31-20gb', 'https://nadanada.me/esim/nadaworld'),
            '/esim/nadaworld?bundle=global-31-20gb',
        )

    def test_coverage_understands_new_paths(self):
        r = pc('eSIM, 2GB, 15 Days, El Salvador', category='fixed_2GB_15D_SV',
               path='/esim/data-plans/el-salvador?bundle=fixed_2GB_15D_SV')
        self.assertEqual(r['countries'], ['SV'])
        r = pc('eSIM, 1GB, 7 Days, Global Lite', category='fixed_1GB_7D_GLOBALLITE',
               path='/esim/data-plans/global-lite?bundle=fixed_1GB_7D_GLOBALLITE')
        self.assertIn('global', r['regions'])


if __name__ == '__main__':
    unittest.main()
