/** Unit tests for browse-order.ts (rotate, diversify, shop lookup). */
import { browseHourSeed, rotateBrowseIds, diversifyIds, shopIndexForId, interleaveShopRanges } from '../app/lib/search/browse-order.ts'

function assert(cond: boolean, msg: string) {
  if (!cond) throw new Error(msg)
}

function testRotate() {
  const ids = Array.from({ length: 100 }, (_, i) => i)
  const a = rotateBrowseIds(ids, 100, 80)
  const b = rotateBrowseIds(ids, 101, 80)
  const a2 = rotateBrowseIds(ids, 100, 80)
  assert(a.join(',') === a2.join(','), 'same seed is deterministic')
  assert(a.join(',') !== b.join(','), 'different seeds produce different orders')
  assert(a.slice(0, 80).every(x => x < 80), 'quality prefix stays first')
  assert(new Set(a).size === 100, 'rotation keeps every id')
  const page1a = a.slice(0, 40)
  const page2a = a.slice(40, 80)
  const overlap = page1a.filter(x => page2a.includes(x))
  assert(overlap.length === 0, 'page 2 has no duplicates of page 1')
  const page1b = b.slice(0, 40)
  assert(page1a.join(',') !== page1b.join(','), 'two hours give different first pages')
}

function testDiversify() {
  // Enough shops: first page has at most 2 per shop.
  const many: { id: number; shop: number; score: number }[] = []
  for (let s = 0; s < 25; s++) {
    for (let i = 0; i < 5; i++) many.push({ id: s * 10 + i, shop: s, score: 1000 - s * 5 - i })
  }
  const outMany = diversifyIds(many)
  const first40 = outMany.slice(0, 40)
  const counts = new Map<number, number>()
  for (const p of first40) counts.set(p.shop, (counts.get(p.shop) || 0) + 1)
  assert(counts.size >= 20, `expected many shops on page 1, got ${counts.size}`)
  for (const [shop, n] of counts) {
    assert(n <= 2, `shop ${shop} flooded first page with ${n}`)
  }
  assert(outMany.length === many.length, 'diversify keeps all items')

  // Few shops: still include every shop, remainder is spread rather than one shop taking 30 slots.
  const few: { id: number; shop: number; score: number }[] = []
  for (let i = 0; i < 30; i++) few.push({ id: i, shop: 0, score: 100 - i })
  for (let i = 0; i < 10; i++) few.push({ id: 100 + i, shop: 1, score: 50 - i })
  for (let i = 0; i < 10; i++) few.push({ id: 200 + i, shop: 2, score: 40 - i })
  const outFew = diversifyIds(few).slice(0, 40)
  const c0 = outFew.filter(p => p.shop === 0).length
  const c1 = outFew.filter(p => p.shop === 1).length
  const c2 = outFew.filter(p => p.shop === 2).length
  assert(c1 >= 2 && c2 >= 2, `other shops buried: ${c0}/${c1}/${c2}`)
  assert(c0 <= 20, `shop 0 still floods page 1: ${c0}`)
}

function testShopIndex() {
  const shops = [
    { start: 0, count: 10 },
    { start: 10, count: 5 },
    { start: 15, count: 20 },
  ]
  assert(shopIndexForId(0, shops) === 0, 'id 0')
  assert(shopIndexForId(9, shops) === 0, 'id 9')
  assert(shopIndexForId(10, shops) === 1, 'id 10')
  assert(shopIndexForId(14, shops) === 1, 'id 14')
  assert(shopIndexForId(15, shops) === 2, 'id 15')
  assert(shopIndexForId(34, shops) === 2, 'id 34')
  assert(shopIndexForId(35, shops) === -1, 'id 35 missing')
  assert(shopIndexForId(-1, shops) === -1, 'negative')
}

function testInterleaveFallback() {
  const shops = [
    { id: 'a', start: 0, count: 4, catn: 0 },
    { id: 'b', start: 4, count: 3, catn: 0 },
    { id: 'c', start: 7, count: 2, catn: 0 },
  ]
  const allowed = new Set(['a', 'b', 'c'])
  const ids = interleaveShopRanges(shops, allowed, 42)
  assert(ids.length === 9, `expected 9, got ${ids.length}`)
  assert(new Set(ids).size === 9, 'no dups in fallback')
  const first3shops = ids.slice(0, 3).map(id => shopIndexForId(id, shops))
  assert(new Set(first3shops).size === 3, 'first row is one per shop')
}

function testHourSeed() {
  const h1 = browseHourSeed(1_700_000_000_000)
  const h2 = browseHourSeed(1_700_000_000_000 + 3_600_000)
  assert(h2 === h1 + 1, 'seed advances each hour')
}

testRotate()
testDiversify()
testShopIndex()
testInterleaveFallback()
testHourSeed()
console.log('test_browse_order.ts: ok')
