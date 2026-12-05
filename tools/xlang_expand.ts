import { getIndex } from '../app/lib/listings'
const idx = getIndex()
const L = process.env.HL || undefined
for (const q of process.argv.slice(2)) { console.log(q, JSON.stringify(idx.expand(q, { lang: L }).map(c => [c.label, [...c.variants]])), JSON.stringify([...idx.broadNodes(q, L)].slice(0,5).map(([n,w])=>[idx.taxo[n],w]))) }
