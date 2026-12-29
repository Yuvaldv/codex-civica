"""Which collection a text belongs to. The source does not say, so its title does, in its own word: Bekanntmachung, Anordnung, Erlass …"""
from __future__ import annotations

import re

# Texts called "…ordnung" may be either. Placed by their own words ("Dieses Gesetz", "verordnet") or by the acts that
# the source names for them; one that says neither, such as the Prisenordnung, stays an "Ordnung".
LAWS_CALLED_ORDNUNG = set("""ao_1977 b_o bapo bho bnoto brao bt_o fgo gbo gewo h_feo h_fevfo hwwahlo inso patanwo rvo schrego stpo
    vwgo wbo wdo_2025 zpo""".split())
REGULATIONS_CALLED_ORDNUNG = set("""_appro_2002 aappo binschstro_2012 bpersvwo bwo_1985 cscgkosto ebo esbo eso_1959 euwo_1988
    fahrschausbo_2012 gerpr_swo go__1982 gop got_2022 goz_1987 grdstvv logapro luftbo luftvo_2015 luftvzo mitbestgwo_1_2002
    mitbestgwo_2_2002 mitbestgwo_3_2002 montanmitbestgerggwo_2005 psychthappro rheinlotso schwbwo seeschstro_1971 stbapo_2022
    stgebo_2011 stvo_2013 stvzo_2012 svwo_1997 zappro zhg_10pro""".split())
_KIND = re.compile(
    r"\b[\w§/-]*?(verordnung|gesetzbuch|gesetz|bekanntmachung|anordnung|geschäftsordnung|hausordnung|satzung|erla(?:ss|ß)|"
    r"richtlinie|abkommen|vertrag|vereinbarung|beschlu(?:ss|ß)|protokoll|proklamation|ordnung|bestimmung|statut)(?:en|es|s|e|n)?\b", re.I)
_LABEL = {
    "verordnung": "Verordnung", "gesetz": "Gesetz", "gesetzbuch": "Gesetz", "bekanntmachung": "Bekanntmachung", "anordnung": "Anordnung",
    "geschäftsordnung": "Geschäftsordnung", "hausordnung": "Hausordnung", "satzung": "Satzung", "erlass": "Erlass", "erlaß": "Erlass",
    "richtlinie": "Richtlinie", "abkommen": "Abkommen", "vertrag": "Vertrag", "vereinbarung": "Vereinbarung", "beschluss": "Beschluss",
    "beschluß": "Beschluss", "protokoll": "Protokoll", "proklamation": "Proklamation", "bestimmung": "Bestimmungen", "statut": "Statut",
}


def kind_of(ident: str, title: str) -> tuple[str, str]:
    m = _KIND.search(re.sub(r"\([^)]*\)", "", title))
    word = m[1].lower() if m else ""
    if word == "ordnung":
        if ident in LAWS_CALLED_ORDNUNG:
            return "laws", "Gesetz"
        if ident in REGULATIONS_CALLED_ORDNUNG:
            return "regulations", "Verordnung"
        return "notices", "Ordnung"
    label = _LABEL.get(word, "Sonstiges")
    return {"Gesetz": "laws", "Verordnung": "regulations"}.get(label, "notices"), label
