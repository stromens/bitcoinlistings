"""Title rules for tools/browse_tree.py (first match wins). Zero AI: plain multilingual regexes.
Each rule: (node key, regex, options). Options: neg=regex that vetoes, nodes=prodcat prefixes the product
must already have (e.g. ('electronics',)), deny=prodcat prefixes that veto."""
import re

ACC = (r'case|cases|cover|covers|hülle|hulle|huelle|etui|hoesje|funda|capa|custodia|futerał|etui|obal|maska|torbica|'
       r'screen\s*protector|protector|panzerglas|schutzglas|schutzfolie|tempered\s*glass|displayschutz|beschermglas|folija|zaštitno\s+staklo|'
       r'charger|charging|ladegerät|oplader|chargeur|cargador|caricatore|ładowarka|punjač|nabíječka|'
       r'cable|kabel|câble|cavo|cabo|adapter|adaptor|adaptateur|adattatore|'
       r'holder|halterung|houder|support|soporte|uchwyt|držač|mount|stand|ständer|strap|band|armband|bumper|skin|sleeve|pouch|dock|stylus|pen\b|keyboard\s+case|'
       r'power\s*bank|powerbank|replacement|ersatz|spare|reserve')
ACCX = re.compile(r'\b(' + ACC + r')', re.I)
PHONE = r'iphone|galaxy\s*(s|a|z|note|m)\s*\d*|pixel\s*\d|xiaomi|redmi|oneplus|huawei|motorola|moto\s*g|nokia|smartphone|mobiltelefon|handy|telefon|mobile\s+phone|cell\s*phone|téléphone|teléfono|telefono|telemóvel|celular|mobitel|mobil'
TABLET = r'ipad|tablet|surfplatta|tab\s*s\d|galaxy\s+tab'
LAPTOP = r'laptop|notebook|macbook|bärbar|portátil|portatile|ordinateur\s+portable|chromebook|ultrabook|thinkpad|elitebook|probook|latitude|vivobook|zenbook|ideapad|thinkbook|inspiron|pavilion|xps\s*\d|aspire|swift\s*\d|surface\s+(laptop|pro)'

R = []
def rule(node, pat, **kw):
    R.append((node, re.compile(pat, re.I), {k: (re.compile(v, re.I) if k == 'neg' else v) for k, v in kw.items()}))

# ---- explicit non-device items first (gift cards, merch, books about things) are left to node fallback
# LEGO before anything (sets mention Star Wars, Technic, City ...)
rule('toys/lego', r'\blego\b', neg=r'\b(compatible|kompatibel|like\s+lego|lego-?style|playstation|ps[45]|xbox|nintendo|switch|steam|video\s*game|book|buch|t-?shirt|mug|tasse)\b')

# ---- Gaming
rule('tech/gaming/consoles', r'\b(playstation\s*5|ps5|ps4|playstation\s*4|xbox\s+series\s*[xs]|xbox\s+one|nintendo\s+switch(\s*2|\s+oled|\s+lite)?|steam\s+deck|rog\s+ally|legion\s+go|ps\s*portal|playstation\s+portal)\b.{0,60}\b(console|konsole|konsola|konzola|konsol|spelkonsol|bundle|digital\s+edition|disc\s+edition|pro\s*\d|slim|\d+\s*(gb|tb))\b',
     neg=r'\b(game|spiel|igra|jeu|juego|case|hülle|controller|skin|stand|charging|cooling|fan|stickers?|cover|bag|tasche|for\s+ps|für|za\s+|pour|wheel|pedals?|cd|vinyl)\b')
rule('tech/gaming/consoles', r'^\s*(sony\s+)?(playstation\s*[45]|ps[45])(\s+(pro|slim|digital|console))*\s*(\d+\s*(gb|tb))?\s*$|^\s*(nintendo\s+)?switch\s*(2|oled|lite)\s*$|^\s*steam\s+deck|^\s*(konsola|konzola|console|spelkonsol)\b')
rule('tech/gaming/controllers', r'\b(dualsense|dualshock|joy-?cons?|pro\s+controller|game\s*pad|gamepad|controller|kontroler|ovladač|handkontroll|manette|mando|racing\s+wheel|driving\s+force|force\s+feedback\s+wheel|wheel\s+(and|&|\+)\s+pedals?)\b.{0,80}|\b(ps5|ps4|xbox|switch|playstation|nintendo)\b.{0,60}\b(' + ACC + r'|headset|charging\s+station|ladestation|skin|grip)\b',
     neg=r'\b(midi|dj|led|light|lighting|solar|charge\s+controller|motor|temperature|fan\s+controller|raid|usb\s+controller|irrigation|pump|mppt|pwm|racechip|throttle|gas|odaziv|gaspedal|pedalbox|dmx|stage|garage|door|alarm|thermostat|sprinkler|network|poe|ethernet|gigabit|geyser|fans?|inline|grow|production|keyboard|fader|keys|robot|light\s+switch|wall\s+switch|dock|bed|guitar|foot|expression|19\s*inch|port|patch|rack|storage|pci|sas|conference|discussion|thermal|dimming|ptz|dji|mavic|drone|mixer|traktor|dimmer|hvac|monitor|zigbee|scene|humidity|vpd|ip\s+remote|grid|beat\w*|headset|figure|hasbro|black\s+series|brc)\b')
rule('tech/gaming/video-games', r'\b(ps5|ps4|playstation\s*[45]|xbox\s+(series|one)|nintendo\s+switch|switch\s*2|wii\s*u?|3ds|nintendo\s+ds|gamecube|n64|snes|sega|steam\s+key|pc\s+game|pc\s+dvd)\b',
     neg=r'\b(t-?shirt|hoodie|poster|figure|figur|book|mug|plush|vinyl|soundtrack|lego)\b')
rule('tech/gaming/gaming-gear', r'\b(vr\s+headset|virtual\s+reality|psvr|meta\s+quest|oculus(\s+quest)?|pimax|valve\s+index|apple\s+vision\s+pro|vr\s+brille|casque\s+vr)\b|\b(gaming|gamer)\b.{0,40}\b(chair|stol|stuhl|stolica|stoel|desk|headset|slušalice|słuchawki|mouse|mus|maus|miš|mysz|keyboard|tastatur|tangentbord|tipkovnica|klawiatura|mat|podloga|monitor|skärm)\b|\b(gaming\s*(chair|headset|mouse|keyboard)|gamingstol|gamingheadset)\b', neg=r'\b(wargam\w*|kraken|tabletop|card\s+gaming|playmat|play\s+mat|dice|miniatures?)\b')

# ---- Phones / tablets / wearables (accessories before devices)
rule('tech/phones/phone-accessories', r'\b(' + ACC + r')\b.{0,60}\b(' + PHONE + r')\b|\b(' + PHONE + r')\b.{0,60}\b(' + ACC + r')\b|\bmagsafe\b|\bschutzfolie\b|\bpower\s*bank\b|\bpowerbank\b',
     neg=r'\b(bike|fahrrad|bicycle|car\s+seat|auto(?!mat))\b', deny=('food', 'beauty', 'fashion/clothing', 'books', 'art'))
