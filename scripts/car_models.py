"""Turn МВР model names into readable model families.

МВР records every version as its own model in Cyrillic ("ФОЛКСВАГЕН АЙ ДИ 4 ПРО", "ФОЛКСВАГЕН ИД 4 ПРО 150 КВ").
family() merges the versions ("ID.4"), so model rankings are not split between them.
The first matching rule wins; a model without a rule keeps its original name.
"""
import re

RULES = {
    "АУДИ": [
        (r"(РС )?Е ТРОН ГТ", "e-tron GT"), (r"Е ТРОН", "e-tron"),
        (r"(?:РС ?)?С?(?:КУ|К) ?(\d).*ТРОН", r"Q\1 e-tron"), (r"(?:РС ?)?С?(?:КУ|К) ?(\d)", r"Q\1"),
        (r"[АС] ?(\d).*ТРОН", r"A\1 e-tron"), (r"(?:А|С|РС) ?(\d)", r"A\1"),
    ],
    "БИД": [
        (r"СЕ?АЛИОН (\d)", r"Sealion \1"), (r"ДОЛФИН СЪРФ", "Dolphin Surf"), (r"ДОЛФИН", "Dolphin"),
        (r"АТТО (\d)", r"Atto \1"), (r"СЕАЛ У", "Seal U"), (r"СЕАЛ", "Seal"), (r"ТАНГ", "Tang"),
    ],
    "БМВ": [
        (r"ИХ ?([123])\b", r"iX\1"), (r"ИХ", "iX"), (r"(?:И|АЙ) ?(\d)", r"i\1"), (r"Х ?(\d)", r"X\1"),
        (r"(\d) ЕР", r"\1 Series"), (r"М?(\d)\d\d", r"\1 Series"),
    ],
    "ДАЧИЯ": [(r"СПРИНГ", "Spring"), (r"ДЪСТЕР", "Duster"), (r"САНДЕРО", "Sandero"), (r"ЛОГАН", "Logan")],
    "КИА": [
        (r"Е ?В ?(\d)", r"EV\1"), (r"НИРО", "Niro"), (r"СОУЛ", "Soul"), (r"СПОРТИДЖ", "Sportage"),
        (r"(?:ПРО ?|ЕД )?С(?:ИИ|ИЙ|ЕЕ)Д", "Ceed"), (r"СОРЕНТО", "Sorento"),
    ],
    "МЕРЦЕДЕС": [
        (r"(?:АМГ )?ЕКУ([АБЦЕСТВ])", lambda m: "EQ" + "ABCESTV"["АБЦЕСТВ".index(m.group(1))]),
        (r"(?:АМГ )?ГЛЦ", "GLC"), (r"(?:АМГ )?ГЛЕ", "GLE"), (r"(?:АМГ )?ГЛБ", "GLB"), (r"(?:АМГ )?ГЛА", "GLA"),
        (r"(?:АМГ )?ЦЛА", "CLA"), (r"(?:АМГ )?МЛ", "ML"), (r"(?:АМГ )?Ц ?\d", "C-Class"), (r"(?:АМГ )?Е ?\d", "E-Class"),
        (r"(?:АМГ )?С ?\d", "S-Class"), (r"(?:АМГ )?А ?\d", "A-Class"), (r"Б ?\d", "B-Class"), (r"(?:АМГ )?Г ?\d", "G-Class"),
    ],
    "НИСАН": [(r"ЛИЙФ", "Leaf"), (r"КАШКАЙ", "Qashqai"), (r"ДЖУК", "Juke"), (r"МИКРА", "Micra"), (r"АРИЯ", "Ariya")],
    "ОПЕЛ": [(r"КОРСА", "Corsa"), (r"АСТРА", "Astra"), (r"МОКА", "Mokka"), (r"ЗАФИРА", "Zafira"), (r"ИНСИГНИЯ", "Insignia")],
    "ПЕЖО": [(r"(\d{3,4})\b", r"\1")],
    "РЕНО": [
        (r"5\b", "5 E-Tech"), (r"(?:РЕНО )?4\b", "4 E-Tech"), (r"(?:МЕГАН |ГРАНД )?СЦЕНИК", "Scenic"), (r"МЕГАН", "Megane"),
        (r"ЗОЕ", "Zoe"), (r"КЛИО", "Clio"), (r"ТУИНГО", "Twingo"), (r"КАПТЮР", "Captur"),
    ],
    "СИТРОЕН": [(r"Е Ц3 АИРКРОС", "ë-C3 Aircross"), (r"Е Ц3", "ë-C3"), (r"Е Ц4", "ë-C4")],
    "ТЕСЛА": [
        (r"МОДЕЛ И", "Model Y"), (r"МОДЕЛ 3", "Model 3"), (r"МОДЕЛ Х", "Model X"), (r"(?:МОДЕЛ )?С\b", "Model S"),
    ],
    "ТОЙОТА": [
        (r"БЗ", "bZ4X"), (r"Ц ХР", "C-HR"), (r"РАВ ?4", "RAV4"), (r"КОРОЛА ВЕРСО", "Corolla Verso"), (r"КОРОЛА", "Corolla"),
        (r"ЯРИС КРОС", "Yaris Cross"), (r"ЯРИС", "Yaris"), (r"АУРИС", "Auris"), (r"ПРОЕЙС", "Proace"),
    ],
    "ФОЛКСВАГЕН": [
        (r"(?:АЙ\.? ?ДИ|ИД|АЙД)[ .]*БЪЗ", "ID. Buzz"), (r"(?:АЙ\.? ?ДИ|ИД|АЙД)[ .]*(\d)", r"ID.\1"),
        (r"ГОЛФ ПЛЮС", "Golf Plus"), (r"ГОЛФ СПОРТСВАН", "Golf Sportsvan"), (r"ПАСАТ ЦЦ", "Passat CC"), (r"(?:Е )?ГОЛФ", "Golf"), (r"ПАСАТ", "Passat"), (r"ТУРАН", "Touran"),
        (r"ТИГУАН", "Tiguan"), (r"ПОЛО", "Polo"), (r"ШАРАН", "Sharan"), (r"(?:ЪП|УП)\b", "up!"),
    ],
    "ФОРД": [
        (r"МУСТАНГ МАК Е", "Mustang Mach-E"), (r"(?:ФОКУС |ГРАНД )?[ЦС] МАКС", "C-Max/S-Max"), (r"ФОКУС", "Focus"),
        (r"ФИЕСТА", "Fiesta"), (r"КУГА", "Kuga"), (r"ПУМА", "Puma"),
    ],
    "ХЮНДАЙ": [
        (r"КОНА", "Kona"), (r"АЙОНИК ?(\d)", r"Ioniq \1"), (r"АЙОНИК", "Ioniq"), (r"ИНСТЕР", "Inster"), (r"ТУКСОН", "Tucson"),
        (r"И ?Х ?(\d\d)", r"ix\1"), (r"И ?(\d\d)", r"i\1"), (r"САНТА ФЕ", "Santa Fe"),
    ],
    "ШКОДА": [
        (r"ЕНИАК", "Enyaq"), (r"ЕЛРО[ГК]", "Elroq"), (r"ЕПИК", "Epiq"), (r"СИТИГОУ", "Citigo"), (r"ОКТАВИ", "Octavia"),
        (r"КОДИАК", "Kodiaq"), (r"СУПЕРБ", "Superb"), (r"ФАБИЯ", "Fabia"), (r"КАМИК", "Kamiq"),
    ],
}


def family(brand, model):
    name = model[len(brand):].strip() if model.startswith(brand + " ") else model
    for pattern, label in RULES.get(brand, []):
        m = re.match(pattern, name)
        if m:
            return label(m) if callable(label) else m.expand(label)
    return name
