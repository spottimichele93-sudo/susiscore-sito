"""Scarica da Wikimedia Commons registrazioni VERE con licenza libera (pubblico dominio / CC0 / PDM).
Scarta MIDI, sintetizzatori e brani troppo corti. Scrive musica/out/*.flac (qualità originale, solo stereo ≥ 44,1 kHz) e musica/out/catalogo.json."""
import json, os, re, subprocess, time, urllib.parse, urllib.request
API = 'https://commons.wikimedia.org/w/api.php'
UA = 'SuscoreMusicBot/1.0 (https://github.com/spottimichele93-sudo/susiscore-sito; susiscore@gmail.com)'
OK_LIC = re.compile(r'public domain|^pd|cc0|pdm|no restrictions', re.I)
NO = re.compile(r'midi|synth|\.mid\b|vocaloid|ringtone|8-bit|chiptune|piano roll|soundfont|electronic', re.I)
os.makedirs('musica/out', exist_ok=True)

def api(**p):
    p.update(format='json', formatversion='2')
    req = urllib.request.Request(API + '?' + urllib.parse.urlencode(p), headers={'User-Agent': UA})
    for k in range(5):
        try:
            return json.load(urllib.request.urlopen(req, timeout=60))
        except Exception as e:
            print('riprovo', e); time.sleep(5 * (k + 1))
    return {}

def info(titles):
    r = api(action='query', titles='|'.join(titles), prop='imageinfo', iiprop='url|size|mime|extmetadata|metadata')
    return r.get('query', {}).get('pages', [])

def durata(page):
    ii = (page.get('imageinfo') or [{}])[0]
    for m in ii.get('metadata') or []:
        if m.get('name') == 'length':
            try: return float(m['value'])
            except: pass
    return 0

cat, visti = [], set()
for riga in open('musica/elenco.txt', encoding='utf-8'):
    riga = riga.strip()
    if not riga or riga.startswith('#'): continue
    if riga.startswith('cerca:'):
        q = riga[6:].strip()
        r = api(action='query', list='search', srsearch=q + ' filetype:audio', srnamespace=6, srlimit=12)
        titoli = [x['title'] for x in r.get('query', {}).get('search', [])]
    else:
        titoli = [riga]
    presi = 0
    for page in info(titoli) if titoli else []:
        t = page.get('title', '')
        if t in visti or 'imageinfo' not in page: continue
        ii = page['imageinfo'][0]; md = ii.get('extmetadata', {})
        lic = (md.get('LicenseShortName', {}) or {}).get('value', '')
        artista = re.sub('<[^>]+>', '', (md.get('Artist', {}) or {}).get('value', ''))[:200]
        desc = re.sub('<[^>]+>', '', (md.get('ImageDescription', {}) or {}).get('value', ''))[:300]
        dur = durata(page)
        if not OK_LIC.search(lic): print('licenza no', t, lic); continue
        if NO.search(t + ' ' + desc): print('scartato (sintetico?)', t); continue
        if not ii.get('mime', '').startswith(('audio', 'application/ogg')): continue
        if dur and dur < 60: print('troppo corto', t); continue
        nome = re.sub(r'[^A-Za-z0-9]+', '-', t[5:].rsplit('.', 1)[0]).strip('-')[:90]
        src = f'musica/out/{nome}.src'
        req = urllib.request.Request(ii['url'], headers={'User-Agent': UA})
        try:
            open(src, 'wb').write(urllib.request.urlopen(req, timeout=180).read())
        except Exception as e:
            print('errore scaricamento', t, e); continue
        # qualità: solo stereo e almeno 44,1 kHz; si conserva la qualità originale in FLAC (niente MP3 intermedi)
        pr = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_entries', 'stream=channels,sample_rate',
                             '-of', 'csv=p=0', src], capture_output=True, text=True).stdout.strip().split(',')
        try: sr, ch = int(pr[0]), int(pr[1])
        except Exception: sr, ch = 0, 0
        if ch < 2 or sr < 44100:
            print('qualità bassa (mono o < 44,1 kHz)', t, sr, ch); os.remove(src); continue
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-map', '0:a:0', '-c:a', 'flac', f'musica/out/{nome}.flac'], check=False)
        os.remove(src)
        visti.add(t); presi += 1
        cat.append(dict(file=f'{nome}.flac', hz=sr, canali=ch, titolo=t, pagina='https://commons.wikimedia.org/wiki/' + urllib.parse.quote(t.replace(' ', '_')),
                        licenza=lic, artista=artista, descrizione=desc, durata=round(dur, 1), cercato=riga))
        print('OK', t, lic, dur)
        time.sleep(1.5)
        if presi >= 2: break
json.dump(cat, open('musica/out/catalogo.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('totale', len(cat))
