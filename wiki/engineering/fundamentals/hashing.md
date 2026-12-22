---
title: Hashing
summary: The three different things called a hash (table hash, checksum, cryptographic hash), how hash tables work and fail, hash flooding, and the equality contract.
sensitivity: public
skills:
  - ../../../skills/engineering/fundamentals/choose_data_structure/SKILL.md
external: []
last_verified: 2026-12-11
---

# Hashing

> **In short:** "Hash" names three tools with different guarantees: a function that spreads keys across a table, a checksum that detects accidents, and a cryptographic hash that resists an adversary. Using one for another's job is the usual mistake. For hash tables, the rule that matters is that equal keys must have equal hashes.

## Three kinds of hash

| Kind | Goal | Examples | Do not use for |
|---|---|---|---|
| Table hash | Spread keys evenly and quickly | The hash behind Go's `map` and Python's `dict`; `hash/maphash`; FNV | Anything an attacker must not predict, unless it is keyed |
| Checksum | Detect accidental corruption | CRC-32 (`hash/crc32`) | Security |
| Cryptographic hash | Make it infeasible to find collisions or preimages | SHA-256 and SHA-3 (FIPS 180-4 and FIPS 202), BLAKE2 | Storing passwords on its own |

Python's `hashlib` documentation lists the FIPS 180-4 SHA-2 family and the SHA-3 series among its algorithms, and warns that MD5 and SHA-1 have known collision weaknesses.[^hashlib] Go's `crypto/sha1` says in plain words that SHA-1 is cryptographically broken and should not be used for secure applications.[^sha1]

Passwords are a special case. A fast hash is the wrong tool because it lets an attacker try guesses quickly. The `hashlib` documentation says a good password hashing function must be tunable and slow, and that naive `sha1(password)` is not resistant to brute force.[^hashlib] See [Password Storage and Login](../secure_coding/password_storage_and_login.md). To authenticate a message with a secret key, use HMAC (RFC 2104) rather than hashing the key and message together,[^hmac] and compare results with a constant-time function such as Go's `hmac.Equal`, which the package documents as protection against timing side channels.[^gohmac]

## How a hash table works

A hash table keeps an array of buckets. To store a key, it computes the key's hash, reduces it to a bucket index, and puts the entry there. Two different keys that land in the same bucket are a *collision*, and every table has a strategy for them, such as chaining or probing. Lookup computes the hash, goes to the bucket, and compares keys with equality.

With a good spread, buckets stay short and lookup is expected constant time. If many keys collide, one bucket grows long and lookups in it degrade toward a linear scan. That gap between expected and worst case is why [complexity](algorithmic_complexity.md) says "expected" for hash maps.

The details differ by implementation and change between versions. Go 1.24 introduced a new built-in map implementation based on Swiss Tables. The release notes also say it can be switched off at build time with `GOEXPERIMENT=noswissmap`.[^go124] Treat the internals as an implementation detail, and depend only on the documented behaviour.

## The equality contract

A table finds a key by hash first, then equality. So the two must agree: if `a == b`, then `hash(a) == hash(b)`. Python states it as the only required property of `__hash__`.[^datamodel] Break it and a key can be stored in one bucket and searched for in another.

Python enforces the other half. A class that defines `__eq__` without `__hash__` becomes unhashable, so its instances cannot go in sets or be dict keys.[^datamodel]

<!-- check: run -->
```python
class Point:
    def __init__(self, x, y):
        self.x, self.y = x, y

    def __eq__(self, other):
        return (self.x, self.y) == (other.x, other.y)


try:
    {Point(1, 2)}
except TypeError as e:
    print(e)


class FixedPoint(Point):
    def __hash__(self):
        return hash((self.x, self.y))


print(len({FixedPoint(1, 2), FixedPoint(1, 2)}))
```

<!-- check: output -->
```text
cannot use 'Point' as a set element (unhashable type: 'Point')
1
```

The Python documentation advises building the hash from the same components that take part in the comparison, packed into a tuple.[^datamodel] If the object is mutable and you change a field that feeds the hash, the object is lost inside any set or dict that holds it. Use immutable keys.

In Go, the compiler enforces comparability: a map key type must support `==`, so slices, maps and functions are rejected.[^gospec] Floating-point keys are legal but dangerous, because NaN does not equal itself (see [Numbers in Computers](numbers_in_computers.md)). Go's `hash/maphash` handles the NaN case explicitly: for a value that is not equal to itself, the resulting hash is randomly distributed.[^maphash]

## Hash flooding

