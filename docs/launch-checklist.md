# Launch checklist

The software is the smaller part of this business. Nothing here can be done by code, and the site should not take real customers until every "Before launch" item is finished.

## Before launch

**Company and legal**
- [ ] Check your employment agreement for outside-business and invention-assignment terms. Keep this project on your own equipment and accounts.
- [ ] Search for trademarks before using a name. "Three or Fewer" is a working title, set in `apps/web/lib/site.ts`.
- [ ] Have a lawyer review `/privacy` and `/terms`. Both are drafts. Ask about state consumer-health-data laws, such as Washington's My Health My Data Act, and automatic-renewal laws if you sell recurring deliveries.
- [ ] Decide how you will answer deletion requests from guests who ordered without an account.

**Catalog**
- [ ] Join affiliate programs and confirm that each allows your type of site.
- [ ] Import real products ([format](catalog.md)). Check every ingredient list, price and link yourself. The demo catalog is fictional and never appears in production.
- [ ] Set a routine for re-checking products. They drop out of recommendations 90 days after their last check.

**Content**
- [ ] Have a cosmetic chemist review the articles in `apps/web/lib/articles.ts`, then set `reviewed`. Unreviewed articles are marked as drafts and hidden from search engines.
- [ ] Collect and review evidence before approving any claim. The five starting claims are only proposals.

**Operations**
- [ ] Choose who reads reaction reports, and how often. Agree with a regulatory adviser which reports must go to the FDA. The system tracks an internal 15-business-day deadline but does not submit anything.
- [ ] Follow the [deployment guide](deployment.md) and place a test order in Stripe test mode.

## Before selling your own products

- [ ] Written agreement with the manufacturer covering facility registration, product listing, safety substantiation, labeling, adverse events and recalls under MoCRA.
- [ ] All core supplier documents on file. The system will not release a batch without them.
- [ ] Product liability insurance.
- [ ] Sales tax set up. Checkout does not calculate tax yet. Stripe Tax is one option.
- [ ] A cosmetic chemist's review of any protein-capsule product against a similar one without capsules. If it is not clearly better, leave the capsules out.

## Customer interviews (weeks 1–2)

Goal: 30 customers and 5 barbers. Ask about what people did, not what they might do.

1. Tell me about the last skincare product you bought. What made you buy it?
2. What happened after you bought it? Is it finished, in use or in a drawer?
3. What have you stopped using, and why?
4. How do you decide what to buy? Where do you look?
5. What did you spend in the last three months?
6. (After they try the assessment) What would you do next with this result?
7. If this routine were in front of you today at this price, would you buy it now? *If yes, offer the link and see what they do.*

Count a purchase, a deposit or a completed checkout as interest. Do not count compliments.

## First email to a manufacturer

> Hello,
>
> I am evaluating manufacturers for a lightweight daily moisturizer for the US market. Could you share:
>
> 1. Minimum order, unit cost at the minimum and at 1,000 units, sample cost and lead time
> 2. Whether your facility is registered with the FDA, and who handles product listing
> 3. Stability, preservative and microbiological test documents for a comparable formula
> 4. Safety substantiation, batch traceability and recall procedures
> 5. Proof of product liability insurance
> 6. Who owns the formula
>
> If you offer encapsulated ingredients, please also tell me what the shell is made of, whether it is sold for cosmetic use, and whether you have data on a finished product rather than the ingredient alone.

Record the answers under **Suppliers** in the admin area.
