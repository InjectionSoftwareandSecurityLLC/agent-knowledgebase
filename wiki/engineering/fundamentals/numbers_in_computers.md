---
title: Numbers in Computers
summary: Fixed-width integers and overflow, binary floating point (why 0.1 + 0.2 is not 0.3, NaN, rounding), decimal and rational types, and how to handle money.
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Numbers in Computers

> **In short:** Integers are exact but wrap around at a fixed width in most languages. Floating-point numbers are binary fractions with 53 bits of precision: fast, wide-ranging, and unable to represent most decimal fractions exactly. Compare floats with a tolerance, treat NaN as a trap, and keep money in integer minor units or a decimal type with a stated rounding rule.

## Integers

A fixed-width integer has a set number of bits, so only a range of values. What happens beyond the range depends on the language.

- **Go** defines it. Unsigned arithmetic is computed modulo 2^n and "wraps around". Signed overflow does not panic; the result is deterministically defined by the two's-complement representation, and the compiler may not assume overflow never happens.[^gospec] The one signed exception to the division rules is the most negative value divided by -1, which gives back the same value.[^gospec]
- **Python** integers have unlimited precision,[^stdtypes] so they do not overflow. The price is that very large ones are slow, and converting a huge integer to or from decimal text is capped by default at 4,300 digits to stop denial-of-service by oversized input.[^stdtypes]
- **C** treats signed overflow as undefined behaviour, which is much worse than wrapping. See [Integers and Conversions in C](../languages/c/integers_and_conversions.md) and [Undefined Behavior](../languages/c/undefined_behavior.md).

Division and remainder have their own rule. Go's integer division truncates toward zero and the remainder takes the sign of the dividend, so `-7 / 2` is `-3` and `-7 % 2` is `-1`; a zero divisor at run time panics.[^gospec] Python's `//` is a floored quotient,[^stdtypes] so `-7 // 2` is `-4` and `-7 % 2` is `1`, and the two languages disagree on negative operands. Know which one you are in when you compute an array index or a wrapped position.

For results that cannot overflow, Go has `math/big` with `Int`, `Rat` and `Float` types,[^big] and Python has its own `int`. Where the width matters (a protocol field, a hash), do the arithmetic in the exact width and say so.

## Floating point

Almost every machine uses IEEE 754 binary floating point, and almost every platform maps Python's `float` and Go's `float64` to its 64-bit "double precision" format, with 53 bits of precision.[^pyfloat] Goldberg's paper, the standard introduction, states the same parameter: the standard requires 53-bit precision for double.[^goldberg]

The consequence is the first thing everyone meets. A binary fraction cannot represent most decimal fractions exactly. Python's tutorial says it plainly: most decimal fractions cannot be represented exactly as binary fractions, so the stored number is a close approximation, and what you see printed is a rounded version of the machine value.[^pyfloat]

<!-- check: run -->
```python
import math
from decimal import Decimal, ROUND_HALF_UP

print(0.1 + 0.2)
print(0.1 + 0.2 == 0.3)
print(math.isclose(0.1 + 0.2, 0.3))
print(Decimal(0.1))                       # the exact value the float holds
print(Decimal("0.1") + Decimal("0.2"))

big = float(2**53)
print(big + 1 == big)                     # 53 bits of precision run out here

total = 0.0
for _ in range(10):
    total += 0.1
print(total, total == 1.0, math.fsum([0.1] * 10) == 1.0)

nan = float("nan")
print(nan == nan, nan != nan, nan < 1, nan > 1)

print(round(0.5), round(1.5), round(2.5))  # halves go to the even neighbour
print(-7 // 2, -7 % 2)                      # floored, unlike Go's truncation

# Money: exact decimal arithmetic with an explicit rounding rule.
price = Decimal("19.99")
tax = (price * Decimal("0.0825")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
print(tax, price + tax)
```

<!-- check: output -->
```text
0.30000000000000004
False
True
0.1000000000000000055511151231257827021181583404541015625
0.3
True
0.9999999999999999 False True
False True False False
0 2 2
-4 1
1.65 21.64
```

