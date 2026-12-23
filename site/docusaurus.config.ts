import {themes as prismThemes} from 'prism-react-renderer';
import type {Config} from '@docusaurus/types';
import type * as Preset from '@docusaurus/preset-classic';
import fs from 'fs';
import path from 'path';
import {describeLaw, describeRegulation} from './scripts/law-meta';
import crossLinks from './scripts/remark-cross-links';
import singleH1 from './scripts/remark-single-h1';
import {remarkFutureNotes} from './scripts/future-notes';

// Written by scripts/generate-law-index.js before every build.
type Entry = {id: string; name: string; enabling?: string[]};
const generated = (name: string): Entry[] =>
  JSON.parse(fs.readFileSync(path.join(__dirname, 'src/generated', `${name}.json`), 'utf8'));
let lists: {laws: Map<string, Entry>; regulations: Entry[]} | undefined;
const getLists = () => (lists ||= {
  laws: new Map(generated('lawIndex').map(law => [law.id, law])),
  regulations: generated('regulationIndex'),
});

function textDate(url: string): string | null {
  const [, folder, id] = url.match(/\/((?:laws|regulations)\/israel)\/(\d+)$/) ?? [];
  if (!id) return null;
  const text = fs.readFileSync(path.join(__dirname, '..', folder, `${id}.md`), 'utf8');
  return text.match(/^source_revised_at: "(\d{4}-\d\d-\d\d)/m)?.[1] ?? null;
}

const config: Config = {
  title: 'Codex Civica',
  tagline: 'Civic legislation, made readable.',
  favicon: 'img/favicon.png',

  future: {
    v4: true,
  },

  url: 'https://yuvaldv.github.io',
  baseUrl: '/codex-civica/',

  organizationName: 'Yuvaldv',
  projectName: 'codex-civica',
  trailingSlash: false,

  onBrokenLinks: 'warn',
  onBrokenAnchors: 'ignore',

  markdown: {
    // Law files stay as the pipeline wrote them; what the page needs on top is added here.
    parseFrontMatter: async params => {
      const result = await params.defaultParseFrontMatter(params);
      const {filePath} = params;
      if (path.basename(filePath) === 'index.md') {
        result.frontMatter.displayed_sidebar = 'lawsSidebar';
        return result;
      }
      if (filePath.includes(`${path.sep}regulations${path.sep}`)) {
        const law = describeRegulation(result.frontMatter, result.content);
        Object.assign(result.frontMatter, {
          law: {...law, enabling: law.enabling.flatMap(id => getLists().laws.get(id) ?? []).map(({id, name}) => ({id, name}))},
          title: law.name, description: law.description, displayed_sidebar: 'lawsSidebar',
        });
        return result;
      }
      if (!filePath.includes(`${path.sep}laws${path.sep}`)) return result;
      const law = describeLaw(filePath.includes(`${path.sep}israel${path.sep}`) ? 'israel' : 'england',
        result.frontMatter, result.content);
      Object.assign(result.frontMatter, {
        law, title: law.name, description: law.description, displayed_sidebar: 'lawsSidebar',
      });
      const id = path.basename(filePath, '.md');
      const regulations = getLists().regulations.filter(r => r.enabling?.includes(id));
      if (regulations.length) result.frontMatter.regulations = regulations;
      return result;
    },
    hooks: {
      onBrokenMarkdownLinks: 'warn',
    },
  },

  i18n: {
    defaultLocale: 'en',
    locales: ['en'],
  },

  presets: [
    [
      'classic',
      {
        docs: {
          path: '../laws/israel',
          routeBasePath: 'laws/israel',
          sidebarPath: './sidebars.ts',
          showLastUpdateTime: false,
          beforeDefaultRemarkPlugins: [singleH1, remarkFutureNotes],
        },
        blog: false,
        sitemap: {
          changefreq: null,
          priority: null,
          // The date the text itself last changed, not the date of the build.
          createSitemapItems: async ({defaultCreateSitemapItems, ...params}) =>
            (await defaultCreateSitemapItems(params)).map(item => ({
              ...item,
              lastmod: textDate(item.url),
            })),
        },
        theme: {
          customCss: './src/css/custom.css',
        },
      } satisfies Preset.Options,
    ],
  ],

  plugins: [
    [
      '@docusaurus/plugin-content-docs',
      {
        id: 'england',
        path: '../laws/uk/england',
        routeBasePath: 'laws/england',
        sidebarPath: './sidebars.ts',
        showLastUpdateTime: false,
        beforeDefaultRemarkPlugins: [singleH1],
      },
    ],
    [
      '@docusaurus/plugin-content-docs',
      {
        id: 'israel-regulations',
        path: '../regulations/israel',
        routeBasePath: 'regulations/israel',
        sidebarPath: './sidebars.ts',
        showLastUpdateTime: false,
        beforeDefaultRemarkPlugins: [singleH1, remarkFutureNotes, crossLinks],
      },
    ],
    [
      '@docusaurus/plugin-client-redirects',
      {
        // Every previously indexed /laws/<id> URL (111 laws, indexed before the
        // Phase 10 route rebase) must keep resolving. Derived from whatever
        // exists at build time rather than a hardcoded id list, so it never
        // drifts from the actual laws/israel/ content.
        createRedirects(existingPath: string) {
          if (existingPath.startsWith('/laws/israel/')) {
            return [existingPath.replace('/laws/israel/', '/laws/')];
          }
          return [];
        },
      },
    ],
  ],

  themeConfig: {
    image: 'img/social-card.jpg',
    colorMode: {
      respectPrefersColorScheme: true,
    },
    navbar: {
      title: 'Codex Civica',
      items: [
        {
          type: 'html',
          position: 'left',
          value: '<a href="/codex-civica/laws/israel" class="navbar__link navbar-flag" title="חוקי ישראל" aria-label="חוקי ישראל">🇮🇱</a>',
        },
        {
          type: 'html',
          position: 'left',
          value: '<a href="/codex-civica/laws/england" class="navbar__link navbar-flag" title="Laws of England" aria-label="Laws of England">🏴󠁧󠁢󠁥󠁮󠁧󠁿</a>',
        },
        {
          href: 'https://justsocial.io',
          label: 'by JustSocial',
          position: 'left',
        },
        {
          href: 'https://github.com/Yuvaldv/codex-civica',
          label: 'GitHub',
          position: 'right',
        },
      ],
    },
    footer: {
      style: 'dark',
      links: [
        {
          title: 'Legal',
          items: [
            {label: 'Terms & Conditions', to: '/terms'},
            {label: 'Privacy Policy', to: '/privacy'},
            {label: 'Accessibility', to: '/accessibility'},
          ],
        },
      ],
      copyright: `Codex Civica — content derived from public legislation of the State of Israel and the United Kingdom`,
    },
    prism: {
      theme: prismThemes.github,
      darkTheme: prismThemes.dracula,
    },
  } satisfies Preset.ThemeConfig,
};

export default config;
