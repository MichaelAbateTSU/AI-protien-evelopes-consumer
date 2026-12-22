# Product catalog format

Import a UTF-8 CSV under **Admin > Catalog**. An import either succeeds completely or changes nothing. Rows are matched by `sku`, so re-importing a file updates products. `data/product_catalog/demo_products.csv` is a complete example.

Separate multiple values in one cell with `|`.

| Column | Values |
|---|---|
| `sku` | Your unique ID |
| `name`, `brand` | Text |
| `category` | `cleanser`, `moisturizer`, `serum`, `shave` |
| `texture` | `lightweight`, `medium`, `rich` |
| `price` | US dollars, such as `18.50` |
| `fragrance_free` | `true` or `false`. Rejected if a fragrance ingredient is listed |
| `skin_feels` | `oily`, `dry`, `combination`, `comfortable` |
| `goals` | `less_greasy`, `less_dry`, `even_look`, `shave_comfort`, `simple_routine` |
| `routine_times` | `morning`, `evening` |
| `ingredients` | The full list from the label |
| `evidence_level` | `finished_product`, `ingredient`, `supplier`, `none` |
| `seller_type` | `affiliate` or `first_party` |
| `affiliate_url` | Required for affiliate products. https only. `{click_id}` is replaced with a reference for matching sales |
| `commission_percent` | Optional. For your records; never used in ranking |
| `source_url` | Where you checked the details |
| `verified_on` | Date you checked, `YYYY-MM-DD` |
| `available` | `true` or `false` |
| `requires_medical_guidance` | `true` removes the product from recommendations |
| `encapsulation` | `none`, `protein`, `lipid`, `polysaccharide`, `unknown` |
| `shell_material` | Required for `protein`, such as `silk fibroin` |

## Ingredients

Every ingredient must exist in `data/product_catalog/ingredients.csv`. Unknown names are rejected, because an ingredient the system does not recognize is one a customer cannot avoid. Add missing ingredients to that file with their groups and aliases, then run `python -m app.seed`.

Groups are what customers choose to avoid (nuts, soy, silk and so on). Check them carefully.

## What counts as a protein envelope

Protein must form the capsule's shell. A product that contains silk or collagen is not encapsulated because of it, and liposomes are lipid-based. The importer enforces this.

## When a product is left out

A product is not recommended if its ingredients, source or check date are missing, its last check was more than 90 days ago, or its encapsulation is `unknown`.

Sunscreens are not supported: they are over-the-counter drugs in the US.
