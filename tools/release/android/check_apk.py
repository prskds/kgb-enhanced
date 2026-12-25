"""python check_apk.py FILE.apk: does any compiled part of the APK call a function that no part has?

Such a part cannot be loaded on the phone. Functions of Android's own libraries are told apart by
the libraries' names (libc, libm, ...): only what a pygame part misses of pygame is an error."""
import io
import struct
import sys
import tarfile
import zipfile


def symbols(data):
    """(defined, missing) names in a 64-bit little-endian ELF library's dynamic symbol table."""
    at, size, count = (struct.unpack_from("<Q", data, 0x28)[0],) + struct.unpack_from("<HH", data, 0x3A)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, at + i * size) for i in range(count)]
    defined, missing = set(), set()
    for s in sections:
        if s[1] != 11:                      # SHT_DYNSYM
            continue
        names = sections[s[6]][4]
        for p in range(s[4], s[4] + s[5], 24):
            name, info, _other, section = struct.unpack_from("<IBBH", data, p)
            text = data[names + name:data.index(b"\0", names + name)].decode()
            if text and section:
                defined.add(text)
            elif text and info >> 4 != 2:    # a weak one may be missing
                missing.add(text)
    return defined, missing


def main(path):
    parts = {}
    with zipfile.ZipFile(path) as apk:
        for name in apk.namelist():
            if name.startswith("lib/") and name.endswith(".so"):
                data = apk.read(name)
                if data[:2] == b"\x1f\x8b":  # libpybundle.so: Python's modules, packed
                    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
                        for m in tar.getmembers():
                            if m.name.endswith(".so"):
                                parts[m.name] = tar.extractfile(m).read()
                else:
                    parts[name] = data
    tables = {n: symbols(d) for n, d in parts.items() if d[:4] == b"\x7fELF"}
    have = set().union(*(d for d, _ in tables.values()))
    bad = 0
    for name, (_, missing) in sorted(tables.items()):
        lost = sorted(missing - have)
        ours = [s for s in lost if "pygame" in name and
                ("sse2" in s or "avx2" in s or s.startswith(("pg", "Py", "_Py", "SDL", "IMG", "TTF", "Mix")))]
        if "pygame" in name and "-v" in sys.argv:
            print(name.rsplit("/", 1)[-1], lost)
        if ours:
            bad += 1
            print("MISSING in", name, ours)
    print(len(tables), "parts checked,", bad, "cannot be loaded")
    return bad or not any("pygame" in n for n in tables)


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1]) else 0)
