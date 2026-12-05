#!/usr/bin/env python3
"""Unit checks for stated size parsing. Never guesses a region. Exit 1 on failure."""
from __future__ import annotations
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from size_options import (
    classify_size, bucket_sizes, is_size_option, bigcommerce_sizes, generic_sizes, _letter,
)

FAIL = 0

def check(name, got, want):
    global FAIL
    ok = got == want
    if not ok:
        FAIL += 1
        print('FAIL', name, 'got', got, 'want', want)
    else:
        print('ok  ', name)


def main():
    # accuracy: "2 XL" is XXL, not XL
    check('2_space_xl', classify_size('2 XL', 'clothing'), [('size', 'XXL')])
    check('2xl', classify_size('2XL', 'clothing'), [('size', 'XXL')])
    check('3_space_xl', classify_size('3 XL', 'clothing'), [('size', '3XL')])
    check('plain_xl', classify_size('XL', 'clothing'), [('size', 'XL')])
    check('letter_m', classify_size('M', 'clothing'), [('size', 'M')])
    check('medium', classify_size('Medium', 'clothing'), [('size', 'M')])

    # composite labels: take every stated system, never invent one
    check('us_eu_clothing', classify_size('US 40 - EU 50', 'clothing'),
          [('size_num', '50')])
    check('it_eu', classify_size('IT 42 - EU 42', 'clothing'),
          [('size_num', '42')])  # same number once
    # IT 42 and EU 42 both add size_num 42 — should uniq in classify_size via seen
    check('shirt_collar', classify_size('US 15.5 - EU 39', 'clothing'),
          [('size_num', '39')])
    check('tracksuit_letter_and_num', classify_size('EU 50 - US 40 - M', 'clothing'),
          [('size_num', '50'), ('size', 'M')])
    check('tracksuit_2xl', classify_size('EU 56 - US 46 - 2XL', 'clothing'),
          [('size_num', '56'), ('size', 'XXL')])

    check('shoe_in_sole', classify_size('US 7 - EU 40 - UK 6 (in the sole)', 'shoes'),
          [('shoe_us', '7'), ('shoe_eu', '40'), ('shoe_uk', '6')])
    check('shoe_halves', classify_size('US 9.5 - EU 42.5 - UK 8.5 (in the sole)', 'shoes'),
          [('shoe_us', '9.5'), ('shoe_eu', '42.5'), ('shoe_uk', '8.5')])
    check('suffix_42_eu_shoes', classify_size('42 EU', 'shoes'), [('shoe_eu', '42')])
    check('suffix_42_eu_clothes', classify_size('42 EU', 'clothing'), [('size_num', '42')])

    # jacket US 40 is out of shoe US range; EU 50 is in EU shoe range — only stated-in-range
    check('jacket_as_shoes_no_us40', classify_size('US 40 - EU 50', 'shoes'),
          [('shoe_eu', '50')])

    # never guess bare 1–16 on shoes, or AU 8 on clothing
    check('bare_shoe_uslike', classify_size('8', 'shoes'), [])
    check('bare_clothing_au', classify_size('8', 'clothing'), [])
    check('bare_clothing_eu', classify_size('42', 'clothing'), [('size_num', '42')])
    check('bare_shoe_eu', classify_size('42', 'shoes'), [('shoe_eu', '42')])
    check('men_women_unlabeled', classify_size('Men 8 - Women 9.5', 'shoes'), [])
    check('ring_mm_skipped', classify_size('9 US (19mm)', 'clothing'), [])

    # one size / waist unchanged
    check('one_size', classify_size('One Size', 'clothing'), [('size', 'One size')])
    check('waist', classify_size('32/34', 'clothing'), [('waist', 'W32/L34')])
    check('us_only_clothing_kept', classify_size('US 8', 'clothing'), [('size_num', 'US 8')])
    check('eu_pref_only', classify_size('EU 42', 'clothing'), [('size_num', '42')])
    check('eu_pref_shoes', classify_size('EU 42', 'shoes'), [('shoe_eu', '42')])

    # option names
    for name in ('Size', 'Größe', 'Groesse', 'Taille', 'Storlek', 'Taglia', 'EU', 'US Men', "US Men's", 'UK'):
        if not is_size_option(name):
            global FAIL
            FAIL += 1
            print('FAIL is_size_option', name)
        else:
            print('ok   is_size_option', name)
    if is_size_option('packet size') or is_size_option('Screen size'):
        FAIL += 1
        print('FAIL non-size option names matched')
    else:
        print('ok   non-size option names rejected')

    # BigCommerce GraphQL-shaped payload, no variants
    gql = {
        'name': 'Duty Boot',
        'path': '/duty-boot/',
        'productOptions': {
            'edges': [
                {'node': {
                    'displayName': 'Color',
                    'values': {'edges': [{'node': {'label': 'Black'}}]},
                }},
                {'node': {
                    'displayName': 'Size',
                    'values': {'edges': [
                        {'node': {'label': '8'}},
                        {'node': {'label': '9'}},
                        {'node': {'label': 'EU 42'}},
                    ]},
                }},
            ]
        },
    }
    got = bigcommerce_sizes(gql)
    check('bc_gql_sizes', got, ['8', '9', 'EU 42'])
    check('bc_gql_shoes_bucket', bucket_sizes(got, 'shoes'),
          {'shoe_eu': ['42']})  # 8 and 9 unlabeled, not guessed

    letter_gql = {
        'productOptions': {'edges': [
            {'node': {'displayName': 'Größe',
                      'values': {'edges': [
                          {'node': {'label': 'S'}},
                          {'node': {'label': '2 XL'}},
                      ]}}}
        ]}
    }
    check('bc_gql_letter', bucket_sizes(bigcommerce_sizes(letter_gql), 'clothing'),
          {'size': ['S', 'XXL']})

    if FAIL:
        print(f'{FAIL} failed')
        return 1
    print('all passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
