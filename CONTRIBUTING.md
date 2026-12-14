# Contributing

Thanks for helping. These rules keep the project safe to distribute.

## Hard rules for every contribution

1. **No third-party material.** Don't add screenshots, captures, code, text, images, fonts or recordings of real websites, including as test fixtures. Fixtures must be original, with fictional brand names.
2. **No font files** (other than zero-content placeholders for detection tests) and no images you didn't create.
3. **Don't weaken a safeguard** (terms gate, robots/TDM/noai checks, rate limit, honest user agent, permission records, hash-only storage, risk matrix) unless the change replaces it with something at least as strong. Explain the change in the pull request.
4. **No features whose main purpose is the prohibited uses** in [RESPONSIBLE_USE.md](RESPONSIBLE_USE.md): mass crawling, asset downloading, login or bot-check bypassing, code extraction, or rebranding pipelines.
5. **Tests must pass:** `python3 tests/run_all.py`. Add tests for new checks, with planted, known answers.

## Licensing of contributions

By submitting a contribution you confirm you wrote it (or have the right to submit it) and agree it's licensed under this project's [MIT License](LICENSE). Sign off your commits (`git commit -s`) to certify the [Developer Certificate of Origin](https://developercertificate.org/).
