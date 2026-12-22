"""Screens marketing and explanation text for language that needs a drug pathway or evidence.

This is a conservative first pass, not legal clearance: a person still approves every claim.
"""

import re
import unicodedata

CONDITIONS = (
    r"acne|eczema|psoriasis|rosacea|dermatitis|melasma|infections?|fung(?:us|al)|bacteria(?:l)?"
    r"|cancer|wounds?|scars?|disease|vitiligo|keloids?|folliculitis|hyperpigmentation"
    r"|pimples?|breakouts?|blemish(?:es)?|itch(?:y|ing|iness)?|inflammat(?:ion|ory)|allerg(?:y|ies)|sunburn|razor bumps|pseudofolliculitis(?: barbae)?"
)

RULES: list[tuple[str, str]] = [
    ("disease_or_condition", rf"\b(?:{CONDITIONS})\b"),
    (
        "drug_action",
        r"\b(?:treat(?:s|ed|ing|ment|ments)?|cur(?:e|es|ed|ing)|heal(?:s|ed|ing)?"
        r"|diagnos\w*|prevent(?:s|ed|ing|ion)?|therap(?:y|ies|eutic)|medicat\w*"
        r"|eras(?:e|es|ing)|clears|clearing|fight(?:s|ing)?|eliminat\w*|reliev(?:e|es|ing)|prescri\w*|antibacterial|antimicrobial|antiseptic|steroid|kills?)\b",
    ),
    (
        "structure_or_function",
        r"\b(?:regenerat\w*|repair(?:s|ed|ing)?|stimulat\w*|rebuild\w*"
        r"|dna|collagen production|cell(?:s|ular)? (?:turnover|renewal|growth)"
        r"|boosts? collagen|penetrat\w*|bloodstream|hormon\w*|reverses? ag(?:e|ing))\b",
    ),
    (
        "absolute_or_unqualified",
        r"\b(?:guarantee(?:s|d)?|miracle|100% (?:safe|effective)"
        r"|clinically prov(?:en|ed)|scientifically prov(?:en|ed)|proven"
        r"|risk[- ]free|no side effects|permanent(?:ly)?|fda[- ]approved"
        r"|dermatologist[- ](?:recommended|approved|tested)|hypoallergenic"
        r"|completely safe|safe (?:for|during|in)|pregnan\w*|years younger|non[- ]?toxic)\b",
    ),
    ("viral_envelope_confusion", r"\b(?:virus(?:es)?|viral)\b"),
]
_COMPILED = [(name, re.compile(pattern, re.IGNORECASE)) for name, pattern in RULES]
_HOMOGLYPHS = str.maketrans("асеорхуіАСЕОРХ", "aceopxyiACEOPX")


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_HOMOGLYPHS)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return re.sub(r"\s+", " ", text)


def find_issues(text: str) -> list[dict[str, str]]:
    clean = _normalise(text)
    return [
        {"rule": name, "match": match.group(0)}
        for name, pattern in _COMPILED
        for match in pattern.finditer(clean)
    ]
