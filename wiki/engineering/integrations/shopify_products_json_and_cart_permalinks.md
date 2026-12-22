---
title: Shopify's Public Products Feed and Cart Permalinks
summary: How another site can list a Shopify store's products and send buyers to a filled checkout without API keys, and how official each piece is.
sensitivity: public
skills:
  - ../../../skills/engineering/integrations/shopify_storefront_mirror/SKILL.md
external: []
last_verified: 2026-12-06
---

# Shopify's Public Products Feed and Cart Permalinks

> **In short:** Shopify storefronts serve their published products as JSON at `/products.json`. It's widely relied on but **not documented**. The documented equivalent is the Storefront API's **tokenless access**: GraphQL, no token, readable from a browser. Cart permalinks (`/cart/<variant>:<qty>,…`) **are** documented and hand a buyer straight to checkout. Storefronts usually refuse to be framed, so mirroring the feed is how another site shows the products.

An artist site often sells through a Shopify store it doesn't run, such as a label's or a merch partner's. Three facts shape how to integrate it.

## Storefronts refuse framing

Embedding the store in an `<iframe>` is the obvious idea, and it usually fails. A storefront checked on 2026-12-06 sent `X-Frame-Options: DENY` and `Content-Security-Policy: … frame-ancestors 'none'`.[^observed] `X-Frame-Options` "can be used to indicate whether a browser should be allowed to render the document in a `<frame>`, `<iframe>`, `<embed>` or `<object>`", and MDN points to the CSP `frame-ancestors` directive "[f]or more comprehensive options than offered by this header".[^xfo] So the products have to be shown natively.

## The products feed: real, but undocumented

Shopify storefronts answer `/products.json` and `/collections/<handle>/products.json` with JSON of published products. On 2026-12-06 one storefront returned, per product, `id`, `title`, `handle`, `body_html`, `vendor`, `product_type`, `tags`, `images`, `options` and `variants`, with each variant carrying its own `id`, `price`, `available`, `sku` and option values.[^observed] `limit` capped at 250 (asking for 251 returned 250) and `page=2` returned the next item, and the GET response included `Access-Control-Allow-Origin: *`, so a browser can read it from another site.[^observed]

None of this appears in Shopify's developer documentation. The documented storefront endpoint is the Ajax API's `/products/{handle}.js` for a single product ("a maximum of 250 variants");[^ajax] the documented way to list products is the Storefront API (below). A Shopify community expert describes `products.json` as not "intended to be used as a replacement to the Admin APIs".[^community] Practical consequences:

- It may change or stop without notice. Bake a copy at build time, and keep the old copy if a fetch fails.
- Some stores don't serve it (a second storefront tested returned no JSON), and password-protected stores return nothing.[^observed]
- Only published products appear, at the storefront's own prices.

## The documented equivalent: Storefront API, tokenless

Shopify's Storefront API allows **tokenless access**: "API queries without an access token" for products and collections, search, pages and the cart, with "a query complexity limit of 1,000". Requests are a `POST` of GraphQL to `/api/<version>/graphql.json`; product tags, metafields, menus and customers need a token.[^storefront-ref]

Tested on 2026-12-06 against a storefront's own domain:[^observed]

- No token, and the response carried `Access-Control-Allow-Origin: *`, so a browser can call it like `products.json`.
- `collection(handle: "…") { products(first: 250) { … variants(first: 20) { … } } }` returned 250 products in one call, within the complexity limit.
- Results page with cursors (`pageInfo { hasNextPage endCursor }`), not `page=` numbers.
- Variant ids are global ids such as `gid://shopify/ProductVariant/32474160693328`. The number at the end is the same variant id cart permalinks use.
- Tags came back even though the docs list them as token-only. Don't rely on that.

A query that covers what a mirror usually needs:

```graphql
{
  collection(handle: "merch") {
    products(first: 250) {
      pageInfo { hasNextPage endCursor }
      nodes {
        handle title productType vendor
        priceRange { minVariantPrice { amount currencyCode } }
        images(first: 5) { nodes { url altText } }
        variants(first: 50) {
          nodes { id title availableForSale price { amount } selectedOptions { name value } }
        }
      }
    }
  }
}
```

**If `products.json` goes away**, this is the replacement. Code that reads the feed needs three changes: send a GraphQL `POST` instead of a `GET`, follow cursors instead of page numbers, and strip the `gid://shopify/ProductVariant/` prefix (or map `availableForSale`, `price.amount`, `selectedOptions` to the old `available`, `price`, `option1..3` fields) so the rest of the code and the cart permalinks keep working. It's worth keeping the shaping function in one place on each side (build tool and browser) so that swap stays small.

## Cart permalinks: documented

A cart permalink "add[s] one or more variants by using `variant_id:quantity`, separated by commas":

```
https://<store>/cart/36485954240671:3,31384149360662:1
```

Opening it creates a checkout with those items; "[t]he same link is reusable, and creates a new checkout for each customer". Query parameters can apply a discount code (`?discount=…`), pre-fill email or address, set the buyer's locale, add line-item properties, or go to the cart instead of checkout (`?storefront=true`).[^permalink]

This makes a clean split: the site keeps its own cart as a list of variant ids and quantities, and payment happens entirely on Shopify. The site never handles payment details.

## When a token is needed

The feed, the tokenless Storefront API and permalinks need no credentials and no agreement with the store owner beyond the store being public. The tokenless API can also build a cart on Shopify (`cartCreate`, which returns a `checkoutUrl`) as an alternative to permalinks. Anything more (customers, metafields, private data) needs a Storefront API token from the store owner.[^storefront]

## Further reading

- [Data Freshness on Static Sites](../web/data_freshness_on_static_sites.md): baking the feed and refreshing it live.

## References

[^observed]: Response headers and JSON from two Shopify storefronts' home pages, `/products.json`, and the Storefront API endpoint, observed with `curl` on 2026-12-06. The stores aren't named; the behaviour isn't documented and may differ between stores.
[^storefront-ref]: Shopify Developers, *GraphQL Storefront API* reference (latest, 2026-10), "Authentication" and "Rate limits". https://shopify.dev/docs/api/storefront/latest (accessed 2026-12-06).
[^xfo]: MDN Web Docs, *X-Frame-Options*. https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-Frame-Options (accessed 2026-12-06).
[^ajax]: Shopify Developers, *Ajax API reference: Product*. https://shopify.dev/docs/api/ajax/reference/product (accessed 2026-12-06).
[^community]: Shopify Community, "How to Paginate or get a list of all products using domain.com/products.json". https://community.shopify.com/c/technical-q-a/how-to-paginate-or-get-a-list-of-all-products-using-domain-com/td-p/1490029 (accessed 2026-12-06).
[^permalink]: Shopify Help Center, *Cart permalinks*. https://help.shopify.com/en/manual/checkout-settings/cart-permalink (accessed 2026-12-06).
[^storefront]: Shopify Developers, *Getting started with the Storefront API*. https://shopify.dev/docs/storefronts/headless/building-with-the-storefront-api/products-collections/getting-started (accessed 2026-12-06).
