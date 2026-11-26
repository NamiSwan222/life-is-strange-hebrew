"""Build the Hebrew pack data for Life is Strange.

    python tools/build.py [--allow-missing] [--game "<install>"]

Writes work/pack/files/Binaries/Win32/ (shipped as is):
  XINPUT1_3.dll                      launcher-only proxy (tools/proxy, build.cmd)
  tirgumim/he/redirect.cfg           game path -> Hebrew file
and work/build/ (shipped as binary patches of the player's own files, see pack/pack.config.json, whose
"patches" list this script writes; the launcher writes the outputs to Binaries/Win32/tirgumim/he/):
  INT/<file>             Localization/INT files with Hebrew in visual order (UTF-16, same keys)
  ExampleGame.upk        UI package: font movie fonts_en with Hebrew glyphs (see below)
  PCConsoleFINALTOC.txt  the file-size TOC with the new sizes
ExampleGame.upk stays LZO-compressed: chunk 0 (name/import/export tables, fonts_en's entry repointed) and
the new fonts_en export are appended as stored-literal LZO chunks; the other chunks are the original bytes.
"""
import argparse, json, os, re, shutil, struct, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gfxfont, lzo, rtl, swf, upk  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, 'work')
FONTS = os.path.join(ROOT, 'tools', 'bin', 'fonts')
DEFAULT_GAME = r'D:\SteamLibrary\steamapps\common\Life Is Strange'
LOC = r'LifeIsStrangeGame\Localization\INT'
UPK = r'LifeIsStrangeGame\CookedPCConsoleFinal\ExampleGame.upk'
TOC = r'LifeIsStrangeGame\PCConsoleFINALTOC.txt'

# characters per line before we break (0 = leave to the game); calibrated in game
WIDTH = {'Cues': 0}
# Hebrew source font for each Scaleform font in fonts_en
FONT_SOURCE = {'Dudu Calligraphy': 'AmaticSC-Bold.ttf', 'HelvetiHand': 'PlaypenSansHebrew-static.ttf',
               'HelvetiHandItalic': 'PlaypenSansHebrew-static.ttf', 'Roboto': 'Rubik-static.ttf'}
# (height, width) factors on top of the cap-height match. Amatic SC is condensed: next to Dudu Calligraphy's
# wide Latin and its 110-unit space its letters looked small and the word gaps wide.
FONT_TUNE = {'Dudu Calligraphy': (1.08, 1.45)}


def section_of(id_):
    return id_.split('|')[1]


def build_ints(game, he, out_dir, keep=()):
    """Rewrite each INT file that has Hebrew: same lines, values replaced. Returns {name: bytes}.

    Lines of ids in `keep` stay byte-exact. A key that appears more than once in a section (GFxUI.int
    [FontLib] lists FontLib=SN_Font_EN.fonts_en and FontLib=SN_Font_JPN.fonts_jpn) has a single id, so its
    lines are never rewritten: writing the one value to both lines dropped fonts_en, the font library with
    the Hebrew glyphs (boxes instead of letters, then a fatal error on the menus)."""
    keep = set(keep)
    by_file = {}
    for k, v in he.items():
        if k in keep:
            continue
        f, sec, key = k.split('|', 2)
        by_file.setdefault(f, {})[(sec, key)] = v
    outs = {}
    for f, items in by_file.items():
        src = os.path.join(game, LOC, f)
        text = open(src, encoding='utf-16').read()
        seen, dup, s = set(), set(), ''
        for line in text.split('\n'):
            body = line.rstrip('\r')
            if body.startswith('['):
                s = body.strip()[1:-1]
            elif upk_line(body):
                k = (s, upk_line(body)[0])
                (dup if k in seen else seen).add(k)
        for k in sorted(dup & set(items)):
            print(f'  {f}: [{k[0]}] {k[1]} appears more than once: left as is')
        sec = ''
        lines = []
        for line in text.split('\n'):
            body = line.rstrip('\r')
            if body.startswith('['):
                sec = body.strip()[1:-1]
            else:
                m = upk_line(body)
                if m:
                    key, val = m
                    h = items.get((sec, key)) if (sec, key) not in dup else None
                    if h is not None:
                        q = len(val) >= 2 and val.startswith('"') and val.endswith('"')
                        w = WIDTH.get(sec.split(' ')[0], 0)
                        vis = rtl.visual(h, width=w)
                        body = f'{key}=' + (f'"{vis}"' if q else vis)
            lines.append(body + ('\r' if line.endswith('\r') else ''))
        data = '\n'.join(lines).encode('utf-16')  # BOM + UTF-16LE, like the originals
        open(os.path.join(out_dir, f), 'wb').write(data)
        outs[f] = data
    return outs


