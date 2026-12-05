
// Comprehensive country name to ISO 3166-1 alpha-2 code mapping
export interface CountryMapping {
  name: string
  code: string
  flagUrl: string
  aliases?: string[]
}

// Special handling for worldwide - returns globe icon
export const WORLDWIDE_MAPPING: CountryMapping = {
  name: 'Worldwide',
  code: 'WW',
  flagUrl: 'https://cdnjs.cloudflare.com/ajax/libs/twemoji/14.0.2/svg/1f30d.svg',
  aliases: ['worldwide', 'global', 'international', 'world']
}

// Comprehensive country mappings with proper ISO codes - ALL WORLD COUNTRIES
export const COUNTRY_MAPPINGS: CountryMapping[] = [
  // A
  { name: 'Afghanistan', code: 'AF', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/af.svg' },
  { name: 'Albania', code: 'AL', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/al.svg' },
  { name: 'Algeria', code: 'DZ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/dz.svg' },
  { name: 'Andorra', code: 'AD', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ad.svg' },
  { name: 'Angola', code: 'AO', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ao.svg' },
  { name: 'Antigua and Barbuda', code: 'AG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ag.svg' },
  { name: 'Argentina', code: 'AR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ar.svg' },
  { name: 'Armenia', code: 'AM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/am.svg' },
  { name: 'Australia', code: 'AU', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/au.svg' },
  { name: 'Austria', code: 'AT', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/at.svg' },
  { name: 'Azerbaijan', code: 'AZ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/az.svg' },

  // B
  { name: 'Bahamas', code: 'BS', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bs.svg' },
  { name: 'Bahrain', code: 'BH', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bh.svg' },
  { name: 'Bangladesh', code: 'BD', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bd.svg' },
  { name: 'Barbados', code: 'BB', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bb.svg' },
  { name: 'Belarus', code: 'BY', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/by.svg' },
  { name: 'Belgium', code: 'BE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/be.svg' },
  { name: 'Belize', code: 'BZ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bz.svg' },
  { name: 'Benin', code: 'BJ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bj.svg' },
  { name: 'Bhutan', code: 'BT', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bt.svg' },
  { name: 'Bolivia', code: 'BO', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bo.svg' },
  { name: 'Bosnia and Herzegovina', code: 'BA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ba.svg' },
  { name: 'Botswana', code: 'BW', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bw.svg' },
  { name: 'Brazil', code: 'BR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/br.svg' },
  { name: 'Brunei', code: 'BN', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bn.svg' },
  { name: 'Bulgaria', code: 'BG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bg.svg' },
  { name: 'Burkina Faso', code: 'BF', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bf.svg' },
  { name: 'Burundi', code: 'BI', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/bi.svg' },

  // C
  { name: 'Cambodia', code: 'KH', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/kh.svg' },
  { name: 'Cameroon', code: 'CM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cm.svg' },
  { name: 'Canada', code: 'CA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ca.svg' },
  { name: 'Cape Verde', code: 'CV', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cv.svg' },
  { name: 'Central African Republic', code: 'CF', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cf.svg' },
  { name: 'Chad', code: 'TD', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/td.svg' },
  { name: 'Chile', code: 'CL', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cl.svg' },
  { name: 'China', code: 'CN', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cn.svg' },
  { name: 'Colombia', code: 'CO', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/co.svg' },
  { name: 'Comoros', code: 'KM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/km.svg' },
  { name: 'Congo', code: 'CG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cg.svg' },
  { name: 'Congo, Democratic Republic', code: 'CD', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cd.svg', aliases: ['Democratic Republic of Congo', 'DRC'] },
  { name: 'Costa Rica', code: 'CR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cr.svg' },
  { name: 'Croatia', code: 'HR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/hr.svg' },
  { name: 'Cuba', code: 'CU', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cu.svg' },
  { name: 'Cyprus', code: 'CY', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cy.svg' },
  { name: 'Czech Republic', code: 'CZ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/cz.svg', aliases: ['Czechia'] },

  // D
  { name: 'Denmark', code: 'DK', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/dk.svg' },
  { name: 'Djibouti', code: 'DJ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/dj.svg' },
  { name: 'Dominica', code: 'DM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/dm.svg' },
  { name: 'Dominican Republic', code: 'DO', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/do.svg' },

  // E
  { name: 'Ecuador', code: 'EC', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ec.svg' },
  { name: 'Egypt', code: 'EG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/eg.svg' },
  { name: 'El Salvador', code: 'SV', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sv.svg' },
  { name: 'Equatorial Guinea', code: 'GQ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/gq.svg' },
  { name: 'Eritrea', code: 'ER', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/er.svg' },
  { name: 'Estonia', code: 'EE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ee.svg' },
  { name: 'Eswatini', code: 'SZ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sz.svg', aliases: ['Swaziland'] },
  { name: 'Ethiopia', code: 'ET', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/et.svg' },
  { name: 'European Union', code: 'EU', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/eu.svg', aliases: ['EU'] },

  // F
  { name: 'Fiji', code: 'FJ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/fj.svg' },
  { name: 'Finland', code: 'FI', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/fi.svg' },
  { name: 'France', code: 'FR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/fr.svg' },

  // G
  { name: 'Gabon', code: 'GA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ga.svg' },
  { name: 'Gambia', code: 'GM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/gm.svg' },
  { name: 'Georgia', code: 'GE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ge.svg' },
  { name: 'Germany', code: 'DE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/de.svg' },
  { name: 'Ghana', code: 'GH', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/gh.svg' },
  { name: 'Greece', code: 'GR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/gr.svg' },
  { name: 'Grenada', code: 'GD', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/gd.svg' },
  { name: 'Guatemala', code: 'GT', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/gt.svg' },
  { name: 'Guinea', code: 'GN', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/gn.svg' },
  { name: 'Guinea-Bissau', code: 'GW', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/gw.svg' },
  { name: 'Guyana', code: 'GY', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/gy.svg' },

  // H
  { name: 'Haiti', code: 'HT', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ht.svg' },
  { name: 'Honduras', code: 'HN', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/hn.svg' },
  { name: 'Hong Kong', code: 'HK', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/hk.svg' },
  { name: 'Hungary', code: 'HU', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/hu.svg' },

  // I
  { name: 'Iceland', code: 'IS', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/is.svg' },
  { name: 'India', code: 'IN', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/in.svg' },
  { name: 'Indonesia', code: 'ID', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/id.svg' },
  { name: 'Iran', code: 'IR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ir.svg' },
  { name: 'Iraq', code: 'IQ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/iq.svg' },
  { name: 'Ireland', code: 'IE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ie.svg' },
  { name: 'Israel', code: 'IL', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/il.svg' },
  { name: 'Italy', code: 'IT', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/it.svg' },
  { name: 'Ivory Coast', code: 'CI', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ci.svg', aliases: ['Côte d\'Ivoire'] },

  // J
  { name: 'Jamaica', code: 'JM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/jm.svg' },
  { name: 'Japan', code: 'JP', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/jp.svg' },
  { name: 'Jordan', code: 'JO', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/jo.svg' },

  // K
  { name: 'Kazakhstan', code: 'KZ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/kz.svg' },
  { name: 'Kenya', code: 'KE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ke.svg' },
  { name: 'Kiribati', code: 'KI', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ki.svg' },
  { name: 'North Korea', code: 'KP', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/kp.svg' },
  { name: 'South Korea', code: 'KR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/kr.svg', aliases: ['Korea'] },
  { name: 'Kuwait', code: 'KW', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/kw.svg' },
  { name: 'Kyrgyzstan', code: 'KG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/kg.svg' },

  // L
  { name: 'Laos', code: 'LA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/la.svg' },
  { name: 'Latvia', code: 'LV', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/lv.svg' },
  { name: 'Lebanon', code: 'LB', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/lb.svg' },
  { name: 'Lesotho', code: 'LS', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ls.svg' },
  { name: 'Liberia', code: 'LR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/lr.svg' },
  { name: 'Libya', code: 'LY', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ly.svg' },
  { name: 'Liechtenstein', code: 'LI', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/li.svg' },
  { name: 'Lithuania', code: 'LT', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/lt.svg' },
  { name: 'Luxembourg', code: 'LU', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/lu.svg' },

  // M
  { name: 'Madagascar', code: 'MG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mg.svg' },
  { name: 'Malawi', code: 'MW', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mw.svg' },
  { name: 'Malaysia', code: 'MY', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/my.svg' },
  { name: 'Maldives', code: 'MV', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mv.svg' },
  { name: 'Mali', code: 'ML', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ml.svg' },
  { name: 'Malta', code: 'MT', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mt.svg' },
  { name: 'Marshall Islands', code: 'MH', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mh.svg' },
  { name: 'Mauritania', code: 'MR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mr.svg' },
  { name: 'Mauritius', code: 'MU', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mu.svg' },
  { name: 'Mexico', code: 'MX', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mx.svg' },
  { name: 'Micronesia', code: 'FM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/fm.svg' },
  { name: 'Moldova', code: 'MD', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/md.svg' },
  { name: 'Monaco', code: 'MC', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mc.svg' },
  { name: 'Mongolia', code: 'MN', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mn.svg' },
  { name: 'Montenegro', code: 'ME', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/me.svg' },
  { name: 'Morocco', code: 'MA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ma.svg' },
  { name: 'Mozambique', code: 'MZ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mz.svg' },
  { name: 'Myanmar', code: 'MM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mm.svg' },

  // N
  { name: 'Namibia', code: 'NA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/na.svg' },
  { name: 'Nauru', code: 'NR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/nr.svg' },
  { name: 'Nepal', code: 'NP', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/np.svg' },
  { name: 'Netherlands', code: 'NL', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/nl.svg', aliases: ['Holland'] },
  { name: 'New Zealand', code: 'NZ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/nz.svg' },
  { name: 'Nicaragua', code: 'NI', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ni.svg' },
  { name: 'Niger', code: 'NE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ne.svg' },
  { name: 'Nigeria', code: 'NG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ng.svg' },
  { name: 'North Macedonia', code: 'MK', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/mk.svg', aliases: ['Macedonia'] },
  { name: 'Norway', code: 'NO', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/no.svg' },

  // O
  { name: 'Oman', code: 'OM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/om.svg' },

  // P
  { name: 'Pakistan', code: 'PK', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/pk.svg' },
  { name: 'Palau', code: 'PW', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/pw.svg' },
  { name: 'Palestine', code: 'PS', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ps.svg' },
  { name: 'Panama', code: 'PA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/pa.svg' },
  { name: 'Papua New Guinea', code: 'PG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/pg.svg' },
  { name: 'Paraguay', code: 'PY', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/py.svg' },
  { name: 'Peru', code: 'PE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/pe.svg' },
  { name: 'Philippines', code: 'PH', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ph.svg' },
  { name: 'Poland', code: 'PL', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/pl.svg' },
  { name: 'Portugal', code: 'PT', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/pt.svg' },

  // Q
  { name: 'Qatar', code: 'QA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/qa.svg' },

  // R
  { name: 'Romania', code: 'RO', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ro.svg' },
  { name: 'Russia', code: 'RU', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ru.svg' },
  { name: 'Rwanda', code: 'RW', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/rw.svg' },

  // S
  { name: 'Saint Kitts and Nevis', code: 'KN', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/kn.svg' },
  { name: 'Saint Lucia', code: 'LC', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/lc.svg' },
  { name: 'Saint Vincent and the Grenadines', code: 'VC', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/vc.svg' },
  { name: 'Samoa', code: 'WS', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ws.svg' },
  { name: 'San Marino', code: 'SM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sm.svg' },
  { name: 'Sao Tome and Principe', code: 'ST', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/st.svg' },
  { name: 'Saudi Arabia', code: 'SA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sa.svg' },
  { name: 'Senegal', code: 'SN', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sn.svg' },
  { name: 'Serbia', code: 'RS', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/rs.svg' },
  { name: 'Seychelles', code: 'SC', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sc.svg' },
  { name: 'Sierra Leone', code: 'SL', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sl.svg' },
  { name: 'Singapore', code: 'SG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sg.svg' },
  { name: 'Slovakia', code: 'SK', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sk.svg' },
  { name: 'Slovenia', code: 'SI', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/si.svg' },
  { name: 'Solomon Islands', code: 'SB', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sb.svg' },
  { name: 'Somalia', code: 'SO', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/so.svg' },
  { name: 'South Africa', code: 'ZA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/za.svg' },
  { name: 'South Sudan', code: 'SS', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ss.svg' },
  { name: 'Spain', code: 'ES', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/es.svg' },
  { name: 'Sri Lanka', code: 'LK', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/lk.svg' },
  { name: 'Sudan', code: 'SD', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sd.svg' },
  { name: 'Suriname', code: 'SR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sr.svg' },
  { name: 'Sweden', code: 'SE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/se.svg' },
  { name: 'Switzerland', code: 'CH', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ch.svg' },
  { name: 'Syria', code: 'SY', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/sy.svg' },

  // T
  { name: 'Taiwan', code: 'TW', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/tw.svg' },
  { name: 'Tajikistan', code: 'TJ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/tj.svg' },
  { name: 'Tanzania', code: 'TZ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/tz.svg' },
  { name: 'Thailand', code: 'TH', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/th.svg' },
  { name: 'Timor-Leste', code: 'TL', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/tl.svg', aliases: ['East Timor'] },
  { name: 'Togo', code: 'TG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/tg.svg' },
  { name: 'Tonga', code: 'TO', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/to.svg' },
  { name: 'Trinidad and Tobago', code: 'TT', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/tt.svg' },
  { name: 'Tunisia', code: 'TN', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/tn.svg' },
  { name: 'Turkey', code: 'TR', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/tr.svg' },
  { name: 'Turkmenistan', code: 'TM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/tm.svg' },
  { name: 'Tuvalu', code: 'TV', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/tv.svg' },

  // U
  { name: 'Uganda', code: 'UG', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ug.svg' },
  { name: 'Ukraine', code: 'UA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ua.svg' },
  { name: 'United Arab Emirates', code: 'AE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ae.svg', aliases: ['UAE', 'Emirates'] },
  { name: 'United Kingdom', code: 'GB', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/gb.svg', aliases: ['UK', 'Britain', 'Great Britain', 'England'] },
  { name: 'United States', code: 'US', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/us.svg', aliases: ['USA', 'United States of America', 'America'] },
  { name: 'Uruguay', code: 'UY', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/uy.svg' },
  { name: 'Uzbekistan', code: 'UZ', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/uz.svg' },

  // V
  { name: 'Vanuatu', code: 'VU', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/vu.svg' },
  { name: 'Vatican City', code: 'VA', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/va.svg' },
  { name: 'Venezuela', code: 'VE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ve.svg' },
  { name: 'Vietnam', code: 'VN', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/vn.svg' },

  // Y
  { name: 'Yemen', code: 'YE', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/ye.svg' },

  // Z
  { name: 'Zambia', code: 'ZM', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/zm.svg' },
  { name: 'Zimbabwe', code: 'ZW', flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/zw.svg' }
]

// Create a combined mapping that includes worldwide
export const ALL_COUNTRY_MAPPINGS = [WORLDWIDE_MAPPING, ...COUNTRY_MAPPINGS]

export function findCountryMapping(countryName: string): CountryMapping | null {
  if (!countryName || typeof countryName !== 'string') {
    return null
  }

  const normalizedName = countryName.trim().toLowerCase()
  
  // Check for worldwide first
  if (WORLDWIDE_MAPPING.aliases?.some(alias => alias.toLowerCase() === normalizedName) || 
      normalizedName === WORLDWIDE_MAPPING.name.toLowerCase()) {
    return WORLDWIDE_MAPPING
  }

  // Find matching country
  return COUNTRY_MAPPINGS.find(country => {
    // Check main name
    if (country.name.toLowerCase() === normalizedName) {
      return true
    }
    
    // Check code (for ISO codes)
    if (country.code.toLowerCase() === normalizedName) {
      return true
    }
    
    // Check aliases
    if (country.aliases?.some(alias => alias.toLowerCase() === normalizedName)) {
      return true
    }
    
    return false
  }) || null
}

export function getFlagUrl(countryName: string): string {
  const mapping = findCountryMapping(countryName)
  if (mapping) {
    return mapping.flagUrl
  }
  
  // Fallback: generate URL from first 2 characters
  const code = countryName.substring(0, 2).toLowerCase()
  return 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/' + code + '.svg'
}

export function getCountryCode(countryName: string): string {
  const mapping = findCountryMapping(countryName)
  if (mapping) {
    return mapping.code
  }
  
  // Fallback: use first 2 characters
  return countryName.substring(0, 2).toUpperCase()
}

export function isWorldwide(countryName: string): boolean {
  if (!countryName || typeof countryName !== 'string') {
    return false
  }
  
  const normalizedName = countryName.trim().toLowerCase()
  return WORLDWIDE_MAPPING.aliases?.some(alias => alias.toLowerCase() === normalizedName) || 
         normalizedName === WORLDWIDE_MAPPING.name.toLowerCase()
}
