# Design quality control

Every visual decision needs a reason you can point to: the reference, the brand, the content or usability. "It looks modern" is not a reason.

## Default AI tendencies: avoid unless the reference or brand calls for them

| Tendency | Use only when |
|---|---|
| Gradients (purple-blue mesh, "aurora", gradient text) | The reference or brand actually uses gradients `[measured]` |
| Rounded cards everywhere | The reference uses cards with that radius; otherwise let content sit on the page |
| Pill buttons (`border-radius: 999px`) | Measured in the reference's button role |
| Floating elements, blobs, decorative shapes | Part of the reference's art direction |
| Glassmorphism (blur + translucency) | In the reference, with contrast still passing |
| Decorative icons (an icon on every feature) | Icons carry meaning the text doesn't; the reference uses them |
| Excess animation (everything fades up) | The reference's motion is that busy, and reduced motion is handled |
| Generic marketing copy ("Unlock your potential", "Seamless", "Elevate") | Never. Write specific copy in the brand's voice |
| Repetitive sections (hero → 3 features → testimonial → CTA, all centred) | Never by default. Follow the reference's own rhythm and the customer journey |
| Oversized type | The reference's measured heading-to-body ratio supports it |
| Everything centred | The reference centres |
| Drop shadows on everything; emoji as icons; stock "diverse team" photos | Never by default |

## Self-check before showing anything

1. Put the build beside the reference (compare.py, or verify.py's style comparison). Would someone believe the same designer made both?
2. Do the type ratio, colour weighting and whitespace density match the spec?
3. List three decisions and their reasons. If any reason is "default", change it.
4. Squint test: is the hierarchy obvious with the text unreadable?
5. Does every section earn its place in the customer journey?

Fix the biggest gap first. One focused fix beats five small ones.