rule('tech/tablets/tablet-accessories', r'\b(' + ACC + r'|keyboard|tastatur|pencil)\b.{0,60}\b(' + TABLET + r')\b|\b(' + TABLET + r')\b.{0,60}\b(' + ACC + r')\b', deny=('food', 'beauty'))
rule('tech/tablets/ereaders', r'\b(kindle|kobo|e-?reader|ebook\s*reader|pocketbook|tolino|remarkable\s+(paper|pro|2|marker|folio))\b', neg=r'\b(' + ACC + r'|amplifier|headphone|earphones?|dac\b|amp\b|desktop|speaker)\b')
rule('tech/phones/smartwatches', r'\b(apple\s+watch|galaxy\s+watch|smartwatch|smart\s+watch|pametni\s+sat|smartklocka|fitness\s*tracker|aktivitätstracker|garmin\s+(fenix|forerunner|venu|vivoactive|instinct|epix)|fitbit|amazfit|whoop|oura\s+ring|smart\s*band|mi\s+band)\b',
     neg=r'\b(' + ACC + r'|armband|bracelet|remienok|pasek)\b')
rule('tech/tablets/tablets', r'\b(ipad(\s+(pro|air|mini))?|galaxy\s+tab|tablet|tableta|tablette|surfplatta|tab\s+[sam]\d+|lenovo\s+tab|xiaomi\s+pad|redmi\s+pad|matepad|fire\s+hd)\b',
     neg=r'\b(' + ACC + r'|graphics\s+tablet|drawing|wacom|pill|tabletki|tabletten|tablete|dishwasher|zmywark|vaatwas|cleaning|bijoux|chewable|effervescent|tabletas|comprim|purification|calcium|vitamin|supplement|color\s+panel|davinci|resolve|/ipad|mac\s*/\s*ipad|for\s+(ipad|tablet)|water\s+tablet)\b', deny=('health', 'food', 'beauty', 'home/cleaning', 'home'))
rule('tech/phones/smartphones', r'\b(iphone\s*(se|\d{1,2})(\s+(pro|plus|max|mini|e))*|samsung\s+galaxy\s+(s|a|z|m|note)\s*\d+|galaxy\s+(s\d{2}|z\s*(fold|flip)\s*\d*|a\d{2})|google\s+pixel\s*\d+|pixel\s*\d+\s*(pro|a)?|xiaomi\s+\d+|redmi\s+(note\s+)?\d+|poco\s+[xfm]\d|oneplus\s*\d+|nothing\s+phone|fairphone|smartphone|mobiltelefon|mobitel|telefon\s+komórkowy|mobilní\s+telefon|mobile\s+phone|cell\s*phone|teléfono\s+móvil|téléphone\s+portable)\b',
     neg=r'\b(' + ACC + r'|watch|buds|book|toy|ornament|replica|dummy|lcd|display\s+replacement|battery|akku|baterija|parts?|backcover|back\s+glass|flex|presa|heat\s+press|futrol\w*|sportcase)\b', deny=('food', 'beauty', 'books', 'art', 'toys'))

rule('tech/computers/storage', r'\b(phone\s+drive|usb\s+drive|flash\s+drive|sandisk\s+.{0,40}drive|cruzer|usb[- ]?stick)\b',
     neg=r'\b(dvd|bluray|external\s+dvd)\b')
# networking brand words (Aruba, Cisco Catalyst, SFP) only count together with a networking product-type signal; bare 'juniper' dropped (2026-12-04)
_NETSIG = r'router|switch|switches|ethernet|rj-?45|access\s+point|network\w*|netzwerk|poe\+{0,2}|transceivers?|patch\s*(panel|cable|kabel|cord)|modem|wi-?fi|wlan|lan|gigabit|\d*gbe|firewall|gateway|direct\s+attach|dac\b|qsfp\w*|cisco|hpe|mikrotik|ubiquiti|unifi|netgear|kytkin|katkaisin|\d*g\s*base|base-?t\b|optical\s+modules?|(lr|sr|er|zr)\s*/\s*lc|fiber\s+modules?|gbic|xfp'
_NETBRAND = r'(?:hpe\s+)?aruba(?!\s+(beach|beat|island))|cisco\s+catalyst|catalyst\s+\d{4}|sfp\+?\d*'
rule('tech/computers/networking', r'\b(' + _NETBRAND + r')\b(?=.*\b(' + _NETSIG + r')\b)|\b(' + _NETSIG + r')\b(?=.*\b(' + _NETBRAND + r')\b)|\baruba\s+\d{4}[a-z]?\b|\bcisco\s+catalyst\b|\bsfp\+?(?![a-z])|\b(poe\s+(switch|support|\d)|mikrotik|watchguard|firebox\s+[tm]\d+|hpe\s+foundcare|foundcare)\b',
     neg=r'\b(rifle\s*scopes?|riflescopes?|scopes?|reticle|moa|mrad|vortex|athlon|trijicon|sightmark|primary\s+arms|lpvo|filter\s+paper|printers?|drucker|laserjet|lexmark|smeg|pećnic\w*|oven|backofen|ugradben\w*|giorno|notte|crema|spf\s*\d+|schlüssel|schlösser|port\s+locks?|lock)\b')

# ---- Computers
# Laptops (2026-12-04): brand+model lines, or a generic "laptop/notebook" word plus a computer signal.
# Bare aspire / pavilion / latitude / swift / xps are false friends (IEMs, gazebos, tyres, slings, EOTech sights).
_LAP_SIG = r'(?:\d{2}(?:[.,]\d)?\s*[-–]?\s*(?:"|″|inch(?:es)?|zoll|tum|pollici|pouces)|core\s*(?:i[3579]|ultra|[3579]\b)|ryzen|intel\s+(?:core|ultra|celeron|pentium)|amd\s+(?:ryzen|a[4689]\b|athlon)|apple\s*m[1-9]|\bm[1-9]\s*(?:pro|max|ultra)?\s*/|snapdragon|ddr[45]|lpddr|\d+\s*gb\s*(?:ssd|hdd|ram|lpddr|ddr)|\d+\s*tb\s*(?:ssd|hdd|nvme)|nvme|win(?:dows)?\s*1[01]|macos|mac\s*os|linux|ubuntu|freedos|chromeos|chromebook)'
_LAP_NEG = r'\b(' + ACC + r'|bag|tasche|\btas\b|torba|documententas|rucksack|backpack|sleeve|pouzdro|housse|obal|etui|funda|hülle|hulle|case|briefcase|topload|battery|akku|baterija|bateria|keyboard\s+for|screen\s+for|lcd|hinge|fan|cooler|cooling\s+pad|desk|table|stol\s+za|stoli[cć]|stojan|lapdesk|pult|lectern|lock|privacy|filter|sling|holster|spiral|ruled|lined|quad\s+ruled|sketchbook|notepad|journal|cahier|cuaderno|notitieboek|anteckningsbok|bilježnic|sveska|zvezek|quaderno|a4\s+notebook|a5\s+notebook|spiral\s+notebook|sheets?|care\s+protection|apple\s*care|warranty|premium\s+care|\blader\b|emf|heat\s+shield|radiation|tyre|tire|reifen|iem\b|earphones?|in-ear|weapon\s+sight|holographic|for\s+macbook|für\s+macbook|za\s+macbook|pcie\s+to\s+macbook|rpg|record\s+notebook|pocket\s+notebook\s+series|cloud\s+access|scan\s+cloud|legion\s+y\d+|for\s+.{0,24}\bmacbook\b|\b(?:usb\s+)?hubs?\b|\bdocks?(?:ing)?\b|\bdongle\b|\b(?:case|hülle|hulle|cover|shell|feather)\b)\b'
# Known laptop model lines (the word itself is the product type)
rule('tech/computers/laptops', r'\b(macbook(\s*(pro|air|neo))?|thinkpad|thinkbook|elitebook|probook|omnibook|chromebook|ultrabook|vivobook|zenbook|ideapad|inspiron|hp\s+spectre|surface\s+(laptop|pro|book)|travelmate|satellite\s+pro|expertbook|matebook|lg\s+gram|framework\s+laptop|clevo|tongfang|(dell|hp|acer|asus|lenovo)\s+(latitude|pavilion|aspire|swift|xps|yoga|legion|vostro|precision)|dell\s+xps|hp\s+pavilion|acer\s+aspire|acer\s+swift)\b',
     neg=_LAP_NEG, deny=('food', 'beauty', 'fashion', 'books', 'office', 'auto', 'sports', 'toys', 'art'))
