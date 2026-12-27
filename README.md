# Machiya

C Panorama lamp development is tracked in [the R01 project epic](https://github.com/Takazudo/zudo-machiya/issues/1).

The planned documentation site at <https://zudo-machiya.zudolab.dev/> is **not live yet**.

This initial repository contains no deployable documentation or manufacturing release. Physical validation remains pending.

## Documentation workspace

Use Node 26.15.0 or later and pnpm 11.5.2. From the repository root run

```sh
pnpm install --frozen-lockfile
pnpm circuit:doctor
pnpm circuit:check
pnpm circuit:generate
pnpm check
pnpm build
pnpm check:site
```

Open [the workflow](circuit/WORKFLOW.md) before changing evidence. The
[brief](doc/src/content/docs/project/index.mdx) and
[next actions](doc/src/content/docs/project/next-actions.mdx) describe R01.
The initial inventory is empty and CAD checks are disabled. A successful
build establishes documentation consistency only. There is no deployment.

Commit regenerated `circuit/generated/preflight.json` and
`doc/src/content/docs/components/` alongside their inputs. Treat
`doc/public/assets/component-previews/` as generator-owned. Keep private
sources, vendor files and working copies out of Git and the site. Agent
resources under `.claude/` can become site content.

The starter is covered by [its MIT notice](LICENSE.starter).
See [dependency provenance](ZUDO_DEPS_PINS.md).
