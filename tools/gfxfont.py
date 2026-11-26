"""Scaleform DefineCompactedFont (tag 1005): read, and add glyphs from a TrueType font.

Existing glyph bytes are kept verbatim (offsets are relative to the font start and the header length does not
change); new glyphs are appended to the glyph blob and their GlyphInfo entries inserted in code order.
Format: JPEXS FFDec (DefineCompactedFont / FontType / GlyphType / ContourType / EdgeType).

    python tools/gfxfont.py <file.gfx>          -> lists the compacted fonts
"""
import struct, sys


class R:
    def __init__(self, d, p=0):
        self.d, self.p = d, p

    def u8(self):
        v = self.d[self.p]; self.p += 1; return v

    def s8(self):
        v = self.u8(); return v - 256 if v > 127 else v

    def u16(self):
        v = struct.unpack_from('<H', self.d, self.p)[0]; self.p += 2; return v

    def s16(self):
        v = struct.unpack_from('<h', self.d, self.p)[0]; self.p += 2; return v

    def u32(self):
        v = struct.unpack_from('<I', self.d, self.p)[0]; self.p += 4; return v

    def ui30(self):
        t = self.u8()
        k = t & 3
        v = t >> 2
        for i in range(k):
            v |= self.u8() << (6 + 8 * i)
        return v

    def si15(self):
        t = self.s8()
        if (t & 1) == 0:
            return t >> 1
        return ((t >> 1) & 0x7F) | (self.s8() << 7)

    def ui15(self):
        t = self.u8()
        if (t & 1) == 0:
            return t >> 1
        return (t >> 1) | (self.u8() << 7)

    def cstr(self):
        e = self.d.index(b'\0', self.p)
        s = self.d[self.p:e].decode('utf-8'); self.p = e + 1; return s


class W:
    def __init__(self):
        self.b = bytearray()

    def u8(self, v):
        self.b.append(v & 0xff)

    def si15(self, v):
        if -64 <= v <= 63:
            self.u8(v << 1)
        else:
            assert -(1 << 14) <= v < (1 << 14), v
            self.u8((v << 1) | 1); self.u8(v >> 7)

    def ui15(self, v):
        if v <= 127:
            self.u8(v << 1)
        else:
            self.u8((v << 1) | 1); self.u8(v >> 7)

    def ui30(self, v):
        if v < 1 << 6:
            self.u8(v << 2)
        elif v < 1 << 14:
            self.u8((v << 2) | 1); self.u8(v >> 6)
        elif v < 1 << 22:
            self.u8((v << 2) | 2); self.u8(v >> 6); self.u8(v >> 14)
        else:
            self.u8((v << 2) | 3); self.u8(v >> 6); self.u8(v >> 14); self.u8(v >> 22)

    def line(self, x, y):  # Edge_L18
        assert -(1 << 17) <= x < (1 << 17) and -(1 << 17) <= y < (1 << 17)
        self.u8((x << 4) | 7); self.u8(x >> 4); self.u8(((x >> 12) & 0x3f) | (y << 6)); self.u8(y >> 2); self.u8(y >> 10)

    def quad(self, cx, cy, ax, ay):  # Edge_C13
        for v in (cx, cy, ax, ay):
            assert -(1 << 12) <= v < (1 << 12), v
        self.u8((cx << 4) | 12); self.u8(cx >> 4); self.u8(((cx >> 12) & 1) | (cy << 1)); self.u8(((cy >> 7) & 0x3f) | (ax << 6))
        # bits after the 4-bit type: cx 0-12, cy 13-25, ax 26-38, ay 39-51 (ax bits 10-12 share a byte with ay)
        self.u8(ax >> 2); self.u8(((ax >> 10) & 7) | (ay << 3)); self.u8(ay >> 5)


def parse_font(d, p):
    """FontType starting at p. Returns dict with raw parts and end position."""
    r = R(d, p)
    f = {'start': p, 'name': r.cstr()}
    f['flags'], f['nominal'] = r.u16(), r.u16()
    f['ascent'], f['descent'], f['leading'] = r.s16(), r.s16(), r.s16()
    n = r.u32()
    blen = r.u32()
    f['blob_start'] = r.p
    f['blob'] = d[r.p:r.p + blen]; r.p += blen
    f['info'] = [(r.u16(), r.s16(), r.u32()) for _ in range(n)]
    nk = r.ui30()
    f['kerning'] = [(r.u16(), r.u16(), r.s16()) for _ in range(nk)]
    f['end'] = r.p
    return f


def parse_tag(body):
    fid = struct.unpack_from('<H', body, 0)[0]
    fonts, p = [], 2
    while p < len(body):
        f = parse_font(body, p)
        fonts.append(f)
        p = f['end']
    return fid, fonts


def glyph_bbox(body, font, i):
    r = R(body, font['start'] + font['info'][i][2])
    return [r.si15() for _ in range(4)]


def write_font(f):
    w = bytearray(f['name'].encode('utf-8') + b'\0')
    w += struct.pack('<HHhhhII', f['flags'], f['nominal'], f['ascent'], f['descent'], f['leading'], len(f['info']), len(f['blob']))
    w += f['blob']
    for code, adv, off in f['info']:
        w += struct.pack('<HhI', code, adv, off)
    k = W(); k.ui30(len(f['kerning'])); w += k.b
    for a, b, adv in f['kerning']:
        w += struct.pack('<HHh', a, b, adv)
    return bytes(w)


