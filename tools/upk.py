"""Minimal UE3 package (uncompressed) reader: names, imports, exports.

    python tools/upk.py <file.upk> [filter]   -> lists exports (index, class, name, offset, size)
"""
import struct, sys


class Pkg:
    def __init__(self, path):
        self.path = path
        d = self.data = open(path, 'rb').read()
        tag, self.ver, self.lic = struct.unpack_from('<IHH', d, 0)
        assert tag == 0x9E2A83C1, 'not a UE3 package'
        p = 8
        self.header_size = struct.unpack_from('<i', d, p)[0]; p += 4
        n = struct.unpack_from('<i', d, p)[0]; p += 4
        if n < 0:
            p += -n * 2
        else:
            p += n
        self.flags_pos = p
        self.flags = struct.unpack_from('<I', d, p)[0]; p += 4
        self.name_count, self.name_off, self.exp_count, self.exp_off, self.imp_count, self.imp_off = \
            struct.unpack_from('<6i', d, p)
        self.summary_counts_pos = p
        self._names()
        self._imports()
        self._exports()

    def _fstring(self, p):
        n = struct.unpack_from('<i', self.data, p)[0]; p += 4
        if n < 0:
            s = self.data[p:p - n * 2].decode('utf-16-le').rstrip('\0'); p += -n * 2
        else:
            s = self.data[p:p + n].decode('latin-1').rstrip('\0'); p += n
        return s, p

    def _names(self):
        p, self.names = self.name_off, []
        for _ in range(self.name_count):
            s, p = self._fstring(p)
            p += 8  # flags
            self.names.append(s)

    def name(self, idx, num=0):
        s = self.names[idx]
        return f'{s}_{num - 1}' if num else s

    def _imports(self):
        p, self.imports = self.imp_off, []
        for _ in range(self.imp_count):
            cp, cpn, cn, cnn, outer, on, onn = struct.unpack_from('<iiiiiii', self.data, p)
            self.imports.append({'class': self.name(cn, cnn), 'name': self.name(on, onn), 'outer': outer})
            p += 28

    def _exports(self):
        p, self.exports = self.exp_off, []
        d = self.data
        for i in range(self.exp_count):
            start = p
            cls, sup, outer, on, onn, arch = struct.unpack_from('<iiiiii', d, p); p += 24
            p += 8  # object flags
            size, off = struct.unpack_from('<ii', d, p)
            size_pos = p
            p += 8
            p += 4  # export flags
            nc = struct.unpack_from('<i', d, p)[0]; p += 4 + nc * 4
            p += 16 + 4  # guid + package flags
            self.exports.append({'i': i, 'class': self.ref(cls), 'name': self.name(on, onn), 'outer': outer,
                                 'size': size, 'offset': off, 'size_pos': size_pos, 'entry': start})

    def ref(self, r):
        if r > 0:
            return self.name_of_export(r - 1)
        if r < 0:
            return self.imports[-r - 1]['name']
        return 'Class'

    def name_of_export(self, i):
        p = self.exp_off
        # exports may be referenced before fully parsed; parse lazily from list when available
        if hasattr(self, 'exports') and i < len(self.exports):
            return self.exports[i]['name']
        return f'export{i}'


if __name__ == '__main__':
    k = Pkg(sys.argv[1])
    f = sys.argv[2].lower() if len(sys.argv) > 2 else ''
    print('ver', k.ver, 'lic', k.lic, 'names', k.name_count, 'exports', k.exp_count, 'imports', k.imp_count)
    for e in k.exports:
        if f in e['name'].lower() or f in e['class'].lower():
            print(e['i'], e['class'], e['name'], e['offset'], e['size'])
