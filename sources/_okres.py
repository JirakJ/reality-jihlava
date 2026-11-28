"""Obce of okres Jihlava (123, ČSÚ), for sources that cannot filter by district."""
import re

OBCE = frozenset(s.casefold() for s in (
    "Arnolec", "Batelov", "Bohuslavice", "Borovná", "Boršov", "Brtnice", "Brtnička",
    "Brzkov", "Bílý Kámen", "Bítovčice", "Cejle", "Cerekvička-Rosice", "Dlouhá Brtnice",
    "Dobronín", "Dobroutov", "Dolní Cerekev", "Dolní Vilímeč", "Doupě", "Dudín",
    "Dušejov", "Dvorce", "Dyjice", "Hladov", "Hodice", "Hojkov", "Horní Dubenky",
    "Horní Myslová", "Hostětice", "Hrutov", "Hubenov", "Hybrálec", "Jamné", "Jersín",
    "Jezdovice", "Ježená", "Jihlava", "Jihlávka", "Jindřichovice", "Kalhov", "Kaliště",
    "Kamenice", "Kamenná", "Klatovec", "Knínice", "Kněžice", "Kostelec",
    "Kostelní Myslová", "Kozlov", "Krahulčí", "Krasonice", "Lhotka", "Luka nad Jihlavou",
    "Malý Beranov", "Markvartice", "Milíčov", "Mirošov", "Mrákotín", "Mysletice",
    "Mysliboř", "Měšín", "Nadějov", "Nevcehle", "Nová Říše", "Olšany", "Olší", "Opatov",
    "Otín", "Ořechov", "Panenská Rozsíčka", "Panské Dubenky", "Pavlov", "Plandry",
    "Polná", "Puklice", "Radkov", "Rantířov", "Rančířov", "Rohozná", "Rozseč", "Rybné",
    "Růžená", "Sedlatice", "Sedlejov", "Smrčná", "Stará Říše", "Stonařov",
    "Strachoňovice", "Stáj", "Střítež", "Suchá", "Svojkovice", "Telč", "Třeštice",
    "Třešť", "Urbanov", "Vanov", "Vanůvek", "Velký Beranov", "Volevčice",
    "Vyskytná nad Jihlavou", "Vysoké Studnice", "Vystrčenovice", "Vápovice", "Vílanec",
    "Větrný Jeníkov", "Věžnice", "Věžnička", "Zadní Vydří", "Zbilidy", "Zbinohy",
    "Zdeňkov", "Zhoř", "Zvolenovice", "Záborná", "Ústí", "Černíč", "Čížov", "Řásná",
    "Řídelov", "Šimanov", "Švábov", "Žatec", "Ždírec",
))

RE_PART = re.compile(r"\s+[-–]\s+")


def split_city(loc):
    """'Jihlava – Horní Kosov' -> ('Jihlava', 'Horní Kosov'); 'Telč' -> ('Telč', None)."""
    parts = RE_PART.split((loc or "").strip(), maxsplit=1)
    city = parts[0].strip() or None
    return city, (parts[1].strip() or None) if len(parts) > 1 else None


def in_okres(city):
    return bool(city) and city.casefold() in OBCE