# Generic "laptop/notebook" only with a computer signal (CPU, RAM/storage, screen size, OS)
rule('tech/computers/laptops', r'\b(laptop|notebook|bärbar|portátil|portatile|ordinateur\s+portable|prijenosn[io]\s+računal\w*|prenosni\s+računalnik)\b(?=.*(?:' + _LAP_SIG + r'))|(?:' + _LAP_SIG + r')(?=.*\b(laptop|notebook|bärbar|portátil|portatile)\b)',
     neg=_LAP_NEG, deny=('food', 'beauty', 'fashion', 'books', 'office', 'auto', 'sports', 'toys', 'art'))

rule('tech/computers/monitors', r'\b(monitor|bildschirm|skärm|écran|pantalla|beeldscherm|monitorius)\b.{0,40}\b(\d{2}(\.\d)?\s*("|″|inch|zoll|tum|cm)|hz|4k|qhd|fhd|uhd|ips|oled|curved)\b|\b(\d{2}(\.\d)?\s*("|″|inch|zoll)).{0,40}\b(monitor|display)\b|\b(gaming|curved|led|lcd|ips|oled|office)\s+monitor\b',
     neg=r'\b(arm|mount|stand|halterung|nosač|baby|heart|blood|pressure|tyre|tire|studio\s+monitor|monitor\s+speaker|in-ear|zvučnik|speaker|lautsprecher|cable|kabel)\b')
rule('tech/computers/desktops', r'\b(desktop\s+pc|gaming\s+pc|stolní\s+počítač|stacionarni|komputer\s+stacjonarny|all-?in-?one\s+pc|mini\s+pc|tower\s+pc|imac|mac\s+mini|mac\s+studio|nuc\d*|pc\s+(gamer|gaming|business|office)|igralni\s+računalnik)\b|(?<!gun\s)(?<!coffee\s)(?<!ecg\s)(?<!barista\s)\bworkstation\b|\bračunalo\b', neg=r'\b(' + ACC + r'|case\s+fan|desk|chair|abakus|abacus|little\s+dutch|ecg|elektrokardi|contec|gun\s+workstation|real\s+avid|bore-?max|barista|kaffebox|coffee\s+workstation|wooden\s+brush|toy)\b')
rule('tech/computers/components', r'\b(geforce|radeon|rtx\s*\d{4}|gtx\s*\d{3,4}|rx\s*\d{4}|graphics\s+card|grafikkort|grafikkarte|grafička|karta\s+graficzna|motherboard|mainboard|matična|płyta\s+główna|moederbord|ryzen\s*\d|core\s+i[3579]|intel\s+core|xeon|threadripper|cpu\s+cooler|aio\s+cooler|liquid\s+cooler|psu|power\s+supply|napajanje|zasilacz|netzteil|pc\s+case|computer\s+case|chassis|kućište|obudowa|gehäuse|thermal\s+paste|case\s+fan|ddr[345]|so-?dimm|dimm)\b',
     neg=r'\b(laptop|notebook|desktop\s+pc|gaming\s+pc|ups)\b')
rule('tech/computers/storage', r'\b(ssd|hdd|nvme|m\.2|hard\s*(disk|drive)|festplatte|tvrdi\s+disk|dysk|usb\s*(flash|stick|drive)|pendrive|memory\s+card|micro\s*sd|sd\s*card|speicherkarte|nas|external\s+drive)\b', neg=r'\b(case|enclosure|dock|reader|laptop|notebook|desktop|pc\b|console|camera)\b')
_CATCTX = r'cable|cables|kabel|k[aá]bl\w*|patch|rj-?45|ethernet|u/?ftp|f/?utp|s/?ftp|utp|ftp|network\w*|netzwerk|lan|connector|plug|boot|panel|module|keystone|coupler|cord|lead|gigabit'
rule('tech/computers/networking', r'\b(router|wi-?fi\s*(mesh|extender|repeater|adapter)|mesh\s+(wi-?fi|system)|access\s+point|switch\s+\d+\s*-?port|\d+-?port\s+switch|network\s+switch|lan\s+(kabel|cable)|patch\s*(kabel|cable|panel)|modem|ubiquiti|unifi|mikrotik|tp-?link|netgear|poe\s+injector)\b'
     r'|\bethernet\b'
     r'|\bwi-?fi\s*[67]\b(?!.*\b(robots?|quadruped|unitree|apple\s*tv|tv\s*box|smart\s*tv)\b)'
     r'|\bcat\s*[5678]e?[a-z]?\b(?=.*\b(' + _CATCTX + r')\b)|\b(' + _CATCTX + r')\b(?=.*\bcat\s*[5678]e?[a-z]?\b)'
     r'|\bfirewall\b',
     neg=r'\b((cnc|edge|plunge|trim|router)\s+router|routers?\s+(table|bits?|template|jig|base|lift|guide|sled|fence)|(trim|wood|palm|plunge|cnc)\s*router|router\s+bits?|wood\w*|holz\w*|frez\w*|audio\s+(matrix|router)|matrix\s+router|video\s*router|sdi\s+router|cable\s+router|production\s+switcher|apple\s*tv|tv\s*box|robots?|robotic|quadruped|unitree|(car|auto)\s+firewall|firewall\s+(repair|plate)|repair\s+plate|bakkie|hdmi|energy\s+meter|power\s+meter|stromz[aä]hler|electricity\s+meter)\b')
rule('tech/computers/printers', r'\b(printer|drucker|skrivare|imprimante|impresora|stampante|pisač|drukarka|tiskárna|toner|ink\s+cartridge|druckerpatrone|tintenpatrone|bläckpatron|cartucho|3d\s+printer|filament|scanner)\b', neg=r'\b(tattoo|pen|calligraphy|stamp)\b')
rule('tech/computers/peripherals', r'\b(keyboard|tastatur|tangentbord|clavier|teclado|tastiera|tipkovnica|klawiatura|klávesnice|mouse|maus|miš|mysz|myš|souris|ratón|mus\b|webcam|web\s+kamera|mousepad|musmatta|mouse\s*pad|trackpad|trackball)\b',
     neg=r'\b(piano|midi|synth|musical|mouse\s+trap|mausefalle|mickey|minnie|plush|toy|costume|tablet\s+case|ipad|cat\b|kat\b)\b', deny=('toys', 'pets', 'food'))
_PCAACC = r'cables?|k[aá]bl\w*|kabel|câble|cableado|cord|adapter|adaptér|adaptor|hub|splitter|switch|extender|coupler|converter|repeater|lead|male|female|connector'
rule('tech/computers/computer-accessories', r'\b(usb-?c?\s*(hub|dock|adapter|kabel|cable)|docking\s+station|kvm|laptop\s+(bag|sleeve|stand|charger)|notebook\s+(bag|charger)|uninterruptible|cooling\s+pad|card\s+reader)\b'
     r'|\bups\b'
     r'|\b(hdmi|displayport)\b(?=.*\b(' + _PCAACC + r')\b)|\b(' + _PCAACC + r')\b(?=.*\b(hdmi|displayport)\b)',
     neg=r'\b((push|pop|start|pull|warm|screw|pin|glow|hook|build|follow|level|wake|make|pick|walk|turn|grown|set|dress)[\s-]?ups|\A(?!.*\b(cables?|k[aá]bl\w*|kabel|câble|adapterkabel|cord)\b).*(cameras?|ptz|tv|television|monitor|projector|speaker|lautsprecher|eizo|receiver|soundbar)\b)')

