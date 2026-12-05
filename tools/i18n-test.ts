/** Per-language search checks. Run: cd app && npx tsx ../tools/i18n-test.ts */
import fs from 'fs'
import { SearchIndex, normalize, tokens } from '../app/lib/search/engine'

const data = JSON.parse(fs.readFileSync(__dirname + '/../app/data/search-index.json', 'utf8'))
const idx = new SearchIndex(data.docs)

function hay(d: any) {
  return [d.name, d.sells, d.category, ...(d.tags || [])].filter(Boolean).join(' ').toLowerCase()
}

type Case = { q: string; expect: RegExp; note?: string }

const SUITES: { lang: string; label: string; cases: Case[] }[] = [
  { lang: 'en', label: 'English', cases: [
    { q: 'coffee', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'clothing', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'vpn', expect: /vpn|privacy|wireguard|proxy/ },
  ]},
  { lang: 'zh', label: 'Mandarin Chinese', cases: [
    { q: '咖啡', expect: /coffee|espresso|roaster|cafe/ },
    { q: '衣服', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: '机票', expect: /flight|airline|travel|air / },
  ]},
  { lang: 'hi', label: 'Hindi', cases: [
    { q: 'कॉफी', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'कपड़े', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'किताब', expect: /book|publish|ebook/ },
  ]},
  { lang: 'es', label: 'Spanish', cases: [
    { q: 'café', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'ropa', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'vuelos', expect: /flight|airline|travel|air / },
  ]},
  { lang: 'fr', label: 'French', cases: [
    { q: 'café', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'vêtements', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'livres', expect: /book|publish|ebook/ },
  ]},
  { lang: 'ar', label: 'Arabic', cases: [
    { q: 'قهوة', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'ملابس', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'كتب', expect: /book|publish|ebook/ },
  ]},
  { lang: 'bn', label: 'Bengali', cases: [
    { q: 'কফি', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'কাপড়', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'বই', expect: /book|publish|ebook/ },
  ]},
  { lang: 'pt', label: 'Portuguese', cases: [
    { q: 'café', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'roupa', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'livros', expect: /book|publish|ebook/ },
  ]},
  { lang: 'ru', label: 'Russian', cases: [
    { q: 'кофе', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'одежда', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'книги', expect: /book|publish|ebook/ },
  ]},
  { lang: 'ur', label: 'Urdu', cases: [
    { q: 'کافی', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'کپڑے', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'کتاب', expect: /book|publish|ebook/ },
  ]},
  { lang: 'id', label: 'Indonesian', cases: [
    { q: 'kopi', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'pakaian', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'buku', expect: /book|publish|ebook/ },
  ]},
  { lang: 'de', label: 'German', cases: [
    { q: 'kaffee', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'kleidung', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'bücher', expect: /book|publish|ebook/ },
  ]},
  { lang: 'ja', label: 'Japanese', cases: [
    { q: 'コーヒー', expect: /coffee|espresso|roaster|cafe/ },
    { q: '服', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: '本', expect: /book|publish|ebook/ },
  ]},
  { lang: 'pcm', label: 'Nigerian Pidgin', cases: [
    { q: 'chop', expect: /food|coffee|tea|meat|grocery|beverage|restaurant|chocolate/ },
    { q: 'fone', expect: /phone|smartphone|mobile|iphone|pixel/ },
    { q: 'cloth', expect: /cloth|apparel|fashion|shirt|wear/ },
  ]},
  { lang: 'sw', label: 'Swahili', cases: [
    { q: 'kahawa', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'nguo', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'kitabu', expect: /book|publish|ebook/ },
  ]},
  { lang: 'mr', label: 'Marathi', cases: [
    { q: 'कॉफी', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'कपडे', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'पुस्तक', expect: /book|publish|ebook/ },
  ]},
  { lang: 'te', label: 'Telugu', cases: [
    { q: 'కాఫీ', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'బట్టలు', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'పుస్తకం', expect: /book|publish|ebook/ },
  ]},
  { lang: 'tr', label: 'Turkish', cases: [
    { q: 'kahve', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'giyim', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'kitap', expect: /book|publish|ebook/ },
  ]},
  { lang: 'ta', label: 'Tamil', cases: [
    { q: 'காபி', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'ஆடை', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'புத்தகம்', expect: /book|publish|ebook/ },
  ]},
  { lang: 'vi', label: 'Vietnamese', cases: [
    { q: 'cà phê', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'quần áo', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'sách', expect: /book|publish|ebook/ },
  ]},
  { lang: 'ko', label: 'Korean', cases: [
    { q: '커피', expect: /coffee|espresso|roaster|cafe/ },
    { q: '옷', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: '책', expect: /book|publish|ebook/ },
  ]},
  { lang: 'it', label: 'Italian', cases: [
    { q: 'caffè', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'vestiti', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'libri', expect: /book|publish|ebook/ },
  ]},
  { lang: 'sv', label: 'Swedish', cases: [
    { q: 'kaffe', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'kläder', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'böcker', expect: /book|publish|ebook/ },
  ]},
  { lang: 'nl', label: 'Dutch', cases: [
    { q: 'koffie', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'kleding', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'boeken', expect: /book|publish|ebook/ },
  ]},
  { lang: 'pl', label: 'Polish', cases: [
    { q: 'kawa', expect: /coffee|espresso|roaster|cafe/ },
    { q: 'ubrania', expect: /cloth|apparel|fashion|shirt|wear/ },
    { q: 'książki', expect: /book|publish|ebook/ },
  ]},
]

let pass = 0, fail = 0
const failures: string[] = []
for (const s of SUITES) {
  let ok = 0, bad = 0
  for (const c of s.cases) {
    const hits = idx.search(c.q, { limit: 20 })
    const relevant = hits.slice(0, 8).some(h => c.expect.test(hay(h.doc)))
    const good = hits.length > 0 && relevant
    if (good) { ok++; pass++ } else { bad++; fail++; failures.push(`${s.lang} "${c.q}" tokens=${JSON.stringify(tokens(c.q))} hits=${hits.length} top=${hits.slice(0,3).map(h=>h.doc.name).join(' | ')}`) }
  }
  console.log(`${s.lang.padEnd(4)} ${s.label.padEnd(22)} ${ok}/${s.cases.length} ${bad ? 'FAIL' : 'PASS'}`)
}
console.log(`\nTOTAL ${pass} passed, ${fail} failed of ${pass+fail}`)
if (failures.length) {
  console.log('\nFailures:')
  for (const f of failures) console.log(' -', f)
}
process.exit(fail ? 1 : 0)
