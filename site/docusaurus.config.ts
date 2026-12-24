import {themes as prismThemes} from 'prism-react-renderer';
import type {Config} from '@docusaurus/types';
import type * as Preset from '@docusaurus/preset-classic';
import fs from 'fs';
import path from 'path';
import {describeLaw} from './scripts/law-meta';
import {fullRegulations} from './src/lawIndex';
import COUNTRIES from './src/countries.json';
import crossLinks from './scripts/remark-cross-links';
import textPages, {pagesOf} from './scripts/text-pages';
import {EARLY as a11yEarly} from './src/a11ySettings';
import singleH1 from './scripts/remark-single-h1';
import {remarkFutureNotes} from './scripts/future-notes';

// Written by scripts/generate-law-index.js before every build.
type Entry = {id: string; name: string; enabling: string[]};
const generated = (name: string) =>
  JSON.parse(fs.readFileSync(path.join(__dirname, 'src/generated', `${name}.json`), 'utf8'));
let regulations: Entry[] | undefined;
const madeUnder = (id: string) =>
  (regulations ||= fullRegulations(generated('regulationIndex')) as Entry[]).filter(r => r.enabling.includes(id));

// How each law compared with the files of its official publications; see pipeline/israel/crosscheck.py.
const crosschecks = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/crosscheck/israel.json'), 'utf8'));

// The words that find each law in the search of the official gazette; see pipeline/israel/gazette_search.js.
const gazette = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/gazette/israel.json'), 'utf8'));

const READY = COUNTRIES.filter(country => country.ready);
const isDraft = (url: string) =>
  COUNTRIES.some(({ready, pathPrefix}) => !ready && `${url}/`.includes(pathPrefix));

function textDate(url: string): string | null {
  const [, folder, id] = url.match(/\/((?:laws|regulations|municipal)\/israel)\/(\d+)$/) ?? [];
  if (!id) return null;
  const text = fs.readFileSync(path.join(__dirname, '..', folder, `${id}.md`), 'utf8');
  return text.match(/^source_revised_at: "(\d{4}-\d\d-\d\d)/m)?.[1] ?? null;
}

// By default the minifier writes every Hebrew letter as \u05d0: six bytes in place of two,
// which made the scripts of the law pages more than twice as big.
function hebrewAsText() {
  return {
    name: 'hebrew-as-text',
    configureWebpack(webpackConfig: any) {
      for (const minimizer of webpackConfig.optimization?.minimizer ?? []) {
        const format = minimizer?._args?.[0]?.minimizerOptions?.format;
        if (!format?.ascii_only) continue;
        format.ascii_only = false;
      }
      return {};
    },
  };
}

const config: Config = {
  title: 'Codex Civica',
  tagline: 'The laws of the world, made readable.',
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
      if (path.basename(filePath) === 'index.md' || path.basename(filePath) === 'page.md') {
        result.frontMatter.displayed_sidebar = 'lawsSidebar';
        return result;
      }
      if (!filePath.includes(`${path.sep}laws${path.sep}`)) return result;
      const law = describeLaw(filePath.includes(`${path.sep}israel${path.sep}`) ? 'israel' : 'england',
        result.frontMatter, result.content);
      Object.assign(result.frontMatter, {
        law, title: law.name, description: law.description, displayed_sidebar: 'lawsSidebar',
      });
      if (filePath.includes(`${path.sep}israel${path.sep}`)) {
        result.frontMatter.crosscheck = crosschecks[path.basename(filePath, '.md')] ?? null;
        result.frontMatter.gazette = gazette[path.basename(filePath, '.md')] ?? null;
      }
      const made = filePath.includes(`${path.sep}israel${path.sep}`) ? madeUnder(path.basename(filePath, '.md')) : [];
      if (made.length) {
        // Only what the list shows: this goes into the script of the page.
        result.frontMatter.regulations = made.map(({id, name, ended, temporary}: any) =>
          ({id, name, ...(ended && {ended}), ...(temporary && {temporary})}));
      }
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
          beforeDefaultRemarkPlugins: [singleH1, remarkFutureNotes, crossLinks],
        },
        blog: false,
        sitemap: {
          changefreq: null,
          priority: null,
          // The date the text itself last changed, not the date of the build.
          createSitemapItems: async ({defaultCreateSitemapItems, ...params}) =>
            (await defaultCreateSitemapItems(params))
              .filter(item => !isDraft(item.url))
              .flatMap(item => pagesOf(item.url)?.map((url: string) => ({...item, url})) ?? [item])
              .map(item => ({...item, lastmod: textDate(item.url)})),
        },
        theme: {
          customCss: ['./src/css/custom.css', './src/css/accessibility.css'],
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
        include: ['index.md', 'page.md'], // the texts themselves: scripts/text-pages.js
        routeBasePath: 'regulations/israel',
        sidebarPath: './sidebars.ts',
        showLastUpdateTime: false,
        beforeDefaultRemarkPlugins: [singleH1],
      },
    ],
    [
      '@docusaurus/plugin-content-docs',
      {
        id: 'israel-municipal',
        path: '../municipal/israel',
        include: ['index.md', 'page.md'],
        routeBasePath: 'municipal/israel',
        sidebarPath: './sidebars.ts',
        showLastUpdateTime: false,
        beforeDefaultRemarkPlugins: [singleH1],
      },
    ],
    [
      '@docusaurus/plugin-content-docs',
      {
        id: 'israel-extension-orders',
        path: '../extension-orders/israel',
        include: ['index.md', 'page.md'],
        routeBasePath: 'extension-orders/israel',
        sidebarPath: './sidebars.ts',
        showLastUpdateTime: false,
        beforeDefaultRemarkPlugins: [singleH1],
      },
    ],
    [
      '@docusaurus/plugin-content-docs',
      {
        id: 'israel-treaties',
        path: '../treaties/israel',
        include: ['index.md', 'page.md'],
        routeBasePath: 'treaties/israel',
        sidebarPath: './sidebars.ts',
        showLastUpdateTime: false,
        beforeDefaultRemarkPlugins: [singleH1],
      },
    ],
    hebrewAsText,
    textPages,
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

  headTags: [{tagName: 'script', attributes: {}, innerHTML: a11yEarly}],

  themeConfig: {
    image: 'img/social-card.jpg',
    colorMode: {
      respectPrefersColorScheme: true,
    },
    navbar: {
      title: 'Codex Civica',
      items: [
        ...READY.map(({pathPrefix, indexLabel, flag}) => ({
          type: 'html' as const,
          position: 'left' as const,
          value: `<a href="/codex-civica${pathPrefix.slice(0, -1)}" class="navbar__link navbar-flag" title="${indexLabel}" aria-label="${indexLabel}">${flag}</a>`,
        })),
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
      copyright: `Codex Civica — content derived from public legislation of ${READY.map(country => country.jsonLdCountryName).join(', ')}`,
    },
    prism: {
      theme: prismThemes.github,
      darkTheme: prismThemes.dracula,
    },
  } satisfies Preset.ThemeConfig,
};

export default config;
