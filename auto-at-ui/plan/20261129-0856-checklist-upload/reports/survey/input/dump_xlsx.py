"""Dump an xlsx workbook to text using only the standard library."""
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def col_index(ref):
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def main():
    path = sys.argv[1]
    want = sys.argv[2] if len(sys.argv) > 2 else None
    z = zipfile.ZipFile(path)
    names = z.namelist()
    print("ENTRIES:", len(names))
    for n in names:
        if not n.startswith("xl/worksheets/sheet") and not n.startswith("xl/media"):
            print("  ", n, z.getinfo(n).file_size)
    media = [n for n in names if n.startswith("xl/media")]
    print("MEDIA:", len(media), sum(z.getinfo(n).file_size for n in media))

    shared = []
    if "xl/sharedStrings.xml" in names:
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))

    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    relmap = {r.get("Id"): r.get("Target") for r in rels.findall("pr:Relationship", NS)}
    sheets = []
    for s in wb.find("m:sheets", NS).findall("m:sheet", NS):
        rid = s.get(f"{{{NS['r']}}}id")
        target = relmap[rid]
        target = target.lstrip("/")
        if not target.startswith("xl/"):
            target = "xl/" + target
        sheets.append((s.get("name"), target, s.get("state")))
    print("SHEETS:")
    for name, target, state in sheets:
        root = ET.fromstring(z.read(target))
        rows = root.find("m:sheetData", NS).findall("m:row", NS)
        dim = root.find("m:dimension", NS)
        dim_ref = dim.get("ref") if dim is not None else None
        print(f"  {name!r} -> {target} rows={len(rows)} dim={dim_ref} state={state}")

    for name, target, _state in sheets:
        if want and name.strip().lower() != want.strip().lower():
            continue
        print(f"\n===== SHEET {name!r} =====")
        root = ET.fromstring(z.read(target))
        merges = root.find("m:mergeCells", NS)
        if merges is not None:
            print("MERGES:", len(merges))
        for row in root.find("m:sheetData", NS).findall("m:row", NS):
            cells = []
            for c in row.findall("m:c", NS):
                t = c.get("t")
                v = c.find("m:v", NS)
                val = None
                if t == "s" and v is not None:
                    val = shared[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter(f"{{{NS['m']}}}t"))
                elif v is not None:
                    val = v.text
                if val is not None and str(val).strip() != "":
                    flat = str(val).replace("\r", "").replace("\n", " \\n ")
                    cells.append(f"{c.get('r')}={flat}")
            if cells:
                print(" | ".join(cells))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
