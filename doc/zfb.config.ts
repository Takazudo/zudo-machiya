import { defineConfig } from "zfb/config";
import { zudoDoc } from "@takazudo/zudo-doc/config";

// The one config file for this project's doc site (@takazudo/zudo-doc). It
// must stay free of `node:*` imports and must not import `circuit.config.ts`
// (epic #1 Config contract, item 4): `zfb.config.ts` is evaluated through
// esbuild with `--platform=neutral`, a graph the circuit config never joins.
const site = zudoDoc({
  siteName: "Machiya",
  siteDescription: "Machiya は、USB-C で給電し、底のつまみで明るさを変える LED ランプです。回路、基板、ファームウェア、筐体の設計と、実物での確認が必要な項目をまとめています。",
  // Required by the v1 asset URLs (FOOTPRINT_ASSET_BASE / MODEL_ASSET_BASE
  // in the package are root-absolute) — this already is the default, kept
  // explicit so it is never accidentally changed.
  base: "/",
  // Canonical origin. No sitemap: `zudo-circuit-doc scan` rejects a populated one.
  siteUrl: "https://zudo-machiya.zudolab.dev",
  // Pages are <path>/index.html, which Cloudflare serves at the trailing-slash URL.
  trailingSlash: true,
  // ADR-020: templates set the locale explicitly.
  defaultLocale: "ja",
  // Graphite is zudo-doc's default look; the allowlist keeps the other packs out of the build.
  themePack: "graphite",
  themePacks: ["graphite"],
  llmsTxt: true,
  cjkFriendly: true,
  dynamicPageTransition: true,
  docHistory: true,
  // The generated component catalog is regenerated from evidence, not
  // hand-edited, so it carries no useful edit history of its own.
  docHistoryExclude: ["components", "components/**"],
  assetViewer: true,
  strictContentBridge: true,
  // ADR-016: ingest this project's `.claude/` tree (one level up from this
  // zfb project) so `/docs/claude/` and `/docs/claude/skills/<owner>/`
  // render the raw agent resources the generated pages link back to.
  docSources: [{ id: "claude", preset: "claude-code", root: "../.claude", scanRoot: ".." }],
  // These routes exist only for the default docsDir and never inside an
  // archived version directory; this project has no `versions` config, but
  // the prefixes stay explicit so a later version addition does not 404 them.
  defaultLocaleOnlyPrefixes: [
    "/docs/components/",
    "/docs/claude/",
  ],
  chromeBindingsModule: "./src/chrome-bindings.tsx",
  headerNav: [
    { label: "概要", path: "/docs/project", categoryMatch: "project" },
    { label: "設計", path: "/docs/architecture", categoryMatch: "architecture" },
    { label: "調査", path: "/docs/research", categoryMatch: "research" },
    { label: "判断", path: "/docs/decisions", categoryMatch: "decisions" },
    { label: "検証", path: "/docs/verification", categoryMatch: "verification" },
    {
      label: "部品",
      path: "/docs/components",
      categoryMatch: "components",
      children: [
        { label: "一覧と記録", path: "/docs/components", categoryMatch: "components" },
        { label: "根拠データの原本", path: "/docs/claude", categoryMatch: "claude", versioned: false },
      ],
    },
  ],
  headerRightItems: [
    { type: "component", component: "theme-toggle" },
    { type: "component", component: "search" },
  ],
  footer: {
    links: [],
    copyright: "Built with zudo-circuit-doc on zudo-doc.",
  },
});

// zfb's source-level `linkValidation` (which zudoDoc() switches on) only sees
// anchor ids written as a literal `id` on an intrinsic element, never the id a
// component such as the generated pages' `<EvidenceAnchor>` renders — so it
// warned "broken link: #fact-…" / "#src-…" for every in-page evidence link
// (#52, #68). The built-HTML scan in `pnpm check:site` (`check:links
// --strict-anchors --strict-broken`) sees rendered ids and checks every page,
// and `resolveMarkdownLinks` still warns on unresolvable `.md` links, so the
// source-level check adds nothing but noise here.
delete site.markdown?.features?.linkValidation;

export default defineConfig(site);
