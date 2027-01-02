import type { PageContext } from "@takazudo/zfb/content";
import { createChromeLoader } from "@takazudo/zudo-doc/chrome";
import { DocLayoutWithDefaults } from "@takazudo/zudo-doc/doclayout";
import type { RouteContextPayload } from "@takazudo/zudo-doc/route-context";
import { resolveThemePackSsrSlug } from "@takazudo/zudo-doc/theme";
import { chromeBindings } from "virtual:zudo-doc-chrome-bindings";
import { routeContext } from "virtual:zudo-doc-route-context";

// The package's default 404 copy is English even with defaultLocale set to ja.
const payload = routeContext as unknown as RouteContextPayload;
const loadPage = createChromeLoader(payload, chromeBindings);
export const frontmatter = { title: "404 ページが見つかりません" };

export default async function NotFoundPage(_props: unknown, { content }: PageContext) {
  const { routeCtx, chrome } = await loadPage(content);
  const { settings, defaultLocale: locale } = routeCtx;
  const { HeadWithDefaults, HeaderWithDefaults, FooterWithDefaults, BodyEndIslands } = chrome;
  return (
    <DocLayoutWithDefaults
      title={chrome.composeMetaTitle(frontmatter.title)}
      head={<HeadWithDefaults title={frontmatter.title} locale={locale} />}
      lang={locale}
      dataThemePack={resolveThemePackSsrSlug(payload.themePackRegistry ?? null, settings)}
      noindex
      hideSidebar
      hideToc
      sidebarOverride={<></>}
      headerOverride={<HeaderWithDefaults lang={locale} />}
      footerOverride={<FooterWithDefaults lang={locale} />}
      bodyEndComponents={<BodyEndIslands basePath={settings.base ?? "/"} />}
      enableClientRouter={settings.dynamicPageTransition}
    >
      <div class="zd-not-found flex flex-col items-center justify-center px-hsp-2xl py-vsp-xl">
        <h1 class="text-display font-bold mb-vsp-md">404</h1>
        <p class="text-title text-muted mb-vsp-xl">ページが見つかりません。</p>
        <a href={routeCtx.withBase("/")} class="bg-accent px-hsp-lg py-vsp-xs font-medium text-bg hover:bg-accent-hover">
          ホームに戻る
        </a>
      </div>
    </DocLayoutWithDefaults>
  );
}
