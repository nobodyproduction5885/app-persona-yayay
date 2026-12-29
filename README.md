# YAYAY Character Studio

**Fun project · Creative sandbox** · Source under review

Develop fictional characters, dialogue and portrayals with a character engine and studio.

[Current scope](docs/STATUS.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## Try a small example

Start with [`engine/tests/ai-video.test.mjs`](engine/tests/ai-video.test.mjs).

Create a fictional character and compare two dialogue variants. Check engine and studio output separately. Role-management changes in source comments are proposals.

## Scope and data

The character engine, studio and Python application have separate setup steps. Run the engine compiler from the engine directory. Start with invented characters.

Use fictional inputs in a separate workspace. Keep credentials, personal data, exports and backups outside the checkout.

## Check the source

Use Node 24.18 or a compatible later 24.x release and `pnpm@12.10.0`. See [package scripts](package.json) for the full command list. Start in a clean checkout at the repository root.

```sh
pnpm install --ignore-scripts --frozen-lockfile
pnpm --dir engine run build
```

Python dependencies and the studio build use separate environments. Run `pnpm --dir studio run build` for the frontend after checking the engine.

Run `pnpm run engine:test` for the character engine. Studio’s `test:harness` expects an acceptance safety test absent from this checkout. This also affects Studio validation and the combined `validate` command. Keep engine and Studio results separate.

These checks cover selected components. See [validation boundaries](docs/STATUS.md) before using the results to assess a release.

## License

[Source-available evaluation](LICENSE) applies to the original project material. Third-party components retain their own terms.
