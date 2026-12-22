---
name: shopify_storefront_mirror
description: >
  Show a Shopify store's products natively inside another site (when the shop
  refuses iframes): mirror the public products feed, build a local cart, and
  hand off to Shopify checkout with a cart permalink, with no API keys. Use
  when an artist or project site needs merch from a Shopify store.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/integrations/shopify_products_json_and_cart_permalinks.md
external: []
---

# Shopify Storefront Mirror

**Use this when:** a site sells through a Shopify store it doesn't control, without embedding it. Scope: any site; no API key required.

## Rules
- **Don't iframe the store.** Shopify storefronts typically refuse framing. Mirror the store's **public products feed** (`/collections/<handle>/products.json` or `/products.json`, paged) into a baked data file, and also fetch it live with a short TTL cache ([baked_data_pipeline](../../web/baked_data_pipeline/SKILL.md)).
- **Know the fallback.** `products.json` is undocumented. The documented equivalent is the Storefront API with **tokenless access** (GraphQL `POST` to `/api/<version>/graphql.json`, no token, CORS-enabled, cursor paging, `gid://shopify/ProductVariant/<id>` ids). Keep the shaping in one function per side (build tool, browser) so switching sources is a small change. The query and field mapping are in the wiki article.
- **Mirror variant ids**, not just products. Checkout depends on them.
- **The cart lives on the site** (localStorage): lines of `{ variant, qty }`, a badge, a variant picker for sizes and colours.
- **Checkout is a handoff** to a Shopify **cart permalink**, `https://<store>/cart/<variant>:<qty>,<variant>:<qty>`, which opens a real checkout with everything already in the cart. No payment data ever touches the site.
- Group products into kinds (shirts, music, accessories, …) with a small classifier, and provide sorting.
- The storefront's terms and stock are the truth. Never cache prices for long, and say clearly that checkout happens on the store.

## Steps
1. Find the store domain and collection handle. Confirm the products feed is public.
2. Generator: fetch all pages → keep the fields the UI needs (title, handle, images, price range, variants with ids and availability) → write the baked JS file.
3. Front end: render the grid, the variant picker, and the cart; then the checkout button opens the permalink in a new tab.
4. Add it to the build and the scheduled refresh.

## Decisions
- If the store needs features beyond cart permalinks (discounts, customer accounts) → that requires Shopify's Storefront API and a token. Grill the maintainer first.
- If unsure → grill the maintainer.
