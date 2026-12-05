const t0 = performance.now()
import('../app/lib/search/xlang').then(m => { const t1 = performance.now(); console.log(m.xlStats(), 'import ms', (t1 - t0).toFixed(1), 'build ms', (performance.now() - t1).toFixed(1)); console.log(m.xlVariants('pescado'), m.xlLookup('vis'), m.xlLookup('vis', 'nl')) })