def write_tag(fid, fonts):
    return struct.pack('<H', fid) + b''.join(write_font(f) for f in fonts)


def encode_glyph(contours):
    """contours: list of lists of segments in font units, SWF y-down.
    Each contour: (start_x, start_y, [('L', x, y) | ('Q', cx, cy, x, y)]) absolute coordinates."""
    xs, ys = [], []
    for sx, sy, segs in contours:
        xs.append(sx); ys.append(sy)
        for s in segs:
            xs += s[1::2]; ys += s[2::2]
    w = W()
    bbox = [min(xs), min(ys), max(xs), max(ys)] if xs else [0, 0, 1, 1]
    for v in bbox:
        w.si15(v)
    w.ui15(len(contours))
    for sx, sy, segs in contours:
        w.si15(sx); w.si15(sy)
        w.ui30(len(segs) << 1)
        x, y = sx, sy
        for s in segs:
            if s[0] == 'L':
                w.line(s[1] - x, s[2] - y); x, y = s[1], s[2]
            else:
                w.quad(s[1] - x, s[2] - y, s[3] - s[1], s[4] - s[2]); x, y = s[3], s[4]
    return bytes(w.b)


def ttf_contours(glyf_set, name, scale, xscale=1.0):
    """Quadratic outline of a TrueType glyph as encode_glyph contours (scaled, y flipped)."""
    from fontTools.pens.recordingPen import RecordingPen
    from fontTools.pens.qu2cuPen import Qu2CuPen  # noqa: F401 (not used; TT outlines are already quadratic)
    pen = RecordingPen()
    glyf_set[name].draw(pen)
    conts, cur = [], None
    pos = (0, 0)

    def P(pt):
        return round(pt[0] * scale * xscale), round(-pt[1] * scale)

    for op, args in pen.value:
        if op == 'moveTo':
            pos = P(args[0]); cur = (pos[0], pos[1], []); conts.append(cur)
        elif op == 'lineTo':
            pos = P(args[0]); cur[2].append(('L',) + pos)
        elif op == 'qCurveTo':
            pts = list(args)
            if pts[-1] is None:  # closed contour without on-curve points
                pts = pts[:-1]
                first = ((pts[-1][0] + pts[0][0]) / 2, (pts[-1][1] + pts[0][1]) / 2)
                cur_start = P(first)
                conts[-1] = cur = (cur_start[0], cur_start[1], [])
                pts = pts + [first]
            for i in range(len(pts) - 1):
                c = pts[i]
                e = pts[i + 1] if i == len(pts) - 2 else ((pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2)
                cc, ee = P(c), P(e)
                cur[2].append(('Q',) + cc + ee)
        elif op == 'curveTo':
            raise ValueError('cubic outline: use a TrueType (glyf) font')
        elif op in ('closePath', 'endPath'):
            pass
    return [c for c in conts if c[2]]


def add_glyphs(f, ttf_path, codes, scale_to=None, xscale=1.0):
    """Add codes (missing ones only) from a TrueType font to FontType f, scaled to f's nominal size
    (`scale_to` = em size in font units; `xscale` widens the outlines and advances)."""
    from fontTools.ttLib import TTFont
    tt = TTFont(ttf_path)
    cmap = tt.getBestCmap()
    gs = tt.getGlyphSet()
    upem = tt['head'].unitsPerEm
    scale = (scale_to or f['nominal']) / upem
    have = {c for c, _, _ in f['info']}
    blob = bytearray(f['blob'])
    header_len = f['blob_start'] - f['start']
    info = list(f['info'])
    added = []
    for code in sorted(codes):
        if code in have or code not in cmap:
            continue
        name = cmap[code]
        data = encode_glyph(ttf_contours(gs, name, scale, xscale))
        info.append((code, round(tt['hmtx'][name][0] * scale * xscale), header_len + len(blob)))
        blob += data
        added.append(code)
    info.sort(key=lambda t: t[0])
    # appending to the blob does not move existing glyphs; GlyphInfo/kerning follow the blob
    f['blob'] = bytes(blob)
    f['info'] = info
    return added


if __name__ == '__main__':
    import swf
    d = open(sys.argv[1], 'rb').read()
    h, tags = swf.parse(d)
    for c, b in tags:
        if c == 1005:
            fid, fonts = parse_tag(b)
            for f in fonts:
                codes = [c for c, _, _ in f['info']]
                i = next((i for i, t in enumerate(f['info']) if t[0] == ord('A')), None)
                print(fid, repr(f['name']), 'flags', f['flags'], 'nominal', f['nominal'], 'asc/desc/lead', f['ascent'], f['descent'], f['leading'],
                      'glyphs', len(codes), 'kern', len(f['kerning']), 'max code', hex(max(codes)),
                      'A bbox', glyph_bbox(b, f, i) if i is not None else None, 'A adv', f['info'][i][1] if i is not None else None,
                      'end ok', f['end'] == len(b))