# ---- TV & video
rule('tech/tv/tv-accessories', r'\b(tv|television|fernseher)\b.{0,40}\b(mount|wall\s*mount|bracket|halterung|nosač|uchwyt|stand|ständer|stander|tischständer|remote|fernbedienung|daljinski|antenna|antenne|cable|kabel|backlight|furniture|cabinet|möbel|unit|szafka|ormarić|stolik)\b|\b(tv\s*(mount|bracket|stand|remote|antenna)|vesa(\s+mount)?|tv-?halterung|tv-?st[aä]nder|tischst[aä]nder|tv-?möbel|szafka\s+rtv|rtv\s+szafka|tv\s+ormarić|meuble\s+tv|mueble\s+tv)\b')
rule('tech/tv/tvs', r'\b(smart\s*tv|oled\s*tv|qled|neo\s*qled|led\s*tv|uhd\s*tv|4k\s*tv|8k\s*tv|android\s*tv|google\s*tv|televizor|telewizor|fernseher|televisie|téléviseur|televisor|televisione|tv-?apparat)\b|\b(\d{2,3}\s*("|″|inch|zoll|tum|”)|\d{2,3}\s*-?\s*(inch|tommer)|(?<!\w)\d{2,3}\s+in\b(?!\s*/))\b(?!-).{0,40}\b(tv|television|oled|qled|smart|4k|uhd)\b|\b(samsung|lg|sony|philips|tcl|hisense|panasonic|sharp|xiaomi|toshiba|grundig|vivax|metz|loewe)\b.{0,20}\b(oled|qled|tv)\b|\b(qe|ue|ku|oled|xr|kd)\s?\d{2}[a-z]{1,3}\d',
     neg=r'\b(mount|bracket|halterung|stand|ständer|stander|tischständer|tischstander|vesa|headset|vr\b|pimax|lenses|controllers?|mount|halter|remote|antenna|cable|kabel|box|stick|backlight|furniture|cabinet|unit|szafka|ormarić|stolik|lamp|lampe|cover|ornament|sticker|tray|camera|kamera|monitor\b|projector|player|receiver|soundbar|toy|tv\s+series|dvd|blu-?ray|cooker|ninja|airfryer|cd/m2|displayport|\d+\s*ms|audio\s+interface|interface\s+with|\d+\s+in\s*/\s*\d+\s+out|in\s*/\s*out|subwoofer|studio\s+monitor|genelec)\b')
rule('tech/tv/projectors', r'\b(projector|projektor|beamer|projecteur|proyector|proiettore|projektori)\b', neg=r'\b(screen|leinwand|platno|mount|halterung|lamp|bulb|star\s+projector|galaxy\s+projector|night\s+light|logo|gobo|laser\s+show|ceiling\s+mount|headlight|headlamp|speaker|zvezdan\w*|stars?|kids|little\s+dutch|ceiling\s+support|nightlight|baby|sound|pa|architectural|holographic|sign|weatherproof|mounting|deckenhalterung|tripods?|stand|candle|snowflake|bracket|vinyl|vga|cable|hdmi)\b|\(\(')
rule('tech/tv/media-players', r'\b(apple\s*tv|fire\s*tv\s*stick|chromecast|roku|nvidia\s+shield|android\s*tv\s*box|tv\s*box|streaming\s+(stick|player|box)|media\s*player|blu-?ray\s+player|dvd\s+player|set-?top\s*box|dvb-?t2?|satellite\s+receiver|sat\s*receiver)\b', neg=r'\(\(|\b(soundtrack|vinyl|lp|cd)\b')

# ---- Audio
rule('tech/audio/headphones', r'\b(headphones?|earphones?|earbuds?|in-?ear|over-?ear|on-?ear|airpods(\s+(pro|max))?|galaxy\s+buds|kopfhörer|hörlurar|koptelefoon|oordopjes|casque\s+audio|écouteurs|auriculares|cuffie|slušalice|słuchawki|sluchátka|headset)\b',
     neg=r'\b(case|hülle|etui|ear\s*tips?|eartips|pads?|cushions?|stand|hanger|holder|cable|adapter|hook|amplifier|amp\b|gaming|monitor|in-?ear\s+monitor\s+cable)\b', deny=('health/medical',))
rule('tech/audio/speakers', r'\b(speaker|speakers|lautsprecher|högtalare|luidspreker|enceinte|altavoz|altoparlante|zvučnik|zvucnik|głośnik|reproduktor|soundbar|subwoofer|bluetooth\s+box|boombox|sonos|jbl\s+(flip|charge|go|clip|xtreme|boombox|partybox)|bose\s+(soundlink|home\s+speaker))\b',
     neg=r'\b(stand|mount|halterung|cable|kabel|grill\s+cloth|car\s+speaker|auto|smart\s+speaker\s+mount|phone|mic\b)\b')
rule('tech/audio/hifi', r'\b(amplifier|verstärker|förstärkare|versterker|amplificateur|amplificador|amplificatore|pojačalo|wzmacniacz|zesilovač|av\s*receiver|receiver|turntable|plattenspieler|skivspelare|gramofon|platine\s+vinyle|tocadiscos|cd\s*player|dac\b|streamer|network\s+player|hi-?fi|stereo\s+system|phono\s+preamp|preamp|tube\s+amp|integrated\s+amp)\b',
     neg=r'\b(guitar|bass\s+amp|car\b|auto|signal\s+booster|wifi|antenna|tv\b|satellite|upper|lower|rifle|bolt|ar-?15|ar-?10|savage|remington|leupold|scope|mount|round|trigger|hitch|ball|pedal)\b')
rule('tech/audio/pro-audio', r'\b(dj\s*(controller|mixer|kontroler)|mixing\s+(console|desk)|mixer\s+\d+|mischpult|mikseta|audio\s+interface|studio\s+monitor|pa\s+system|pa\s+speaker|microphone|mikrofon|micrófono|microfono|mikrofón|xlr|in-?ear\s+monitor|wireless\s+mic|condenser|dynamic\s+mic|power\s+amp(lifier)?|line\s+array|stage\s+monitor|dmx|smoke\s+machine|moving\s+head|par\s+(can|led))\b')

# ---- Cameras
rule('tech/cameras/action-cameras', r'\b(gopro\s+(hero|max)|dji\s+(osmo\s+action|action\s*\d)|insta360|action\s*cam(era)?|akcijska\s+kamera)\b', neg=r'\b(' + ACC + r'|mount|battery|akku|housing|gehäuse|filter|mic|microphone|grip|tripod|selfie)\b')
rule('tech/cameras/drones', r'\b(drone|drohne|drönare|dron|drón|dji\s+(mini|mavic|air\s*\d|avata|neo|flip|fpv|inspire|matrice|phantom)|quadcopter)\b', neg=r'\b(battery|akku|propellers?|propeller|case|bag|filter|controller\s+only|landing\s+pad|charger)\b')
rule('tech/cameras/lenses', r'\b(\d{1,3}(-\d{1,3})?\s*mm\s*f/?\s*\d|f/\d(\.\d)?\b.{0,30}\b(lens|objektiv|obiektyw)|lens\b.{0,20}\b(canon|nikon|sony|fuji|fujifilm|sigma|tamron|samyang|viltrox|leica|panasonic)|objektiv|obiektyw|objectif|objetivo|obiettivo|camera\s+lens)\b',
     neg=r'\b(cap|cover|filter|hood|cleaning|pen|adapter\s+ring|contact|glasses|brille|sunglass|spectacle|led|lamp|torch|flashlight|telescope|microscope|binocular|protector|iphone|pixel|galaxy)\b')