What each line shows:

- `0.1 + 0.2` is `0.30000000000000004` in any language with IEEE doubles, and `==` is false. The `Decimal(0.1)` line prints the exact value the float 0.1 actually holds; Python's decimal module converts floats exactly.[^decimal]
- Above 2^53, adding 1 to a float can change nothing, because there is no bit left for it. Integers up to 2^53 are exact in a double; JSON consumers that parse numbers as doubles lose larger IDs (see [Serialization Formats](../data/serialization_formats.md)).
- Adding ten 0.1s the plain way does not reach 1.0, but `math.fsum`, which tracks the lost digits, does.[^pyfloat] Errors accumulate over long sums. Note that Python's built-in `sum` switched to a more accurate algorithm in 3.12, so its results can differ from a hand-written loop.[^functions]
- NaN, the "not a number" value, is special: every ordered comparison with it is false, and it is not equal to itself. Python's reference says this is compliant with IEEE 754.[^pyexpr] That breaks sorting, `==`-based searches and map keys (see [Hashing](hashing.md) and [Sorting and Searching](sorting_and_searching.md)). Test for it with `math.isnan` or Go's `math.IsNaN`,[^gomath] and decide up front whether NaN should be rejected at the boundary.
- Python's `round` sends halves to the even neighbour,[^functions] while Go's `math.Round` rounds half away from zero.[^gomath] Rounding rules differ by language; if the rule matters, pick it explicitly.

### Comparing floats

Never use `==` on the results of arithmetic. Use a tolerance: Python's `math.isclose(a, b, rel_tol=1e-09, abs_tol=0.0)` is the standard form.[^math] A relative tolerance fails near zero, where an absolute one is needed, so choose both with the data in mind. For identity checks (a cached value, a sentinel), compare exactly.

Goldberg's paper describes catastrophic cancellation: subtracting two nearly equal numbers can leave mostly rounding error, and rewriting the formula can recover accuracy.[^goldberg] If a result looks wrong after a subtraction, suspect this before suspecting the language.

Go has one more wrinkle. Numeric *constants* are exact and arbitrary precision,[^gospec] so `0.1+0.2 == 0.3` written as a constant expression is true in Go, while the same arithmetic on `float64` variables is false.

## Decimal and rational types

When values are decimal by nature (prices, rates, measurements recorded to a fixed digit), binary floats are the wrong type. Python's `decimal` module states that decimal numbers can be represented exactly, that `1.1` and `2.2` cannot, and that decimal is preferred in accounting applications with strict equality invariants.[^decimal] Its default context has 28 places of precision and rounds half-even.[^decimal] The module can trap invalid operations as exceptions rather than quietly returning NaN.[^decimal]

Python also has `fractions.Fraction` for exact rationals, and Go's `math/big.Rat` does the same.[^big] `math/big` offers `Int`, `Rat` and `Float` but no decimal type; use integers or a vetted third-party package.

## Money

Money is where float errors turn into complaints. Two sound approaches:

1. **Integer minor units.** Store cents, pence or yen as integers, do arithmetic in integers, and format only for display. The number of decimal places varies by currency, so it is data, not a constant; store the currency with the amount.
2. **A decimal type** (Python `Decimal`, a database `NUMERIC`) with explicit rounding.

Either way, write down the *rounding rule* (half up, half even, truncate), and apply it at the stated step: per line item, or once on the total. Different choices give different totals by a cent. Never store money in a `float`, and in JSON send it as a string or as integer minor units. See [Dates and Time Zones](../data/dates_and_time_zones.md) for the equivalent discipline for time, and [PostgreSQL](../data/postgresql.md) for `numeric`.

