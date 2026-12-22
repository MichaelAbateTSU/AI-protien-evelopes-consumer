from enum import StrEnum

ALGORITHM_VERSION = "2026.12-1"
POLICY_VERSION = "2026-12-draft"


class AgeRange(StrEnum):
    a18_24 = "18-24"
    a25_34 = "25-34"
    a35_44 = "35-44"
    a45_plus = "45+"


class SkinFeel(StrEnum):
    oily = "oily"
    dry = "dry"
    combination = "combination"
    comfortable = "comfortable"
    unsure = "unsure"


class Texture(StrEnum):
    lightweight = "lightweight"
    medium = "medium"
    rich = "rich"


class TexturePreference(StrEnum):
    lightweight = "lightweight"
    medium = "medium"
    rich = "rich"
    no_preference = "no_preference"


class Category(StrEnum):
    cleanser = "cleanser"
    moisturizer = "moisturizer"
    serum = "serum"
    shave = "shave"


class Goal(StrEnum):
    less_greasy = "less_greasy"
    less_dry = "less_dry"
    even_look = "even_look"
    shave_comfort = "shave_comfort"
    simple_routine = "simple_routine"


class RoutineTime(StrEnum):
    morning = "morning"
    evening = "evening"
    both = "both"


class ShaveFrequency(StrEnum):
    never = "never"
    weekly = "weekly"
    most_days = "most_days"


class Frustration(StrEnum):
    confusing = "confusing"
    too_expensive = "too_expensive"
    greasy_feel = "greasy_feel"
    visible_residue = "visible_residue"
    unused_products = "unused_products"
    none = "none"


class IngredientGroup(StrEnum):
    fragrance = "fragrance"
    animal_derived = "animal_derived"
    silk = "silk"
    soy = "soy"
    milk = "milk"
    fish = "fish"
    wheat = "wheat"
    nut = "nut"
    coconut = "coconut"
    silicone = "silicone"
    drying_alcohol = "drying_alcohol"
    essential_oil = "essential_oil"


class EvidenceLevel(StrEnum):
    finished_product = "finished_product"
    ingredient = "ingredient"
    supplier = "supplier"
    none = "none"


class Encapsulation(StrEnum):
    none = "none"
    protein = "protein"
    lipid = "lipid"
    polysaccharide = "polysaccharide"
    unknown = "unknown"


PROTEIN_SHELL_WORDS = {
    "silk",
    "fibroin",
    "sericin",
    "gelatin",
    "collagen",
    "whey",
    "casein",
    "soy",
    "pea",
    "zein",
    "gliadin",
    "albumin",
    "protein",
    "keratin",
}
NON_PROTEIN_SHELL_WORDS = {
    "agar",
    "alginate",
    "chitosan",
    "cellulose",
    "starch",
    "lipid",
    "lecithin",
    "phospholipid",
    "liposome",
    "wax",
    "silica",
    "polymer",
}


def is_protein_shell(material: str | None) -> bool:
    """A product that merely contains protein, or a liposome, is not a protein envelope."""
    words = set((material or "").lower().replace("-", " ").replace("/", " ").split())
    return bool(words & PROTEIN_SHELL_WORDS) and not words & NON_PROTEIN_SHELL_WORDS


class FeedbackReason(StrEnum):
    great_match = "great_match"
    too_expensive = "too_expensive"
    wrong_texture = "wrong_texture"
    visible_residue = "visible_residue"
    fragrance = "fragrance"
    confusing = "confusing"
    not_needed = "not_needed"
    other = "other"