rule('tech/cameras/camera-accessories', r'\b(tripod|stativ|statyw|statief|trépied|trípode|gimbal|camera\s+(bag|strap|battery|cage|rig)|kamerataschen|camera\s+backpack|lens\s+(filter|cap|hood)|nd\s+filter|uv\s+filter|softbox|light\s+stand|flash\s+(speedlite|unit)|speedlite|memory\s+card\s+for\s+camera|lp-?e\d|np-?f\w*\d|en-?el\d)\b')
rule('tech/cameras/cameras', r'\b(mirrorless|systemkamera|spiegelreflex|dslr|camera\s+body|bezlusterkowiec|lustrzanka|fotoaparat|aparat\s+fotograficzny|digitalkamera|kompaktkamera|appareil\s+photo|cámara\s+(digital|réflex|sin\s+espejo)|instax|polaroid|eos\s+r\d*|eos\s+\d+d|nikon\s+(z|d)\s*\d|sony\s+(a|α)\s*\d|alpha\s+\d|fujifilm\s+x-?\w*\d|lumix|leica\s+(m|q|sl)\d|ricoh\s+gr|camcorder|videokamera)\b',
     neg=r'\b(' + ACC + r'|lens|objektiv|battery|akku|strap|bag|tasche|film\b|security|surveillance|dash\s*cam|webcam|ip\s+camera|cctv|toy|kids|trail\s+camera)\b')

# ---- Smart home / bitcoin
rule('tech/smart-home/security', r'\b(security\s+camera|surveillance|cctv|ip\s+camera|ip\s+kamera|überwachungskamera|nadzorna\s+kamera|kamera\s+(ip|monitoringu)|video\s+doorbell|ring\s+(doorbell|video)|nvr|dvr\b|alarm\s+(system|panel|central)|alarmanlage|alarmni|smoke\s+detector|rauchmelder|dash\s*cam|baby\s+monitor|trail\s+camera|wildkamera|smart\s+lock|door\s+lock\s+smart)\b')
rule('tech/smart-home/smart-devices', r'\b(smart\s+(plug|bulb|light|switch|home|hub|speaker|display|thermostat|socket)|zigbee|z-?wave|matter\s+(hub|bridge)|philips\s+hue|hue\s+(bulb|bridge|go|play|lightstrip)|amazon\s+echo|echo\s+(dot|show|pop)|google\s+(nest|home)|nest\s+(hub|mini|thermostat)|homekit|shelly|tuya|sonoff|tapo|wiz\s+(bulb|light))\b')
rule('tech/bitcoin/hardware-wallets', r'\b(ledger\s+(nano|stax|flex)|trezor|coldcard|bitbox\s*0?2?|jade\s+(plus|wallet)?|blockstream\s+jade|keystone\s+(pro|3|essential)|seedsigner|passport\s+(core|batch)|foundation\s+passport|hardware\s+wallet|cold\s+wallet|seed\s+(plate|backup|steel)|cryptosteel|billfodl|steel\s+wallet)\b')
rule('tech/bitcoin/mining', r'\b(antminer|whatsminer|avalon\s*(miner|nano|q)|bitaxe|nerdminer|nerdaxe|nerd\s*qaxe|qaxe|lucky\s*miner|asic\s+miner|bitcoin\s+miner|btc\s+miner|mining\s+rig|hashrate|s19|s21|braiins|heatbit|canaan)\b', neg=r'\b(gold\s+mining|mining\s+pan|panning|t-?shirt)\b')
rule('tech/bitcoin/nodes', r'\b(umbrel|start9|bitcoin\s+node|lightning\s+node|nodl|raspiblitz|mynode|ronindojo|dojo\s+node)\b')

# ---- Electrical / components
rule('tech/electrical/batteries', r'\b(battery|batteries|batterie|akku|akumulator|baterija|bateria|baterie|batterij|lifepo4|li-?ion|aa\b|aaa\b|18650|charger\s+for\s+batteries|ups)\b', neg=r'\b((push|pop|start|pull|warm|screw|pin|glow|hook|build|follow|level|wake|make|pick|walk|turn|grown|set|dress)[\s-]?ups|' + PHONE + r'|laptop|notebook|camera|drone|bike|e-?bike|car\s+battery|starter|auto|watch|toy)\b', nodes=('electronics', 'home/energy', 'tools'))
rule('tech/electrical/electrical', r'\b(energy\s+meters?|power\s+meters?|electricity\s+meter|kwh\s+meter|harnessflex|split\s+conduit|circuit\s+breaker|mcb|mccb|rcd|rcbo|fuse|sicherung|osigurač|bezpiecznik|contactor|kontaktor|relay|relais|relej|socket\s+outlet|steckdose|utičnica|gniazdo|light\s+switch|lichtschalter|prekidač|junction\s+box|terminal\s+block|din\s+rail|distribution\s+board|surge\s+protect|isolator|disconnector|cable\s+gland|installation\s+cable|nym|h07|kabelbinder|cable\s+ties?)\b')
rule('tech/electrical/electronic-components', r'\b(amphenol|resistor|otpornik|widerstand|capacitor|kondenzator|kondensator|transistor|tranzistor|diode|dioda|led\s+strip|ic\b|microcontroller|arduino|raspberry\s+pi|esp32|esp8266|breadboard|pcb|sensor\s+module|stepper|servo|potentiometer|connector|konektor|stecker|soldering|lemilo|lötkolben|multimeter|oscilloscope)\b')

# hobby supplies (paints, basing, terrain materials, modelling tools) -> crafts, before the board-games rule (2026-12-04)
rule('media/crafts', r'\b(vallejo|army\s+painter|scale75|colou?r\s+forge|citadel\s+(colou?r|paint)s?|ak\s+(interactive|quick\s+gen)|pro\s+acryl|paint\s+sets?|colou?r\s+set|acrylic\s+(paint|paste)|spray\s+(paint|primer|filler)|primer\s+\d+\s*ml|varnish|hobby\s+knife|plasticard|static\s+grass|grass\s+tufts?|flexplates?|paint\s+(rack|organi[sz]er))\b',
     neg=r'\b(painting|acrylic\s+panel|canvas|wall\s+art|poster|book|t-?shirt|3d\s+printer\s+filament)\b')
# airbrush tools only (not airbrush-print caps/hoodies, hair tools, makeup) (2026-12-04)
rule('media/crafts', r'\bairbrush\b',
     neg=r'\b(snapback|trucker|cap|caps|hoodie|t-?shirts?|tees?|sweatshirt|jersey|foundation|hair|makeup|make-up|powder|hot\s+air\w*|brush)\b')

# Phase B leftovers (2026-12-04): specific product types routed before the broader later rules
# pendant lamps (LampsUSA "2 Light Pendant ... Drum Shade") were caught by car-parts "diffuser"
rule('home/decor/lighting', r'\b\d+\s*-?\s*lights?\s+pendant\b|\bpendant\b.{0,40}\b(drum\s+shade|shade|cord|linen)\b',
     neg=r'\b(necklace|jewel\w*|gold\s+chain)\b')
# cigarette rolling filters "ROLLS Smart Filter Turbo"
rule('other', r'\brolls\s+smart\s+filter\b|\bsmart\s+filter\s+.turbo.\s+\d+\s*mm\b')
# EV wallbox chargers
rule('home/energy', r'\bwallbox\b',
     neg=r'\b(car\s+cover|organi[sz]er|holder|mount\s+bracket\s+for\s+bike)\b')