<!-- check: run -->
```go
package main

import (
	"fmt"
	"math"
	"math/big"
)

func main() {
	// Fixed-width integers wrap around silently.
	var i8 int8 = 127
	i8++
	var u8 uint8 = 0
	u8--
	fmt.Println(i8, u8)

	var max int64 = math.MaxInt64
	max++
	fmt.Println(max == math.MinInt64)

	// Integer division truncates toward zero; the remainder takes the dividend's sign.
	fmt.Println(-7/2, -7%2)

	// Floats: the same binary-fraction surprise as in every language.
	a, b := 0.1, 0.2
	fmt.Println(a+b, a+b == 0.3)

	// Constants are exact, so this one is not a float sum at all.
	fmt.Println(0.1+0.2 == 0.3)

	// Exact fractions with math/big.
	r := new(big.Rat).Add(big.NewRat(1, 10), big.NewRat(2, 10))
	fmt.Println(r, r.Cmp(big.NewRat(3, 10)) == 0)

	// Money as integer cents; the rounding rule is written out (half up).
	price := int64(1999)              // 19.99
	tax := (price*825 + 5000) / 10000 // 8.25 percent, rounded half up
	total := price + tax
	fmt.Printf("%d.%02d %d.%02d\n", tax/100, tax%100, total/100, total%100)
}
```

<!-- check: output -->
```text
-128 255
true
-3 -1
0.30000000000000004 false
true
3/10 true
1.65 21.64
```

## Traps

- **`==` on floats** from arithmetic; and **NaN** as a key or sort element.
- **Float for money, or for IDs.** Large 64-bit IDs lose precision in any consumer that parses JSON numbers as doubles.
- **Silent wrap-around** in length, size and index arithmetic. Check before you add or multiply when the inputs are untrusted; see [Injection and Input Validation](../secure_coding/injection_and_input_validation.md) for the security angle.
- **Mixing rounding rules** between the language, the database and the payment provider.
- **Converting float to integer.** Go's conversion discards the fraction, truncating toward zero;[^gospec] round first if you mean to round.
- **Assuming `x < x + 1`.** It is false for floats beyond 2^53, and in Go a compiler may not assume it is true even for signed integers.[^gospec]

## References

[^gospec]: The Go Authors, *The Go Programming Language Specification*, "Arithmetic operators", "Integer overflow" and "Constants". https://go.dev/ref/spec (accessed 2026-12-11).
[^stdtypes]: Python Software Foundation, *Built-in Types*, "Numeric Types" and "Integer string conversion length limitation". https://docs.python.org/3/library/stdtypes.html (accessed 2026-12-11).
[^big]: The Go Authors, *Package math/big*. https://pkg.go.dev/math/big (accessed 2026-12-11).
[^pyfloat]: Python Software Foundation, *The Python Tutorial*, section 15, "Floating-Point Arithmetic: Issues and Limitations". https://docs.python.org/3/tutorial/floatingpoint.html (accessed 2026-12-11).
[^goldberg]: David Goldberg, *What Every Computer Scientist Should Know About Floating-Point Arithmetic*, ACM Computing Surveys, March 1991 (reprint in Oracle's Numerical Computation Guide), sections "The IEEE Standard" and "Cancellation". https://docs.oracle.com/cd/E19957-01/806-3568/ncg_goldberg.html (accessed 2026-12-11).
[^decimal]: Python Software Foundation, *decimal: Decimal fixed-point and floating-point arithmetic*. https://docs.python.org/3/library/decimal.html (accessed 2026-12-11).
[^functions]: Python Software Foundation, *Built-in Functions*, `round` and `sum`. https://docs.python.org/3/library/functions.html (accessed 2026-12-11).
[^pyexpr]: Python Software Foundation, *The Python Language Reference*, "Expressions", Value comparisons. https://docs.python.org/3/reference/expressions.html (accessed 2026-12-11).
[^gomath]: The Go Authors, *Package math*, `Round` and `IsNaN`. https://pkg.go.dev/math (accessed 2026-12-11).
[^math]: Python Software Foundation, *math: Mathematical functions*, `math.isclose` and `math.fsum`. https://docs.python.org/3/library/math.html (accessed 2026-12-11).
