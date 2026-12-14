# Multiple references

## Intake

Fill in `templates/reference-board.md`: one row per reference, with what the user likes about it (typography, navigation, product presentation, animation, art direction…) and what to ignore. If the user didn't say, ask once, or propose a split and say it's your proposal.

Capture each reference (`capture.py … -o captures/ref-a`, `ref-b`, …) or analyse each screenshot. Only extract the attributes assigned to that reference.

## Extract principles, not parts

For each assigned attribute, write the **principle** behind it, not the implementation:

| Reference | Attribute | Principle (good) | Part (avoid) |
|---|---|---|---|
| A | Typography | High-contrast serif display at a 5× heading-to-body ratio; small caps labels with +0.1em tracking | "Use their exact hero headline treatment" |
| B | Navigation | Minimal top bar; full-screen overlay menu with large type on mobile | "Copy their menu animation and icon" |
| C | Product presentation | 4:5 images on warm neutral, name + price below, no cards | "Recreate their product grid" |
| D | Animation | Slow (600-800ms) expo-out reveals, once per element | "Their exact scroll sequence" |
| E | Art direction | Muted natural light, generous negative space | "Their campaign photography" |

## Resolve conflicts into one system

1. **Brand first** (`references/brand.md`), then the user's stated priorities, then the reference marked "overall art direction".
2. One type system (2 families at most), one colour system, one spacing scale, one motion language. Write them as a single `tokens.css`.
3. When two principles clash (A's airy spacing vs C's dense grid), pick one per context and write the rule down ("product grid dense, editorial sections airy").
4. Note which reference informed each token in the Style Spec's provenance column.

## Originality guard

- The result shouldn't be recognisable as any single reference. Check: does any one screen look like reference X with the logo swapped? If so, recompose it.
- Run `originality.py` against **each** reference capture before delivery.