LINE = re.compile(r'^([^=;\[][^=]*)=(.*)$')


def upk_line(body):
    m = LINE.match(body)
    return (m.group(1), m.group(2)) if m else None


def lzo_store(data):
    """LZO1X stream that is one literal run (valid for any decompressor)."""
    n = len(data)
    if n <= 238:
        head = bytes([17 + n])
    else:
        rest = n - 18
        z, b = divmod(rest, 255)
        if b == 0:
            z, b = z - 1, 255
        head = b'\x00' + b'\x00' * z + bytes([b])
    return head + data + b'\x11\x00\x00'


def ue3_chunk(data, block=131072):
    blocks = [data[i:i + block] for i in range(0, len(data), block)]
    comp = [lzo_store(b) for b in blocks]
    out = struct.pack('<IIII', 0x9E2A83C1, block, sum(map(len, comp)), len(data))
    out += b''.join(struct.pack('<II', len(c), len(b)) for c, b in zip(comp, blocks))
    return out + b''.join(comp)


def build_font(gfx, chars):
    head, tags = swf.parse(gfx)
    for t in tags:
        if t[0] != 1005:
            continue
        fid, fonts = gfxfont.parse_tag(t[1])
        for f in fonts:
            src = os.path.join(FONTS, FONT_SOURCE[f['name']])
            # match the Latin cap height: game 'A' top vs. source 'H' top
            ai = next(i for i, x in enumerate(f['info']) if x[0] == ord('A'))
            cap = -gfxfont.glyph_bbox(t[1], f, ai)[1]
            from fontTools.ttLib import TTFont
            from fontTools.pens.boundsPen import BoundsPen
            tt = TTFont(src)
            gs = tt.getGlyphSet()
            bp = BoundsPen(gs)
            gs[tt.getBestCmap()[ord('H')]].draw(bp)
            scale_to = cap / bp.bounds[3] * tt['head'].unitsPerEm
            missing = {ord(c) for c in chars} - {x[0] for x in f['info']}
            hs, ws = FONT_TUNE.get(f['name'], (1.0, 1.0))
            added = gfxfont.add_glyphs(f, src, missing, scale_to=scale_to * hs, xscale=ws)
            print(f"  {f['name']}: +{len(added)} glyphs from {FONT_SOURCE[f['name']]}")
        t[1] = gfxfont.write_tag(fid, fonts)
    return swf.write(head, tags)


def build_package(path, chars):
    d = open(path, 'rb').read()
    hdr, body, shift, chunks = lzo.decompress_package(d)
    full = d[:chunks[0][0]] + body  # uncompressed image, absolute offsets
    pk = load_pkg(full)
    e = next(x for x in pk.exports if x['class'] == 'SwfMovie' and x['name'] == 'fonts_en')
    exp = full[e['offset']:e['offset'] + e['size']]
    gi = exp.find(b'GFX')
    glen = struct.unpack_from('<I', exp, gi + 4)[0]
    assert struct.unpack_from('<i', exp, gi - 4)[0] == glen and struct.unpack_from('<i', exp, gi - 12)[0] == glen + 4
    new_gfx = build_font(exp[gi:gi + glen], chars)
    new_exp = bytearray(exp[:gi] + new_gfx + exp[gi + glen:])
    struct.pack_into('<i', new_exp, gi - 4, len(new_gfx))
    struct.pack_into('<i', new_exp, gi - 12, len(new_gfx) + 4)
    # chunk table
    p = pk.flags_pos + 4 + 24 + 5 * 4 + 16
    gens = struct.unpack_from('<i', d, p)[0]
    comp_pos = p + 4 + gens * 12 + 8
    cflags, nchunks = struct.unpack_from('<II', d, comp_pos)
    table = comp_pos + 8
    table_end = table + nchunks * 16
    uend = chunks[-1][0] + chunks[-1][1]
    # chunk 0 with the export entry repointed
    c0u, c0s = chunks[0][0], chunks[0][1]
    assert c0u <= e['size_pos'] and e['size_pos'] + 8 <= c0u + c0s, 'export table not in chunk 0'
    c0 = bytearray(full[c0u:c0u + c0s])
    struct.pack_into('<ii', c0, e['size_pos'] - c0u, len(new_exp), uend)
    grow = 16  # one more chunk entry
    tail_off = len(d) + grow
    c0_data = ue3_chunk(bytes(c0))
    new_chunk_data = ue3_chunk(bytes(new_exp))
    entries = []
    for i, (uo, us, co, cs) in enumerate(chunks):
        if i == 0:
            entries.append((uo, us, tail_off, len(c0_data)))
        else:
            entries.append((uo, us, co + grow, cs))
    entries.append((uend, len(new_exp), tail_off + len(c0_data), len(new_chunk_data)))
    out = bytearray(d[:comp_pos])
    out += struct.pack('<II', cflags, len(entries))
    out += b''.join(struct.pack('<IIII', *x) for x in entries)
    out += d[table_end:]
    out += c0_data + new_chunk_data
    assert len(d[:comp_pos]) + 8 + 16 * len(entries) + len(d) - table_end == len(d) + grow
    return bytes(out)


