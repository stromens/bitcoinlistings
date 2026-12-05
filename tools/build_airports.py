#!/usr/bin/env python3
"""Build app/public/flights/airports.json (static IATA list for the /flights autocomplete).
Source: OpenFlights airports.dat + countries.dat (ODbL), saved under data/openflights/.
Row: [IATA, city, airport name, ISO country, major(1/0)]. Zero AI, no network at runtime."""
import csv, json, os, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = os.path.join(root, 'data', 'openflights')
MAJOR = set('''ATL PEK DXB LAX HND ORD LHR PVG CDG DFW AMS FRA IST CAN JFK SIN DEN ICN BKK SFO LAS CLT MIA KUL CGK SEA MUC EWR MCO MAD BCN FCO LGW ZRH VIE CPH ARN OSL HEL DUB LIS BRU ATH WAW PRG BUD OTP SOF ZAG BEG GVA MXP LIN TXL BER HAM DUS CGN STR NCE LYS MRS ORY EDI MAN BHX GLA AGP PMI ALC VLC SVQ BIO LPA TFS IBZ FAO OPO NAP VCE BLQ PSA CTA PMO FLR GOT BMA BGO TRD SVG KEF RIX TLL VNO KRK GDN WRO POZ KTW OTP CLJ SKG HER RHO CFU JMK JTR TLV AMM BEY CAI JED RUH DOH AUH KWI MCT BAH DEL BOM BLR MAA HYD CCU CMB MLE KTM DAC KHI LHE ISB PEK PKX CTU SZX HKG TPE KIX NRT NGO FUK CTS OKA MNL CEB SGN HAN DAD PNH REP VTE RGN DPS SUB PER SYD MEL BNE AKL CHC WLG YYZ YVR YUL YYC YOW YEG YWG MEX CUN GDL SJD BOG MDE LIM SCL EZE GRU GIG CNF BSB SSA REC FOR PTY SJO SJU HAV NAS MBJ PUJ SDQ BOS IAD DCA PHL BWI PHX SAN SLC PDX MSP DTW IAH HOU AUS MSY TPA FLL BNA STL MCI CLE PIT CVG RDU HNL OGG ANC JNB CPT DUR NBO ADD LOS ACC CMN RAK TUN ALG DKR MRU TNR SEZ LON NYC PAR ROM MIL STO MOW TYO OSA WAS CHI'''.split())
with open(os.path.join(src, 'countries.dat'), newline='', encoding='utf-8') as f:
    iso = {r[0]: r[1] for r in csv.reader(f) if len(r) > 1 and len(r[1]) == 2}
rows = []
seen = set()
with open(os.path.join(src, 'airports.dat'), newline='', encoding='utf-8') as f:
    for r in csv.reader(f):
        if len(r) < 13 or r[12] != 'airport': continue
        code = r[4].strip().upper()
        if len(code) != 3 or not code.isalpha() or code in seen: continue
        seen.add(code)
        rows.append([code, r[2].strip(), r[1].strip(), iso.get(r[3], ''), 1 if code in MAJOR else 0])
EXTRA = [['BER', 'Berlin', 'Berlin Brandenburg Airport', 'DE', 1], ['PKX', 'Beijing', 'Beijing Daxing International Airport', 'CN', 1],
         ['NAY', 'Beijing', 'Beijing Nanyuan Airport', 'CN', 0], ['WMI', 'Warsaw', 'Warsaw Modlin Airport', 'PL', 0]]
for e in EXTRA:
    if e[0] not in seen:
        seen.add(e[0]); rows.append(e)
rows.sort(key=lambda x: x[0])
out = os.path.join(root, 'app', 'public', 'flights'); os.makedirs(out, exist_ok=True)
with open(os.path.join(out, 'airports.json'), 'w', encoding='utf-8') as f:
    json.dump(rows, f, ensure_ascii=False, separators=(',', ':'))
print(len(rows), 'airports', os.path.getsize(os.path.join(out, 'airports.json')), 'bytes')

# airlines: IATA -> name (active carriers only), for the result rows
al = {}
with open(os.path.join(src, 'airlines.dat'), newline='', encoding='utf-8') as f:
    for r in csv.reader(f):
        if len(r) < 8 or r[7] != 'Y': continue
        c = r[3].strip().upper()
        if len(c) == 2 and c.isalnum() and c not in al and r[1].strip():
            al[c] = r[1].strip()
with open(os.path.join(out, 'airlines.json'), 'w', encoding='utf-8') as f:
    json.dump(al, f, ensure_ascii=False, separators=(',', ':'))
print(len(al), 'airlines')