If an attacker can choose keys and knows the hash function, they can pick keys that all collide. Crosby and Wallach showed in 2003 that this turns the expected constant-time insert into a linear one, so that building a table of `n` keys costs quadratic time, and a modest request can keep a server busy.[^crosby] Their suggested defences include structures without a bad worst case and universal hash functions.[^crosby]

Languages responded by randomizing. Python enables hash randomization by default since 3.3,[^datamodel] and its command-line documentation says the feature is intended to protect against denial of service from carefully chosen inputs that exploit the worst-case behaviour of building a dict.[^cmdline] PEP 456 proposed SipHash as the default string and bytes hash, citing work by Aumasson and Bernstein on recovering the seed of the earlier scheme.[^pep456] Go's `hash/maphash` seeds are local to a process and cannot be serialized or recreated in another.[^maphash]

The practical consequence is a rule about *stability*. A randomized hash is different in every process, so:

- Never persist a table hash, send it to another machine, or use it to pick a shard or a cache key that must survive a restart. Python's own documentation says `PYTHONHASHSEED` fixes the seed for `str` and `bytes` hashes when set to an integer.[^cmdline] That is a debugging aid, not a stable format.
- For a stable assignment, choose a hash whose definition is fixed, as in the example below. For anything an outsider can influence, use a keyed or cryptographic hash.

<!-- check: run -->
```go
package main

import (
	"crypto/sha256"
	"fmt"
	"hash/fnv"
)

// shard maps a key to one of n buckets. FNV-1a is fixed by its definition, so
// the answer is the same in every process and on every machine.
func shard(key string, n uint32) uint32 {
	h := fnv.New32a()
	h.Write([]byte(key))
	return h.Sum32() % n
}

func main() {
	for _, k := range []string{"alice", "bob", "carol"} {
		fmt.Println(k, shard(k, 4))
	}
	fmt.Printf("%x\n", sha256.Sum256([]byte("abc")))
}
```

<!-- check: output -->
```text
alice 3
bob 0
carol 2
ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad
```

Taking `hash % n` ties every key to `n`: change the number of shards and most keys move. See [Replication and Partitioning](../data/replication_and_partitioning.md) for hash partitioning and how systems limit the reshuffle.

## Traps

- **Iteration order.** A hash table has no meaningful order. Go says its map order is unspecified and may differ from one iteration to the next.[^gospec] Do not let output depend on it; see [Choosing Data Structures](choosing_data_structures.md).
- **A fast hash for secrets.** A table hash or checksum offers no secrecy and no collision resistance.
- **Mutating a key** after insertion.
- **Truncating a cryptographic hash** reduces the work to find a collision. Keep what the protocol specifies.
- **Comparing digests with `==`** when a timing difference could leak information; use a constant-time comparison.

## References

[^hashlib]: Python Software Foundation, *hashlib: Secure hashes and message digests*. https://docs.python.org/3/library/hashlib.html (accessed 2026-12-11).
[^sha1]: The Go Authors, *Package crypto/sha1*. https://pkg.go.dev/crypto/sha1 (accessed 2026-12-11).
[^hmac]: H. Krawczyk, M. Bellare and R. Canetti, *RFC 2104: HMAC: Keyed-Hashing for Message Authentication*, 1997. https://www.rfc-editor.org/rfc/rfc2104.html (accessed 2026-12-11).
[^gohmac]: The Go Authors, *Package crypto/hmac*. https://pkg.go.dev/crypto/hmac (accessed 2026-12-11).
[^go124]: The Go Authors, *Go 1.24 Release Notes*, "Runtime". https://go.dev/doc/go1.24 (accessed 2026-12-11).
[^datamodel]: Python Software Foundation, *The Python Language Reference*, "Data model", `object.__hash__`. https://docs.python.org/3/reference/datamodel.html (accessed 2026-12-11).
[^gospec]: The Go Authors, *The Go Programming Language Specification*, "Map types" and "For statements". https://go.dev/ref/spec (accessed 2026-12-11).
[^maphash]: The Go Authors, *Package hash/maphash*. https://pkg.go.dev/hash/maphash (accessed 2026-12-11).
[^crosby]: Scott A. Crosby and Dan S. Wallach, *Denial of Service via Algorithmic Complexity Attacks*, 12th USENIX Security Symposium, 2003. https://www.usenix.org/legacy/events/sec03/tech/full_papers/crosby/crosby.pdf (accessed 2026-12-11).
[^cmdline]: Python Software Foundation, *Command line and environment*, option `-R` and `PYTHONHASHSEED`. https://docs.python.org/3/using/cmdline.html (accessed 2026-12-11).
[^pep456]: Christian Heimes, *PEP 456: Secure and interchangeable hash algorithm*. https://peps.python.org/pep-0456/ (accessed 2026-12-11).
