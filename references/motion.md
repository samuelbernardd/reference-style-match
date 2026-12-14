# Motion and interaction intelligence

## Sources and what each can prove

| Source | Gives | Provenance |
|---|---|---|
| `extract-motion.js` declared | @keyframes, animation rules, transitions, running animations (duration, delay, easing), scroll-driven CSS, reduced-motion rules, libraries (GSAP, ScrollTrigger, Lenis, Locomotive, AOS, Framer Motion, Swiper, Barba/Swup) | `[measured]` |
| `extract-motion.js` observed | Sticky/fixed elements, scroll reveals (opacity/transform changing on entry), parallax with its scroll rate | `[observed]` |
| `capture.py` hover.json | What actually changes on hover (properties, before → after, transition) | `[observed]` |
| `capture.py` loading/ | Frames at 0/150/400/800/1500 ms: the intro and loading sequence | `[observed]` |
| `capture.py` reducedMotion | Running animations with and without `prefers-reduced-motion` | `[observed]` |
| `motion_from_video.py` | Per event: start, duration (±1 frame), screen region, best-fit easing plus runner-up and confidence, contact sheet | `[inferred]` |
| Your judgement from screenshots | Anything else | `[estimated]` (say so) |

## Coverage checklist

| Behaviour | How to get evidence |
|---|---|
| Scroll-triggered animation | extract-motion `scrollReveals`; recording for timing |
| Hover states | hover.json; `states` in tokens (CSS :hover rules) |
| Page transitions | Recording while navigating (`--region` to ignore browser chrome); library flags (Barba/Swup/View Transitions) |
| Loading sequence | loading/ frames; recording from a hard refresh |
| Easing curves | Declared `transitionTimingFunction` / animation timing; else inferred from a recording |
| Durations | Declared timing; else a recording (±33ms at 30fps, ±17ms at 60fps) |
| Sticky positioning | extract-motion `sticky` |
| Parallax | extract-motion `parallax.scrollRate` (1.0 = moves with the page) |
| Mobile gestures | Recording on a phone; not observable from desktop automation. Label inferred |
| Navigation interactions | Recording of the menu opening; check focus behaviour with verify.py's keyboard walk |
| Micro-interactions | Recording zoomed in on the element; hover.json |

Screen recordings: ask for 60fps if possible, one interaction per clip, and no scrolling during a micro-interaction (scrolls show up as full-screen events and are labelled as such).

## Building motion

- Use the reference's timing *character* (snappy vs languid, eased vs linear), not every animation. Fewer, better motions.
- Use tokens: `--ease-out: cubic-bezier(...)`, `--dur-1: 200ms`, `--dur-2: 400ms`, `--dur-3: 700ms`.
- Animate `transform` and `opacity` only, where possible.
- Scroll reveals: IntersectionObserver, or CSS `animation-timeline: view()` with a fallback. Reveal once. Never hide content from users without JavaScript (start visible, enhance).
- **Reduced motion is required:** under `@media (prefers-reduced-motion: reduce)`, remove parallax, auto-play, large translations and looping animation. Keep instant state changes and short opacity fades (≤150ms) if they carry meaning. verify.py flags pages that animate without a reduced-motion rule; capture.py reports whether a reference respects the preference.
- Never animate in a way that blocks reading or input (no long intro locks; skip control on any intro over 1.5s).
