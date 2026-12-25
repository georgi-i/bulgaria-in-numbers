#!/usr/bin/env python3
"""Build data/vehicles.js from the Ministry of Interior (МВР) open-data export.

Usage:  python3 scripts/update_mvr.py <export.zip | folder with the CSV files> [--date YYYY-MM-DD]

The export is the "Регистрирани ППС" dataset on data.egov.bg (zip with ~22 CSV files).
Used files:
   4-...-po-kategoriya-marka-vzrast-i-oblast   categories, brands, age, cars per region
   5-...-po-kategoriya-eko-kategoriya-i-energien-iztochnik   fuel and Euro class of cars
   7-...-po-kategoriya-i-vzrast               first registrations this year by vehicle age
  12-...-po-vid-marka-model-i-oblasti          the same registrations by vehicle type (to single out cars)
  22-...-po-klas-na-khibridnoelektrichesko     plug-in hybrids among first registrations
  20-...-po-oblasti-i-vid-gorivo               first registrations this year per region (new/used, electric, hybrid)
"""
import argparse
import csv
import io
import json
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from car_models import family

OUT = Path(__file__).resolve().parent.parent / "data" / "vehicles.js"
REGION = {"СОФИЯ-ГРАД": "СОФИЯ", "СОФИЯ-ОКРЪГ": "СОФИЙСКА"}
REGIONS = {
    "БЛАГОЕВГРАД", "БУРГАС", "ВАРНА", "ВЕЛИКО ТЪРНОВО", "ВИДИН", "ВРАЦА", "ГАБРОВО", "ДОБРИЧ",
    "КЪРДЖАЛИ", "КЮСТЕНДИЛ", "ЛОВЕЧ", "МОНТАНА", "ПАЗАРДЖИК", "ПЕРНИК", "ПЛЕВЕН", "ПЛОВДИВ",
    "РАЗГРАД", "РУСЕ", "СИЛИСТРА", "СЛИВЕН", "СМОЛЯН", "СОФИЙСКА", "СОФИЯ", "СТАРА ЗАГОРА",
    "ТЪРГОВИЩЕ", "ХАСКОВО", "ШУМЕН", "ЯМБОЛ",
}
AGE_COLS = ["0-5 год.", "6-10 год.", "11-15 год.", "15-20 год.", "над 20 год."]

# vehicle category groups: id, bg, en, matcher
CATEGORIES = [
    ("M1", "Леки автомобили", "Passenger cars", lambda c: c == "M1"),
    ("N1", "Лекотоварни до 3,5 т", "Vans up to 3.5 t", lambda c: c == "N1"),
    ("N2", "Камиони 3,5–12 т", "Trucks 3.5–12 t", lambda c: c == "N2"),
    ("N3", "Тежкотоварни над 12 т", "Heavy trucks over 12 t", lambda c: c == "N3"),
    ("M2", "Микробуси", "Minibuses", lambda c: c == "M2"),
    ("M3", "Автобуси", "Buses", lambda c: c == "M3"),
    ("L3", "Мотоциклети", "Motorcycles", lambda c: c.startswith("L3")),
    ("L1", "Мопеди", "Mopeds", lambda c: c.startswith("L1")),
    ("O", "Ремаркета", "Trailers", lambda c: c.startswith("O")),
    ("T", "Трактори", "Tractors", lambda c: c == "T"),
]

FUEL_GROUPS = [  # id, bg, en, matcher on the fuel string
    ("diesel", "Дизел", "Diesel", lambda f: f in ("ДИЗЕЛ", "ДИЗЕЛ/БИОДИЗЕЛ")),
    ("petrol", "Бензин", "Petrol", lambda f: f == "БЕНЗИН"),
    ("lpg", "Бензин и газ", "Petrol + LPG/CNG", lambda f: "ГАЗ" in f and "ЕЛЕКТРИЧЕСТВО" not in f),
    ("hybrid", "Хибрид", "Hybrid", lambda f: "ЕЛЕКТРИЧЕСТВО" in f and "ВОДОРОД" not in f),
    ("electric", "Електрически", "Electric", lambda f: f == "ЕЛЕКТРОДВИГАТЕЛ"),
]
EURO_GROUPS = [
    ("euro6", "Евро 6 и 7", "Euro 6–7", lambda e: re.match(r"ЕВРО (6|7|VI)", e)),
    ("euro5", "Евро 5", "Euro 5", lambda e: re.match(r"ЕВРО (5|V\b|V )", e)),
    ("euro4", "Евро 4", "Euro 4", lambda e: re.match(r"ЕВРО (4|IV)", e)),
    ("euro3", "Евро 3 и по-ниска", "Euro 3 or lower", lambda e: re.match(r"ЕВРО (0|1|2|3|I|II|III)\b", e)),
]


