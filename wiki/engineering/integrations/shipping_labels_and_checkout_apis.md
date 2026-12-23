---
title: Shipping-Label and Checkout APIs for a Small Shop
summary: "How a small custom shop takes payment with Stripe Checkout and buys postage through Shippo: the calls, the fields, test mode, and the label links that expire."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-23
---

# Shipping-Label and Checkout APIs for a Small Shop

> **In short:** Shippo sells a label in two calls: create a shipment to get rates, then create a transaction with the rate you picked. Test keys buy practice labels for nothing. The label link expires and the file itself is gone after a year, so **save the PDF when you buy it**. For payment, Stripe Checkout hosts the card page, and current versions of its Python library reach it through `client.v1.checkout.sessions`.

A shop that sells custom work through its own site needs two outside services: one to take the money, one to print the postage. Both have a test mode, so the whole order flow can be built before either account handles anything real.

## Keys and test mode

Shippo's API lives at `https://api.goshippo.com/`, and every request carries the header `Authorization: ShippoToken <token>`.[^api] Test and live mode have separate keys, and test keys begin with `shippo_test_`. In test mode you can fetch rates and create test labels without being charged, though the rates shown may differ from live ones.[^auth]

You can pin the API version per request with a `Shippo-API-Version: YYYY-MM-DD` header. Leave it out and your account's default version applies.[^version]

## Buying a label

**1. Create a shipment.** `POST /shipments/` with `address_from`, `address_to` and at least one entry in `parcels`. The response includes a `rates` list to choose from.[^label]

**2. Create a transaction.** `POST /transactions` with the `object_id` of the chosen rate. **This is the call that buys the label.**[^label]

<!-- check: skip: needs a Shippo test key -->
```python
import json
import urllib.request

API = "https://api.goshippo.com"


def shippo(path: str, body: dict, token: str) -> dict:
    request = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"ShippoToken {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def buy_cheapest(address_from: dict, address_to: dict, parcel: dict, token: str) -> dict:
    shipment = shippo("/shipments/", {
        "address_from": address_from,
        "address_to": address_to,
        "parcels": [parcel],
        "async": False,
    }, token)
    rate = min(shipment["rates"], key=lambda r: float(r["amount"]))
    label = shippo("/transactions", {
        "rate": rate["object_id"],
        "label_file_type": "PDF_4x6",
        "async": False,
    }, token)
    if label["status"] != "SUCCESS":
        raise RuntimeError(label["messages"])
    return label
```

The values these fields accept, from Shippo's own API description:[^spec]

| Field | Values |
|---|---|
| `distance_unit` | `cm`, `in`, `ft`, `m`, `mm`, `yd` |
| `mass_unit` | `g`, `kg`, `lb`, `oz` |
| `label_file_type` | `PNG`, `PNG_2.3x7.5`, `PDF`, `PDF_2.3x7.5`, `PDF_4x6`, `PDF_4x8`, `PDF_A4`, `PDF_A5`, `PDF_A6`, `ZPLII` |
| Transaction `status` | `WAITING`, `QUEUED`, `SUCCESS`, `ERROR`, `REFUNDED`, `REFUNDPENDING`, `REFUNDREJECTED` |

`async` defaults to true for a transaction,[^spec] so set it to false if your code expects the finished label in the reply. Leave out `label_file_type` and the format chosen in your account settings is used.[^label]

## Keep the label, not the link

A successful transaction returns a tracking number and a `label_url`. That address is a signed URL that expires. While the label is less than a year old, `GET /transactions/{TransactionId}` returns a fresh one. After a year, Shippo can't return the file at all.[^label] The safe design is to download the PDF as soon as the label is bought and store it with the order.

## Taking payment with Stripe Checkout

Checkout is Stripe's hosted payment page: your server creates a *session* and sends the buyer to it. Three details of the Python library, seen by inspecting version 17.2.0:[^stripe]

- Sessions are reached as `stripe.StripeClient(key).v1.checkout.sessions`, with `create(params=...)`, `retrieve(id)` and `expire(id)`. The older path without `v1` is deprecated.
- What comes back is a `StripeObject`, which is not a Python `dict` and has no `.get`.
- `.to_dict()` converts it, nested objects included.

## Still to compare

Shippo isn't the only label service; EasyPost is a common alternative. This page doesn't compare what each costs per label, so price both against your own box sizes before going live.

## References

[^api]: Shippo, *Shippo API* (reference). https://docs.goshippo.com/shippoapi/public-api/ (accessed 2026-12-23).
[^auth]: Shippo, *Authentication*. https://docs.goshippo.com/guides/authentication.md (accessed 2026-12-23).
[^version]: Shippo, *API versioning*. https://docs.goshippo.com/api-concepts/api-versioning.md (accessed 2026-12-23).
[^label]: Shippo, *Generate your first shipping label*. https://docs.goshippo.com/docs/guides_general/generate_shipping_label/ (accessed 2026-12-23).
[^spec]: Shippo, *Shippo public API* (OpenAPI description). https://docs.goshippo.com/spec/shippoapi/public-api.yaml (accessed 2026-12-23).
[^stripe]: Stripe, *stripe-python* 17.2.0, inspected as installed. https://pypi.org/project/stripe/17.2.0/ (accessed 2026-12-23).
