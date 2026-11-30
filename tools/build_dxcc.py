"""Build engine/data/dxcc_entities.json from the ARRL DXCC List text file.

Usage: python tools/build_dxcc.py "2019_Current_Deleted.txt"

The ARRL list is the authority for what counts as DXCC: entity code
(same number LoTW and ADIF use), name, continent, zones, and whether
the entity is current or deleted.
"""
import json
import re
import sys
from pathlib import Path

ROW = re.compile(
    r"^\s{2,}(?P<prefix>\S{1,19}?)[*#^]?\s+(?P<name>\S.*?)\s{2,}"
    r"(?P<cont>[A-Z]{2}(?:,[A-Z]{2})*)\s+(?P<itu>\S+)\s+(?P<cq>\S+)\s+(?P<code>\d{3})\s*$"
)

# Renamed since the 2019 edition (ARRL name now used).
RENAMES = {468: "Kingdom of Eswatini"}


def parse(text: str) -> list[dict]:
    out, deleted = [], False
    for line in text.splitlines():
        if line.strip() == "DELETED ENTITIES":
            deleted = True
            continue
        m = ROW.match(line)
        if not m:
            continue
        code = int(m["code"])
        prefix = re.sub(r"\(\d+\)|[*#^]", "", m["prefix"]).strip().strip(",")
        out.append({
            "code": code,
            "name": RENAMES.get(code, m["name"].strip()),
            "prefix": prefix,
            "cont": m["cont"].split(","),
            "itu": m["itu"],
            "cq": m["cq"],
            "deleted": deleted,
        })
    return out


if __name__ == "__main__":
    src = Path(sys.argv[1])
    ents = parse(src.read_text(encoding="latin-1"))
    cur = [e for e in ents if not e["deleted"]]
    dele = [e for e in ents if e["deleted"]]
    codes = [e["code"] for e in ents]
    assert len(codes) == len(set(codes)), "duplicate entity codes"
    print(f"current: {len(cur)}  deleted: {len(dele)}")
    dst = Path(__file__).resolve().parents[1] / "src" / "engine" / "data" / "dxcc_entities.json"
    dst.parent.mkdir(exist_ok=True)
    dst.write_text(json.dumps(sorted(ents, key=lambda e: e["code"]), indent=1), encoding="utf-8")
    print("wrote", dst)