# scented candles (French "bougie" also means spark plug -> require parfumée or scented)
rule('home/decor/decor', r'\bbougies?\s+parfum|\b(scented|soy|beeswax)\s+candles?\b|\bduftkerze\b',
     neg=r'\b(candle\s+holder|kerzenhalter|lamp)\b')
# wall clocks
rule('home/decor/decor', r'\b(wanduhr\w*|wall\s*clocks?|funk-?wanduhr)\b',
     neg=r'\b(watch|uhr\s+herren|armbanduhr)\b')
# ear plugs / tunnels (body jewellery) "Plug Olivenholz"
rule('jewelry', r'\bplug\b.{0,30}\b(\d+\s*[–-]\s*\d+\s*mm|olivenholz|tunnel|stretcher)\b|\b(ear\s+)?(tunnel|plug)s?\s+(olivenholz|holz|wood)\b',
     neg=r'\b(spark|drain|sink|bath|plug-?in|power|adapter|charger|usb|rj45|ethernet|fischer|dübel|dowel|wall\s+plug|sx\d)\b')
# cosmetic bags
rule('fashion/bags', r'\bcosmetic\s+(bag|pouch|case)\b|\bkosmetiktasche\b|\bmake-?up\s+(bag|pouch)\b(?!\s+-)',
     neg=r'\b(t-?shirt|poster)\b')
# books about fly fishing etc.
rule('media/books', r'\b(a\s+collection\s+of\s+flies|fly-?tying\s+(&|and)\s+fly-?fishing\s+tips|handbook|guide\s+book|paperback|hardcover)\b.{0,80}\b(tips|guide|collection)\b|\bsoutheastern\s+flies:\s+a\s+collection\b')
# nappy-bin refill cassettes
rule('toys/baby/baby-care', r'\b(sangenic|nappy|diaper)\b.{0,30}\bcassettes?\b|\bcassettes?\b.{0,30}\b(sangenic|nappy|diaper)\b')
# coffee / non-music sample packs
rule('food/drinks/coffee', r'\b(oz\.?\s+sample\s+pack|coffee\s+sample\s+pack|sample\s+pack.{0,30}\b(coffee|oz\b|flavou?rs?))\b|\bfearless\s+flight\b',
     neg=r'\b(ableton|fl\s+studio|midi|loops?|kick|drum|synth|trance|techno)\b')
rule('sports/hunting', r'\b(gun\s+oil|solvent)\b.{0,40}\bsample\s+pack\b')
# vinyl record centre labels (Centerlabels) are music accessories
rule('media/music', r'\brecord\s+cent(re|er)\s+labels?\b')
# vinyl stencils and miniature paints -> crafts
rule('media/crafts', r'\bvinyl\s+stencils?\b|\b(xf|lp)-\d{1,3}\b.{0,30}\b(red|blue|green|grey|gray|brown|yellow|black|white|dak|aluminium|aluminum)\b|\bopaque\s+colou?rs?\b|\breal\s+colou?rs?\b|\btamiya\b',
     neg=r'\b(t-?shirt|hoodie|poster|book|painting|canvas)\b')
# Panini music CD / bread
rule('media/music', r'\bpanini\b.{0,60}\((cd|vinyl|lp)\b', neg=r'\b(trading\s+cards?|sticker)\b')
rule('food/groceries/pantry', r'\bpanini\b.{0,30}\b(aproteici|proteic\w*|\d+\s*x\s*\d+\s*g|2x100g)\b|\b(aproten|bonami)\b.{0,20}\bpanini\b',
     neg=r'\b(grill|press|maker|toster|toaster)\b')


# Phase B leftover misfiles, round 2 (2026-12-04): product-type signals routed before the broader later rules
# tool-brand "BGS" socket/bit adapter sets (BGS = Beckett Grading in trading cards only when it is a grade)
rule('home/tools/hand-tools', r'\b(set\s+adaptera|adapter\s+set)\b.{0,30}\b\d/\d|\bbgs\b.{0,40}\b(set\s+adaptera|adapter\s+set|set\s+ključeva|set\s+odvijač\w*|set\s+ručnog\s+alata)\b',
     neg=r'\b(graded|psa|slab|trading\s+card|ps[123]|n64|gamecube|wii|dreamcast|console|cybex|stroller)\b')
# supplement / greens "booster pack" (not a trading-card booster)
rule('beauty/health/supplements', r'\bbooster\s+pack\b.{0,60}\b(lion.?s\s+mane|greens|mushroom|cordyceps|reishi|chaga)\b|\b(supersonic\s+greens)\b',
     neg=r'\b(pok[eé]mon|mtg|magic|yu-?gi-?oh|lorcana|tcg|trading\s+card)\b')
# Kärcher hot-water high-pressure cleaners (HDS) caught by card-number pattern "13/20 -"
rule('home/appliances', r'\bk[äa]rcher\b.{0,30}\bčistač\b.{0,30}\bhds|\bvisokotlač\w*\s+čistač\b|\bhigh-?pressure\s+(washer|cleaner)\b|\bhochdruckreiniger\b',
     neg=r'\b(card|tcg|booster)\b')
# reciprocating saws
rule('home/tools/power-tools', r'\bsabljasta\s+pila\b|\breciprocating\s+saw\b|\bsäbelsäge\b',
     neg=r'\b(blade|list\s+za|toy)\b')
# mounting tape in cassettes ("MONTAGEBAND BLAUWE CASSETTE")
rule('home/tools/hardware', r'\bmontageband\b|\bmounting\s+tape\b')
# network interface cards ("LP" = low profile)
rule('tech/computers/networking', r'\bnetzwerkkarte\b|\bnetwork\s+(interface\s+)?cards?\b|\bnic\b.{0,40}\b(rj-?45|sfp|gbit|lp)\b',
     neg=r'\b(ups|smart-?ups|wi-?fi|wireless|wlan)\b')
# vinyl cutting plotters
rule('media/crafts', r'\bvinyl\s+rezač\b|\bvinyl\s+cutter\b|\bschneideplotter\b|\bvinyl\s+plotter\b')
# metal-detector search coils: no dedicated leaf -> other
rule('other', r'\bsearch\s+coils?\b',
     neg=r'\b(stud\s+finder|bags?|backpacks?|pouches?|software|visuali[sz]ation)\b')
# miniature model guns / accessories (GoatGuns)
rule('toys/toys-games/figures', r'\bgoatguns?\b')
# software-defined radio kits
rule('tech', r'\bhackrf\b|\bportapack\b|\bsoftware[- ]defined\s+radio\b')
# citrus / lemon presses
rule('home/kitchen/kitchen-appliances', r'\b(lemon|citrus|lime)\s+(press|squeezer)\b|\bzitruspresse\b',
     neg=r'\b(toy|game)\b')
# espresso machine spare parts (camshaft, group gasket ...) of coffee brands
rule('home/kitchen/coffee-machines', r'\b(profitec|ecm|e61|rocket\s+appartamento|rancilio|gaggia|lelit|quick\s+mill|ascaso)\b.{0,50}\b(camshaft|group|portafilter|gasket|shower\s+screen|steam\s+wand|valve\s+seal)\b|\bgroup\s+camshaft\b')
# vacuum-cleaner brushes
rule('home/appliances/vacuums', r'\b(turbocat|turbobürste|turbo\s+brush)\b|\bkrtača\b.{0,40}\b(preproge|sesanj\w*|usisavač\w*|sesalnik\w*|oblazinjeno)\b')
# photography beauty dishes
rule('tech/cameras/camera-accessories', r'\bbeauty\s+dish\b')
# bicycle lights (Serfas etc.)
rule('sports/cycling', r'\b(bike|bicycle|e-?bike|fahrrad)\s+(head|tail)?\s*lights?\b|\bserfas\b.{0,40}\b(headlight|taillight|light)\b',
     neg=r'\b(car|auto|medical|headlamp\s+assembly)\b')
