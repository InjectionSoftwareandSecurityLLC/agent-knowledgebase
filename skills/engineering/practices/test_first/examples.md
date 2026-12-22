---
sensitivity: public
---

# Good and Bad Tests

Examples for [test_first](SKILL.md), in TypeScript. The ideas hold in any language.

**Test what a caller sees, not how it's done.**

```ts
// Good: survives a rewrite of the insides
test("a user can check out with a valid cart", async () => {
  const result = await checkout(cartWith(product), card);
  expect(result.status).toBe("confirmed");
});

// Bad: breaks when the insides move, even if checkout still works
test("checkout calls paymentService.process", async () => {
  await checkout(cart, card);
  expect(mockPayment.process).toHaveBeenCalledWith(cart.total);
});
```

**Check through the interface, not behind it.**

```ts
// Good
const user = await createUser({ name: "Alice" });
expect((await getUser(user.id)).name).toBe("Alice");

// Bad: goes round the interface to the table
expect(await db.query("SELECT * FROM users WHERE name = ?", ["Alice"])).toBeDefined();
```

**The expected value comes from somewhere else.**

```ts
// Good: worked out by hand
expect(total([{ price: 10 }, { price: 5 }])).toBe(15);

// Bad: repeats the code's own sum, so it can't disagree
expect(total(items)).toBe(items.reduce((sum, i) => sum + i.price, 0));
```

**Pass outside services in, so a test can replace them.**

```ts
// Easy to test
function pay(order, paymentClient) { return paymentClient.charge(order.total); }

// Hard to test: makes its own
function pay(order) { return new PaymentClient(process.env.KEY).charge(order.total); }
```
