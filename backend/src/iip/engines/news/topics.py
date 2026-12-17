"""Argomenti della piattaforma a partire dalle categorie della fonte (ADR 0035).

Solo le categorie ufficiali (item dell'8-K) danno un argomento senza AI. Le notizie delle
testate restano "da classificare" finche' la classificazione AI (passo N.3) non le legge.
"""

from __future__ import annotations

from iip.dal.news import NewsItem

TOPICS: dict[str, str] = {
    "risultati": "Risultati",
    "comunicazione": "Comunicazione al mercato",
    "acquisizioni": "Acquisizioni e cessioni",
    "accordi": "Accordi rilevanti",
    "dirigenti": "Dirigenti e consiglio",
    "finanziamento": "Debito e nuove azioni",
    "azionisti": "Azionisti e statuto",
    "contabilita": "Contabilita' e revisione",
    "ristrutturazione": "Ristrutturazioni e crisi",
    "legale": "Legale e sicurezza",
    "altro": "Altri eventi",
    # Solo dalla classificazione AI delle notizie delle testate (ADR 0038).
    "prodotti": "Prodotti, clienti e attivita'",
    "analisti": "Giudizi degli analisti",
    "settore": "Settore, concorrenti ed economia",
    "prezzo": "Commento sull'andamento del titolo",
    "da_classificare": "Da classificare",
}

# Argomenti che la classificazione AI puo' assegnare a una notizia delle testate.
AI_TOPICS = [
    "risultati",
    "comunicazione",
    "acquisizioni",
    "accordi",
    "dirigenti",
    "finanziamento",
    "azionisti",
    "contabilita",
    "ristrutturazione",
    "legale",
    "prodotti",
    "analisti",
    "settore",
    "prezzo",
    "altro",
]

ITEM_TOPICS: dict[str, str] = {
    "1.01": "accordi",
    "1.02": "accordi",
    "1.03": "ristrutturazione",
    "1.04": "legale",
    "1.05": "legale",
    "2.01": "acquisizioni",
    "2.02": "risultati",
    "2.03": "finanziamento",
    "2.04": "finanziamento",
    "2.05": "ristrutturazione",
    "2.06": "contabilita",
    "3.01": "azionisti",
    "3.02": "finanziamento",
    "3.03": "azionisti",
    "4.01": "contabilita",
    "4.02": "contabilita",
    "5.01": "acquisizioni",
    "5.02": "dirigenti",
    "5.03": "azionisti",
    "5.07": "azionisti",
    "5.08": "azionisti",
    "7.01": "comunicazione",
    "8.01": "altro",
}

# Quando un 8-K ha piu' item, l'argomento principale e' il primo di questo elenco.
PRIORITY = [
    "risultati",
    "acquisizioni",
    "ristrutturazione",
    "contabilita",
    "dirigenti",
    "accordi",
    "finanziamento",
    "legale",
    "azionisti",
    "comunicazione",
    "altro",
]


def official_topics(categories: list[str]) -> list[str]:
    """Argomenti dagli item di 8-K/6-K ('8-K:2.02') e dagli avvisi NT; vuoto se la fonte
    non e' ufficiale."""
    out: set[str] = set()
    official = False
    for c in categories:
        form, _, item = c.partition(":")
        if form.startswith("NT "):  # avviso di ritardo nei conti (ADR 0067)
            official = True
            out.add("contabilita")
            continue
        if form not in ("8-K", "6-K"):
            continue
        official = True
        if form == "6-K":
            out.add("comunicazione")
        elif item and item != "9.01":
            out.add(ITEM_TOPICS.get(item, "altro"))
    if official and not out:
        out.add("altro")
    return [t for t in PRIORITY if t in out]


def main_topic(item: NewsItem) -> str:
    topics = official_topics(item.categories)
    return topics[0] if topics else "da_classificare"