# coffee capsule machine cleaners
rule('home/kitchen/coffee-machines', r'\b(capsule|coffee|espresso)\s+machine\s+(cleaner|cleaning|descaler|descaling)\b')
# interdental brushes
rule('beauty/health', r'\bscovolin\w*\b|\binterdental\s+(brush\w*|bürsten?)\b',
     neg=r'\b(nozzle)\b')
# Bosch MUM kitchen-machine accessory sets ("Bosch komplet Hunting Adventure MUZ9HA1")
rule('home/kitchen/kitchen-appliances', r'\bbosch\b.{0,40}\bmuz\w*\d\w*\b')
# Bordeaux wine "Chasse-Spleen" (chasse = hunting)
rule('food/drinks/wine', r'\bchasse-spleen\b|\bchâteau\b.{0,40}\b(moulis|médoc|medoc|saint-julien|pauillac|margaux|bordeaux)\b|\bchateau\b.{0,40}\b(moulis|medoc|saint-julien|pauillac|margaux|bordeaux)\b')
# miner fan shrouds
rule('tech/bitcoin/mining', r'\b(bitmain|antminer|whatsminer)\b.{0,40}\bshroud\b')
# Hungarian "póló" = t-shirt
rule('fashion/clothing/tops', r'\b(férfi|női|gyerek)\s+póló\b')
# USB-C cables
rule('tech/computers/computer-accessories', r'\busb-?c\b.{0,40}\b(cable|kabel|kabl)\b|\b(cable|kabel)\b.{0,30}\busb-?c\b',
     neg=r'\b(car\s+charger|car\b|auto|12v|12/24v|power\s*bank|powerbank|dac|iem|dock|hub|stand)\b')
# Motorola phones in the auto department
rule('tech/phones/smartphones', r'\bmotorola\s+moto\s+(signature|edge|razr|g\d+)\b',
     neg=r'\b(case|cover|hülle|screen\s+protector|charger|cable)\b')

# ---- r14 (2026-12-04): false friends of the broad "turbo\w*" car-parts term and "LP" music term
# turbo false friends: beer
rule('food/drinks/beer', r'\bturbo\s+radler\b|\bblech\.?brut\s+turbo\b|\bradler\b.{0,20}\bturbo\b')
# turbo false friends: SMTP email service
rule('other', r'\bturbo\s+smtp\b|\bsmtp\s+(delivery|email|server)\b')
# turbo false friends: padel/tennis ball pressuriser
rule('sports/team-sports', r'\bball\s+pressuri[sz]er\b')
# turbo false friends: drum pedals / electronic drums / percussion / guitar pedals
rule('media/instruments', r'\bturbo\b.{0,40}\b(drum\s+(kit|pedal)s?|bass\s+drum\s+pedal|double\s+pedal|cabasa|stompbox|distortion)\b|\b(drum\s+(kit|pedal)s?|bass\s+drum\s+pedal|double\s+pedal|cabasa|stompbox)\b.{0,30}\bturbo\b',
     neg=r'\b(car|auto|vehicle|ford|bmw|audi|vw|golf|brake|accelerator|throttle)\b')
# turbo false friends: PC case fans
rule('tech/computers/components', r'\bturbo\s+fan\b.{0,60}\b(rpm|cfm|\d+\s*mm)\b|\b\d+\s*mm\b.{0,40}\bturbo\s+fan\b',
     neg=r'\b(jet|blower|car|auto)\b')
# turbo false friends: air fryers
rule('home/kitchen/kitchen-appliances', r'\bturbo\b.{0,40}\b(hei[sßl]+uftfritteuse|air\s*fryer|multi\s*cooker)\b|\b(hei[sßl]+uftfritteuse|air\s*fryer)\b.{0,20}\bturbo\b')
# turbo false friends: weapon lights
rule('sports/hunting', r'\bweapon\s*lights?\b',
     neg=r'\b(toy|nerf|rc\b)\b')
# turbo false friends: vacuum-cleaner brushes / nozzles
rule('home/appliances/vacuums', r'\b(mini-?\s*)?turboborstel\b|\bturbo\s+mlaznica\b|\bturbo-?universal\s+četka\b|\bbrosse\s+mini\s+turbo\b|\bmini\s+turbo\s+(brosse|krtača)\b|\bkrtača\b.{0,30}\bturbo\b',
     neg=r'\b(car|auto|avto)\b')
# turbo false friends: baby food steamer
rule('home/kitchen/kitchen-appliances', r'\bnutribullet\b.{0,20}\bsteamer\b|\bturbo\s+steamer\b',
     neg=r'\b(garment|clothes|clothing|facial)\b')
# LP = low profile computer cards / brackets / controllers (not vinyl)
rule('tech/computers/networking', r'\b(network|ethernet|rj-?45|nic)\b.{0,120}\b(fh\s*[+/]\s*lp|low[-\s]profile)\b|\b(fh\s*[+/]\s*lp|low[-\s]profile)\b.{0,40}\b(network|ethernet)\b',
     neg=r'\b(vinyl|tv\b)\b')
rule('tech/computers/components', r'\b(fh\s*[+/]\s*lp|lp\s*bracket)\b|\b(quadro|nvidia|praid|pduel|psas|raid)\b.{0,40}(?<![-\w])lp(?![-\w])',
     neg=r'\b(vinyl|tv\b|television|hanga)\b')
# LP = low-profile mechanical keyboard
rule('tech/computers/peripherals', r'\b(keyboard|tastatur|tipkovnica)\b.{0,40}(?<![-\w])(mx\s+)?lp\b.{0,20}\btkl\b|\bcherry\s+kw\s*\d+\s+mx\s+lp\b',
     neg=r'\b(vinyl)\b')
# PharmaLite product-line codes "LP" (Renalive LP, Stomodine LP)
rule('beauty/health', r'\b(renaliv\w*|stomodine)\b')
# musical nativity scene (figurine), not a record
rule('toys/toys-games/figures', r'\bmusical\s+nativity\b|\bnativity\s+scene\b',
     neg=r'\b(vinyl|cd|album|\(\(|soundtrack)\b')

# ---- r15 (2026-12-04): paper notebooks, laptop furniture, desktop false friends, medicine, thermometers
# paper / spiral / A4-A5 notebooks (not computers)
rule('office', r'\b((spiral|ruled|lined|quad\s+ruled|a4|a5)\s+notebooks?|notebooks?\s+journals?|sketchbook|notepad|cahier|cuaderno|notitieboek|anteckningsbok|bilježnic\w*|pocket\s+notebook\s+series|cork\s+notebook)\b',
     neg=r'\b(macbook|thinkpad|laptop|chromebook|ultrabook|intel|ryzen|ssd)\b')
# laptop tables / stands / lecterns
rule('home/furniture/tables', r'\bstol\s+za\s+laptop\b|\blapdesk\b|\bstojan\s+na\s+notebook\b|\bgovorni\s+(pult|postolje)\b.{0,40}\blaptop\b',
     neg=r'\b(macbook|thinkpad|intel|ryzen|ssd)\b')
# gun-cleaning / Real Avid workstations
rule('sports/hunting', r'\breal\s+avid\b.{0,60}\b(workstation|cleaning\s+kit|gun\s+boss|bore-?max)\b|\bgun\s+workstation\b')
# ECG / medical workstations and fever thermometers -> Medical & first aid (devices, not medicines)
rule('beauty/health/medical', r'\b(ecg|ekg|electrocardiograph|elektrokardiograf)\b.{0,40}\b(workstation|monitor|machine|device)?|\bcontec\s+\w*\s*ecg\b|\b(fever|clinical|medical|forehead|ear|infrared\s+medical)\s+thermometers?\b|\bfieberthermometer\b|\bmedical\s+service\s+card\b',
     neg=r'\b(guitar|strings?|eotech|food|probe|steam|coffee|fluke|hygrometer|room)\b')
