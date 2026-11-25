"""Uncompressed SWF/GFX tag reader/writer.

    python tools/swf.py <file.gfx>   -> lists tags and DefineFont3 fonts
"""
import struct, sys

NAMES = {0: 'End', 1: 'ShowFrame', 9: 'SetBackgroundColor', 39: 'DefineSprite', 43: 'FrameLabel', 56: 'ExportAssets',
         69: 'FileAttributes', 73: 'DefineFontAlignZones', 75: 'DefineFont3', 77: 'Metadata', 88: 'DefineFontName',
         48: 'DefineFont2', 91: 'DefineFont4', 62: 'DefineFontInfo2', 1000: 'GFX_ExporterInfo', 1001: 'GFX_FontTextureInfo',
         1002: 'GFX_DefineExternalGradient', 1003: 'GFX_DefineGradientMap', 1004: 'GFX_DefineCompactedFont',
         1005: 'GFX_DefineExternalSound', 1006: 'GFX_DefineExternalStreamSound', 1007: 'GFX_DefineSubImage',
         1008: 'GFX_DefineExternalImage2'}


def parse(d):
    sig = d[:3]
    ver = d[3]
    length = struct.unpack_from('<I', d, 4)[0]
    nbits = d[8] >> 3
    rect_len = (5 + 4 * nbits + 7) // 8
    p = 8 + rect_len + 4
    header = d[:p]
    tags = []
    while p < len(d):
        code_len = struct.unpack_from('<H', d, p)[0]
        code, ln = code_len >> 6, code_len & 0x3f
        hl = 2
        if ln == 0x3f:
            ln = struct.unpack_from('<I', d, p + 2)[0]
            hl = 6
        tags.append([code, d[p + hl:p + hl + ln]])
        p += hl + ln
        if code == 0:
            break
    return header, tags


def write(header, tags):
    out = bytearray(header)
    for code, body in tags:
        if len(body) < 0x3f and code not in (75, 1004):
            out += struct.pack('<H', (code << 6) | len(body))
        else:
            out += struct.pack('<HI', (code << 6) | 0x3f, len(body))
        out += body
    struct.pack_into('<I', out, 4, len(out))
    return bytes(out)


def font3_info(body):
    fid, flags = struct.unpack_from('<HB', body, 0)
    lang = body[3]
    nl = body[4]
    name = body[5:5 + nl].decode('latin-1')
    n = struct.unpack_from('<H', body, 5 + nl)[0]
    return {'id': fid, 'flags': flags, 'name': name, 'glyphs': n}


if __name__ == '__main__':
    d = open(sys.argv[1], 'rb').read()
    h, tags = parse(d)
    print(h[:3], h[3], len(tags), 'tags')
    from collections import Counter
    print(Counter(NAMES.get(c, c) for c, _ in tags))
    for c, b in tags:
        if c == 75:
            print('DefineFont3', font3_info(b), len(b))
        elif c in (1004, 88, 1001, 1000, 56, 73):
            print(NAMES.get(c), len(b), b[:60])
