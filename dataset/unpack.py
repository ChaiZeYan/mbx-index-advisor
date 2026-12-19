"""Unpack the Olist dataset into data/olist/ and check every file against its SHA-256 value.

Run from anywhere:  python dataset/unpack.py
The geolocation file is stored in two parts (upload size limit); they are joined again here.
"""
import hashlib
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "data", "olist")


def main():
    with open(os.path.join(HERE, "SHA256SUMS.txt"), encoding="utf-8") as f:
        sums = [line.split() for line in f if line.strip()]
    os.makedirs(OUT, exist_ok=True)
    bad = 0
    for want, name in sums:
        stem = name[:-4]
        parts = sorted(z for z in os.listdir(HERE) if z.endswith(".zip") and (z == stem + ".zip" or z.startswith(stem + "_part")))
        h = hashlib.sha256()
        with open(os.path.join(OUT, name), "wb") as out:
            for z in parts:
                with zipfile.ZipFile(os.path.join(HERE, z)) as zf:
                    data = zf.read(zf.namelist()[0])
                h.update(data)
                out.write(data)
        ok = h.hexdigest() == want
        bad += not ok
        print("%-45s %s" % (name, "ok" if ok else "DOES NOT MATCH, download it again"))
    print("%d of %d files ready in %s" % (len(sums) - bad, len(sums), OUT))
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