def load_pkg(data):
    t = os.path.join(WORK, 'upk', '_tmp.upk')
    os.makedirs(os.path.dirname(t), exist_ok=True)
    open(t, 'wb').write(data)
    return upk.Pkg(t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--allow-missing', action='store_true')
    ap.add_argument('--game', default=DEFAULT_GAME)
    a = ap.parse_args()
    if not a.allow_missing and subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'coverage.py')]).returncode:
        sys.exit('coverage is not 100%: not building')
    he = json.load(open(os.path.join(ROOT, 'translation', 'he', 'strings.json'), encoding='utf-8'))
    pack = os.path.join(WORK, 'pack')
    build = os.path.join(WORK, 'build')
    shutil.rmtree(pack, ignore_errors=True)
    shutil.rmtree(build, ignore_errors=True)
    win = os.path.join(pack, 'files', 'Binaries', 'Win32')
    data = os.path.join(win, 'tirgumim', 'he')
    os.makedirs(data)
    os.makedirs(os.path.join(build, 'INT'))
    keep = json.load(open(os.path.join(ROOT, 'translation', 'keep.json'), encoding='utf-8'))['ids']
    ints = build_ints(a.game, he, os.path.join(build, 'INT'), keep)
    print(len(ints), 'INT files')
    chars = set()
    for b in ints.values():
        chars |= set(b.decode('utf-16'))
    pkg = build_package(os.path.join(a.game, UPK), chars)
    open(os.path.join(build, 'ExampleGame.upk'), 'wb').write(pkg)
    print('ExampleGame.upk', len(pkg))
    # TOC: "<size> 0 ..\<path> 0" lines; new sizes for the files we replace
    sizes = {('..\\' + UPK).lower(): len(pkg)}
    for f, b in ints.items():
        sizes[('..\\' + LOC + '\\' + f).lower()] = len(b)
    toc_lines = []
    raw = open(os.path.join(a.game, TOC), 'rb').read().decode('latin-1')
    n = 0
    for line in raw.split('\n'):
        parts = line.rstrip('\r').split(' ')
        if len(parts) >= 4 and parts[2].lower() in sizes:
            parts[0] = str(sizes[parts[2].lower()])
            n += 1
            line = ' '.join(parts) + ('\r' if line.endswith('\r') else '')
        toc_lines.append(line)
    open(os.path.join(build, 'PCConsoleFINALTOC.txt'), 'wb').write('\n'.join(toc_lines).encode('latin-1'))
    print('TOC entries updated', n, 'of', len(sizes))
    with open(os.path.join(data, 'redirect.cfg'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('TIRGUMIM-REDIRECT 1\n')
        f.write(f'{TOC}=PCConsoleFINALTOC.txt\n')
        f.write(f'{UPK}=ExampleGame.upk\n')
        for name in sorted(ints):
            f.write(f'{LOC}\\{name}=INT\\{name}\n')
    shutil.copy(os.path.join(WORK, 'files', 'XINPUT1_3.dll'), os.path.join(win, 'XINPUT1_3.dll'))
    # pack.config.json patches: each built file is a patch of the game's own file
    cfg_path = os.path.join(ROOT, 'pack', 'pack.config.json')
    cfg = json.load(open(cfg_path, encoding='utf-8'))
    out = 'Binaries/Win32/tirgumim/he/'
    slash = lambda s: s.replace('\\', '/')  # noqa: E731
    patches = [{'path': slash(TOC), 'patched': '../work/build/PCConsoleFINALTOC.txt', 'output': out + 'PCConsoleFINALTOC.txt'},
               {'path': slash(UPK), 'patched': '../work/build/ExampleGame.upk', 'output': out + 'ExampleGame.upk'}]
    for name in sorted(ints):
        patches.append({'path': slash(LOC + '/' + name), 'patched': f'../work/build/INT/{name}', 'output': out + 'INT/' + name})
    cfg['patches'] = patches
    with open(cfg_path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(len(patches), 'patches in pack.config.json')


if __name__ == '__main__':
    main()