def open_csvs(src):
    src = Path(src)
    if src.is_dir():
        files = {p.name: p.read_bytes() for p in src.glob("*.csv")}
    else:
        with zipfile.ZipFile(src) as z:
            files = {Path(n).name: z.read(n) for n in z.namelist() if n.endswith(".csv")}

    def get(prefix):
        name = next(n for n in files if n.startswith(prefix + "-"))
        return csv.DictReader(io.StringIO(files[name].decode("utf-8-sig")))
    return get


def region(name):
    r = REGION.get(name, name)
    return r if r in REGIONS else None


CAR = "ЛЕК АВТОМОБИЛ"


def electric(get):
    """Battery-electric vehicles: the whole fleet by type, and this year's first registrations of cars.

    File 20 has fuel but no vehicle type, file 12 has the type but no fuel. They share brand + model,
    so electric registrations of a model are split by that model's share of passenger cars.
    Nearly all models are cars only or vans only, so the result is exact to about 2%.
    """
    fleet, total = Counter(), Counter()
    group = lambda c: ("cars" if c == "M1" else "vans" if c.startswith("N") else "buses" if c in ("M2", "M3")
                       else "light" if c.startswith("L") else None)
    for row in get("5"):
        g = group(row["КАТЕГОРИЯ"])
        if g:
            total[g] += int(row["БРОЙ"])
            if row["ВИД ГОРИВО"] == "ЕЛЕКТРОДВИГАТЕЛ":
                fleet[g] += int(row["БРОЙ"])

    side = ("-нови", "-употр.")
    kinds = defaultdict(lambda: [Counter(), Counter()])
    cars = [0, 0]
    reg = {r: {"ev": [0.0, 0.0], "cars": [0, 0]} for r in REGIONS}
    for row in get("12"):
        if row["ВИД МПС"] in ("ОБЩО", ""):
            continue
        for j, sfx in enumerate(side):
            n = int(row["общо" + sfx] or 0)
            kinds[row["МАРКА"], row["МОДЕЛ"]][j][row["ВИД МПС"]] += n
            if row["ВИД МПС"] == CAR:
                cars[j] += n
                for col, v in row.items():
                    r = region(col[:-len(sfx)]) if col.endswith(sfx) else None
                    if r:
                        reg[r]["cars"][j] += int(v or 0)

    brands, models = defaultdict(lambda: [0.0, 0.0]), defaultdict(lambda: [0.0, 0.0])
    ev = [0.0, 0.0]
    for row in get("20"):
        r = region(row["РЕГИОН"])
        if not r:
            continue
        for j, sfx in enumerate(side):
            n = int(row["ЕЛЕКТРОДВИГАТЕЛ" + sfx] or 0)
            by_kind = kinds[row["МАРКА"], row["МОДЕЛ"]][j]
            if not n or not sum(by_kind.values()):
                continue
            x = n * by_kind[CAR] / sum(by_kind.values())
            key = row["МАРКА"], family(row["МАРКА"], row["МОДЕЛ"])
            for acc in (ev, brands[row["МАРКА"]], models[key], reg[r]["ev"]):
                acc[j] += x
    ints = lambda v: [round(x) for x in v]
    top = lambda d: [{"name": k, "n": ints(v)} for k, v in sorted(d.items(), key=lambda kv: -sum(kv[1]))[:10]]
    top_brands = top(brands)
    for b in top_brands:  # the three leading models of each brand
        b["models"] = top({m: v for (brand, m), v in models.items() if brand == b["name"]})[:3]
    # the same registrations for cars of every fuel
    all_cars = defaultdict(lambda: [0, 0])
    for (brand, model), k in kinds.items():
        for j in (0, 1):
            all_cars[brand, family(brand, model)][j] += k[j][CAR]
    ranked = lambda d: [{"brand": m["name"][0], "name": m["name"][1], "n": m["n"]} for m in top(d)]
    plug_in = sum(int(row["БРОЙ"]) for row in get("22") if row["КЛАС ХИБРИД"] == "OVC-HEV")
    return {
        "fleet": {g: [fleet[g], total[g]] for g in ("cars", "vans", "buses", "light")},
        "cars": cars, "ev": ints(ev), "brands": top_brands, "models": ranked(models), "car_models": ranked(all_cars), "plug_in": plug_in,
        "regions": {k: {"ev": ints(v["ev"]), "cars": v["cars"]} for k, v in reg.items()},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("--date", required=True, help="reference date of the export, e.g. 2026-11-01")
    a = ap.parse_args()
    get = open_csvs(a.source)

    cats = {c[0]: [0] * 6 for c in CATEGORIES}  # 5 age groups + total
    brands = defaultdict(lambda: [0] * 6)
    reg = {r: {"cars": 0, "cars_age": [0] * 5} for r in REGIONS}
    for row in get("4"):
        c = row["КАГЕТОРИЯ"]
        if c == "ОБЩО":
            continue
        vals = [int(row[k]) for k in AGE_COLS] + [int(row["ВСИЧКО"])]
        for cid, *_ , match in CATEGORIES:
            if match(c):
                cats[cid] = [x + y for x, y in zip(cats[cid], vals)]
        if c == "M1":
            brands[row["МАРКА"]] = [x + y for x, y in zip(brands[row["МАРКА"]], vals)]
            r = region(row["РЕГИОН"])
            if r:
                reg[r]["cars"] += vals[5]
                reg[r]["cars_age"] = [x + y for x, y in zip(reg[r]["cars_age"], vals[:5])]

    fuel, euro = Counter(), Counter()
    for row in get("5"):
        if row["КАТЕГОРИЯ"] != "M1":
            continue
        n = int(row["БРОЙ"])
        f = next((g[0] for g in FUEL_GROUPS if g[3](row["ВИД ГОРИВО"])), "other")
        e = next((g[0] for g in EURO_GROUPS if g[3](row["ЕКО КАТЕГОРИЯ"])), "unknown")
        fuel[f] += n
        euro[e] += n

    first_age, year = Counter(), None
    for row in get("7"):
        if row["ГОДИНА"].isdigit():
            year = row["ГОДИНА"]
            first_age[row["ВЪЗРАСТ"]] += int(row["БРОЙ"])
    age_order = ["до 6 мес.", "над 6 мес. до 5 год.", "над 5 год. до 10 год.", "над 10 год."]

    for r in reg.values():
        r.update(electric=0, hybrid=0, new=0, all=0)
    for row in get("20"):  # first registrations during the current year
        r = region(row["РЕГИОН"])
        if not r:
            continue
        g = lambda k: int(row.get(k + "-нови", 0) or 0) + int(row.get(k + "-употр.", 0) or 0)
        reg[r]["electric"] += g("ЕЛЕКТРОДВИГАТЕЛ")
        reg[r]["hybrid"] += sum(g(k[:-5]) for k in row if k.endswith("-нови") and "ЕЛЕКТРИЧЕСТВО" in k and "ВОДОРОД" not in k)
        reg[r]["new"] += int(row["общо-нови"])
        reg[r]["all"] += int(row["общо-нови"]) + int(row["общо-употр."])

    top = sorted(brands.items(), key=lambda kv: -kv[1][5])[:35]

    # Keep every earlier export as a small snapshot. The site compares with the OLDEST one
    # ("previous", the baseline) and also shows the change since the most recent one.
    snapshots = {}
    if OUT.exists():
        text = OUT.read_text(encoding="utf-8")
        old = json.loads(text[text.index("{"):text.rstrip().rstrip(";").rindex("}") + 1])
        snapshots = old.get("snapshots") or {}
        if old.get("previous"):
            snapshots.setdefault(old["previous"]["date"], old["previous"])
        if old.get("date") != a.date:
            snapshots[old["date"]] = {
                "date": old["date"],
                "categories": {c["id"]: c["total"] for c in old["categories"]},
                "m1_age": next(c["age"] for c in old["categories"] if c["id"] == "M1"),
                "brands": {b["name"]: b["total"] for b in old["brands"]},
                "regions": {k: r["cars"] for k, r in old["regions"].items()},
                "electric": next(f["n"] for f in old["fuel"] if f["id"] == "electric"),
            }
    snapshots = {d: snapshots[d] for d in sorted(snapshots) if d < a.date}
    previous = snapshots[min(snapshots)] if snapshots else None
    payload = {
        "date": a.date,
        "categories": [{"id": c[0], "bg": c[1], "en": c[2], "total": cats[c[0]][5], "age": cats[c[0]][:5]} for c in CATEGORIES],
        "brands": [{"name": n, "total": v[5], "age": v[:5]} for n, v in top],
        "fuel": [{"id": g[0], "bg": g[1], "en": g[2], "n": fuel[g[0]]} for g in FUEL_GROUPS]
                + [{"id": "other", "bg": "Друго", "en": "Other", "n": fuel["other"]}],
        "euro": [{"id": g[0], "bg": g[1], "en": g[2], "n": euro[g[0]]} for g in EURO_GROUPS]
                + [{"id": "unknown", "bg": "Без данни", "en": "No data", "n": euro["unknown"]}],
        "first_reg": {"year": year, "age": [first_age[k] for k in age_order]},
        "regions": reg,
        "electric": electric(get),
        "previous": previous,
        "snapshots": snapshots,
    }
    OUT.write_text(
        "// Generated by scripts/update_mvr.py from the МВР open-data export — do not edit by hand.\n"
        "// age = [0–5, 6–10, 11–15, 16–20, 20+ years]; regions.*: cars = M1, electric/hybrid/new/all = all vehicle types\n"
        "// electric: fleet.* = [electric, all]; cars, ev, brands, models, regions = [new, used] first registrations of cars\n"
        "window.VEHICLES = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    print(f"Wrote {OUT}: M1={cats['M1'][5]:,}, regions={sum(r['cars'] for r in reg.values()):,}")


if __name__ == "__main__":
    main()
