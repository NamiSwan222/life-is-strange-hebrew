"""Pure-Python LZO1X decompressor (enough for UE3 packages) and UE3 package decompression.

    python tools/lzo.py <in.upk> <out.upk>   -> writes the fully decompressed package (compression flags cleared)
"""
import struct, sys


def lzo1x_decompress(src, out_len):
    out = bytearray()
    ip = 0
    n = len(src)

    def length(t, base):
        nonlocal ip
        if t:
            return t
        z = 0
        while src[ip] == 0:
            z += 255
            ip += 1
        v = z + base + 0 + src[ip]
        ip += 1
        return v

    def copy_match(dist, ln):
        start = len(out) - dist
        if start < 0:
            raise ValueError('lzo: bad distance')
        for k in range(ln):
            out.append(out[start + k])

    t = src[ip]
    state = 0
    if t > 17:
        ip += 1
        t -= 17
        out += src[ip:ip + t]; ip += t
        state = 4 if t >= 4 else t
    while True:
        t = src[ip]; ip += 1
        if t < 16:
            if state == 0:
                # literal run
                ln = length(t, 15) if t == 0 else t
                ln += 3
                out += src[ip:ip + ln]; ip += ln
                state = 4
                continue
            elif state < 4:
                # 2-byte match, distance up to 1 KiB
                dist = (t >> 2) + (src[ip] << 2) + 1; ip += 1
                copy_match(dist, 2)
                s = t & 3
            else:
                dist = (t >> 2) + (src[ip] << 2) + 2049; ip += 1
                copy_match(dist, 3)
                s = t & 3
        elif t >= 64:
            dist = ((t >> 2) & 7) + (src[ip] << 3) + 1; ip += 1
            ln = (t >> 5) + 1
            copy_match(dist, ln)
            s = t & 3
        elif t >= 32:
            ln = length(t & 31, 31) + 2
            v = src[ip] | (src[ip + 1] << 8); ip += 2
            dist = (v >> 2) + 1
            copy_match(dist, ln)
            s = v & 3
        else:
            ln = length(t & 7, 7) + 2
            v = src[ip] | (src[ip + 1] << 8); ip += 2
            dist = ((t & 8) << 11) + (v >> 2)
            if dist == 0:
                break  # end of stream
            dist += 16384
            copy_match(dist, ln)
            s = v & 3
        if s:
            out += src[ip:ip + s]; ip += s
        state = s
    if len(out) != out_len:
        raise ValueError(f'lzo: got {len(out)} want {out_len}')
    return bytes(out)


def decompress_chunk(d, off):
    tag, block, csize, usize = struct.unpack_from('<IIII', d, off)
    assert tag == 0x9E2A83C1
    p = off + 16
    blocks = []
    got = 0
    while got < usize:
        c, u = struct.unpack_from('<II', d, p); p += 8
        blocks.append((c, u)); got += u
    out = bytearray()
    for c, u in blocks:
        out += lzo1x_decompress(d[p:p + c], u)
        p += c
    return bytes(out)


def decompress_package(d):
    """Returns (decompressed bytes, flags_pos)."""
    p = 12
    n = struct.unpack_from('<i', d, p)[0]; p += 4
    p += n if n >= 0 else -n * 2
    flags_pos = p
    p += 4 + 24 + 4 * 3  # flags, name/exp/imp counts+offs, depends, (licensee extra 2 ints)
    # find compression flags + chunk count: scan for the standard layout after generations
    # layout here: guid(16) gencount(4) gens(12 each) engine(4) cooker(4) compflags(4) chunkcount(4) chunks
    q = flags_pos + 4 + 24
    # LiS: depends, importexportguids?, thumbnails? -> 5 ints before guid (found by inspection)
    q += 5 * 4
    q += 16
    gens = struct.unpack_from('<i', d, q)[0]; q += 4 + gens * 12
    q += 8
    comp_pos = q
    cflags, nchunks = struct.unpack_from('<II', d, q); q += 8
    chunks = [struct.unpack_from('<IIII', d, q + i * 16) for i in range(nchunks)]
    chunks_end = q + nchunks * 16
    out = bytearray(d[:chunks[0][0]]) if chunks else bytearray(d)
    for uo, us, co, cs in chunks:
        assert len(out) == uo, (len(out), uo)
        out += decompress_chunk(d, co)
    # clear compression: flags=0, chunk count=0, drop chunk table (shift header)
    hdr = bytearray(out[:chunks[0][0]])
    struct.pack_into('<II', hdr, comp_pos, 0, 0)
    hdr = hdr[:comp_pos + 8] + hdr[chunks_end:]
    shift = chunks_end - (comp_pos + 8)
    return bytes(hdr), bytes(out[chunks[0][0]:]), shift, chunks


if __name__ == '__main__':
    d = open(sys.argv[1], 'rb').read()
    hdr, body, shift, chunks = decompress_package(d)
    print('chunks', len(chunks), 'header', len(hdr), 'body', len(body), 'shift', shift)
    # raw dump: original header region (with chunk table) + body, so absolute offsets stay valid
    open(sys.argv[2], 'wb').write(d[:chunks[0][0]] + body)