# coffee / food / room thermometers out of health (only when clearly not clinical)
rule('home/kitchen/coffee-machines', r'\b(flair|rattleware|subminimal|timemore)\b.{0,40}\bthermometer\b|\b(steam(?:ing)?|barista|coffee)\s+thermometer\b')
rule('home/kitchen/kitchen-appliances', r'\b(food[- ]core|food[- ]probe|gourmet\s+digital\s+probe)\s+thermometer\b|\bprobe\s+thermometer\b',
     neg=r'\b(fever|clinical|medical|forehead)\b')
rule('home/tools/hand-tools', r'\bfluke\s+\d+\b.{0,40}\bthermometer\b|\binfrared\s+thermometer\s+temperature\s+gun\b')
rule('home/appliances/climate', r'\b(thermo-?hygrometer|thermometer\s*(and|&)\s*hygrometer|room\s+thermometer|digitales?\s+thermo\s*hygrometer)\b',
     neg=r'\b(fever|clinical|medical|forehead|food|coffee|steam)\b')
# barista wooden "workstation" brush
rule('home/kitchen/coffee-machines', r'\bbarista\s+coffee\s+workstation\b|\bkaffebox\b.{0,40}\bworkstation\b')
# wooden abacus toys ("računalo abakus")
rule('toys/toys-games', r'\babakus\b|\babacus\b',
     neg=r'\b(cycling|cyclocomputer|evo\s+abacus)\b')

rule('beauty/health/medical', r'\bpill\s+(case|box|organizer|organiser)\b')
rule('media/books', r'\b(sem\s+medicamentos|saúde\s+mental\s+sem|para\s+leigos|without\s+medications?)\b')
rule('pets', r'\b((eye|ear)\s+drops?|collirio|gocce).{0,30}\b(pets?|gatto|gatti|cani|cats?|dogs?|animali)\b|\b(anthelmin|pomisol)\b.{0,40}\b(gatto|gatti|pets?|cats?|dogs?|cani)\b')
# Medicine: OTC and pharmacy medicines. Peptides, vitamins/supplements, devices and personal care stay put.
rule('beauty/health/medicine',
     r'\b(ibuprofen|paracetamol|acetaminophen|acetylsalicyl|aspirin|diclofenac|naproxen|ketoprofen|nimesulid\w*|tramadol|codeine|'
     r'amoxicillin|azithromycin|ciprofloxacin|metronidazol\w*|doxycyclin\w*|penicillin|augmentin|'
     r'cetirizin\w*|loratadin\w*|desloratadin\w*|fexofenadin\w*|levocetirizin\w*|diphenhydramin\w*|antihistamin\w*|'
     r'omeprazol\w*|pantoprazol\w*|esomeprazol\w*|ranitidin\w*|antacid\w*|loperamid\w*|macrogol|lactulose|laxative|'
     r'ambroxol|acetylcystein\w*|dextromethorphan|guaifenesin|pseudoephedrin\w*|phenylephrin\w*|'
     r'nurofen|voltaren|aulin|moment\s+\d|buscopan|tachipirin|benagol|benactiv|neoborocillina|okiroki|'
     r'eye\s+drops?|ear\s+drops?|collirio|colirio|augentropfen|ohrentropfen|gocce\s+ocul\w*|'
     r'nasal\s+spray|spray\s+nasale|nasenspray|neusspray|'
     r'cough\s+syrup|hustensaft|sciroppo\s+(per\s+)?(la\s+)?(tosse|gola)|sciroppo\b.{0,20}\d+\s*m[lL]|'
     r'antibiotic\s+(cream|ointment|drops)|antibiotik\w*|'
     r'analgesic|pain\s+relief\s+(gel|tablets?|capsules?)|schmerzgel|schmerztabletten|'
     r'medicament\w*|medication|farmaco|ljek\w+|arzneimittel|geneesmiddel|médicament)\b'
     r'|\b\d+\s*mg(?:\s*/\s*g)?\b.{0,20}\b(gel|creme|cream|compresse|cpr|bustine|pastiglie|flaconi|gocce|sciroppo|cerotti?)\b'
     r'|\b(compresse|cpr|bustine|sciroppo|collirio|spray\s+nasale|cerotti?\s+med)\b.{0,30}\b\d+\s*(mg|ml|g)\b',
     neg=r'\b(vitamin\w*|vitamine|supplement\w*|nahrungsergänzung|omega-?3|protein|whey|creatine|peptide|retatrutide|bpc-?157|tb-?500|melanotan|selank|'
         r'shampoo|conditioner|lipstick|mascara|moisturi[sz]er|serum|sunscreen|spf|keratin|'
         r'pok[eé]mon|mtg|magic|yu-?gi-?oh|tcg|trading\s+card|folk\s+medicine|para\s+leigos|sem\s+medicament\w*|without\s+medications?|livro\b|'
         r'pill\s+(case|box|organizer|organiser)|medication\s+reminder|no-?laxative|magnesium|bisglycinate|'
         r'coffee|kaffee|nespresso|dogs?|cats?|pets?|gatto|gatti|cane|cani|animali|horse|veterinary|vet\b|'
         r'thermometer|hygrometer|blood\s+pressure|bandage|plaster|syringe|wheelchair|hearing\s+aid|'
         r'notebook|laptop|t-?shirt|hoodie|poster|otc\s+(snapback|9forty|9fifty)|nfl\s+otc)\b')

# laptop bags, chargers, hubs, AppleCare, storage adapters (not the computer itself)
rule('tech/computers/computer-accessories', r'\b(laptop|macbook|notebook|thinkpad)\b.{0,50}\b(tas\b|briefcase|topload|lader|sleeve|pouzdro|housse|obal|etui|funda|bag|hub|dongle|care\s+protection|apple\s*care|emf|heat\s+shield)\b|\b(apple\s*care|care\s+protection\s+plan)\b.{0,40}\bmacbook|\b(pcie|ngff|m\.?2).{0,30}\bmacbook\b|\bmacbook\b.{0,30}\b(hub|adapter|enclosure|thunderbolt\s+\d)\b',
     neg=r'\b(spiral|ruled|\ba4\b|\ba5\b|journal)\b')
# in-ear monitors previously stolen by "aspire"
rule('tech/audio/headphones', r'\b(iems?|in-ear\s+monitors?|universal\s+iems?)\b',
     neg=r'\b(cable|kabel|adapter|case|tasche|bag)\b')
# weapon / 3-point slings (were caught by "Swift 3")
rule('sports/hunting', r'\b((3|three)[-\s]point|tactical|rifle|gun|weapon|blackhawk)\b.{0,40}\bsling\b|\bsling\b.{0,30}\b(rifle|gun|tactical|3[-\s]point)\b')
rule('tech/computers/computer-accessories', r'\b(hub|dock|dongle)\b.{0,40}\b(thinkpad|macbook|laptop|surface)\b|\b(thinkpad|macbook|laptop|surface)\b.{0,40}\b(hub|dock|dongle)\b')
import browse_rules_b, browse_rules_c, browse_rules_d, browse_rules_e, browse_rules_f, browse_rules_g, browse_rules_h, browse_rules_i
for _m in (browse_rules_b, browse_rules_c, browse_rules_d, browse_rules_e, browse_rules_f, browse_rules_g, browse_rules_h, browse_rules_i):
    _m.add(rule, ACC)
