import {themes as prismThemes} from 'prism-react-renderer';
import type {Config} from '@docusaurus/types';
import type * as Preset from '@docusaurus/preset-classic';
import fs from 'fs';
import path from 'path';
import COUNTRIES from './src/countries';
import crossLinks from './scripts/remark-cross-links';
import textPages, {pagesOf} from './scripts/text-pages';
import {EARLY as a11yEarly} from './src/a11ySettings';
import groupPages from './scripts/group-pages';
import siteMap from './scripts/site-map';
import singleH1 from './scripts/remark-single-h1';
import {remarkFutureNotes} from './scripts/future-notes';

const ROOT = path.join(__dirname, '..');

// Every collection of every country, with the folder of its files; see src/countries.
const COLLECTIONS = COUNTRIES.flatMap(country => Object.entries(country.collections as Record<string, any>)
  .map(([name, collection]) => ({
    country, name, ...collection, files: collection.files ?? collection.path,
    about: require(`./scripts/countries/${country.key}`)[name],
  })));
const collectionOfFile = (file: string) => COLLECTIONS.find(({files}) => path.dirname(file) === path.join(ROOT, files));

const READY = COUNTRIES.filter(country => country.ready);
const isDraft = (url: string) =>
  COLLECTIONS.some(({country, path: route}) => !country.ready && `${url}/`.includes(`/${route}/`));

function textAt(url: string): string {
  const collection = COLLECTIONS.find(({path: route}) => url.includes(`/${route}/`));
  const file = collection && path.join(ROOT, collection.files, `${url.split('/').pop()}.md`);
  return file && fs.existsSync(file) ? fs.readFileSync(file, 'utf8') : '';
}

const isCopy = (url: string) => COLLECTIONS.some(({path: route, about}) => url.includes(`/${route}/`) && about.sameAs?.[url.split('/').pop()!]);
const isMissing = (url: string) => /^missing_text: true$/m.test(textAt(url).split('\n---', 1)[0]);

function textDate(url: string): string | null {
  const day = textAt(url).match(/^source_revised_at: "(\d{4}-\d\d-\d\d)/m)?.[1] ?? null;
  // The ministry's list has slips such as 1967. Google calls a day before 1970 invalid, and no list is as old as 1990.
  return day && day > '1990' && day <= new Date().toISOString().slice(0, 10) ? day : null;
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

// Puts src/components/PageDefaults.jsx in place of a part of Docusaurus that has no setting.
function pageDefaults() {
  return {
    name: 'page-defaults',
    configureWebpack(_config: any, _isServer: boolean, {currentBundler}: any) {
      return {plugins: [new currentBundler.instance.NormalModuleReplacementPlugin(
        /^\.\/SiteMetadataDefaults$/, path.join(__dirname, 'src/components/PageDefaults.jsx'))]};
    },
  };
}

// The first collection belongs to the preset; each of the others is an instance of the plugin.
const docsOf = ({files, path: route, mould}: any) => ({
  path: `../${files}`,
  routeBasePath: route,
  ...(mould && {include: ['index.md', 'page.md']}), // the texts themselves: scripts/text-pages.js
  sidebarPath: './sidebars.ts',
  showLastUpdateTime: false,
  beforeDefaultRemarkPlugins: [singleH1, remarkFutureNotes, crossLinks],
});

// The laws and regulations whose earlier wordings aren't ready, of each country that has some: a history stands in
// static/history/<country>/<id>.json (the ids of the two differ),
// and is good only for the version of the text that it was made from.
const histories = Object.fromEntries(COUNTRIES.filter(({key}) => fs.existsSync(path.join(__dirname, 'static/history', key))).map(({key}) => {
  const folder = path.join(__dirname, 'static/history', key);
  const texts = ['laws', 'regulations'].filter(kind => fs.existsSync(path.join(__dirname, '..', kind, key))).flatMap(kind =>
    fs.readdirSync(path.join(__dirname, '..', kind, key)).filter(file => file.endsWith('.md') && !/^(index|page)\./.test(file)).map(file => [kind, file.slice(0, -3)]));
  const without = texts.filter(([kind, id]) => {
    const history = path.join(folder, `${id}.json`);
    if (!fs.existsSync(history)) return true;
    const revision = /"revision":\s*"(\d+)"/.exec(fs.readFileSync(history, 'utf8'))?.[1];
    return !textAt(`/${kind}/${key}/${id}`).includes(`\nsource_revision: "${revision}"\n`);
  }).map(([, id]) => id);
  if (without.length) console.warn(`${key}: ${without.length} texts have no history of this version of their text.`);
  return [key, {without}];
}));

const config: Config = {
  customFields: {histories},
  title: 'Codex Civica',
  tagline: 'Civic legislation, made readable.',
  favicon: 'img/favicon.png',

  future: {
    v4: true,
  },

  url: 'https://codexcivica.org',
  baseUrl: '/',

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
      const collection = collectionOfFile(filePath);
      if (!collection) return result;
      const law = collection.about.describe(result.frontMatter, result.content);
      Object.assign(result.frontMatter, {
        law, title: law.name, description: law.description, displayed_sidebar: 'lawsSidebar',
        ...collection.about.page?.(path.basename(filePath, '.md')),
      });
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
          ...docsOf(COLLECTIONS[0]),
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
              .filter(item => !isMissing(item.url) && !isCopy(item.url)) // only says that the text is missing, or the same as another page
              .map(item => ({...item, lastmod: textDate(item.url)})),
        },
        theme: {
          customCss: ['./src/css/custom.css', './src/css/accessibility.css'],
        },
      } satisfies Preset.Options,
    ],
  ],

  plugins: [
    ...COLLECTIONS.slice(1).map(collection =>
      ['@docusaurus/plugin-content-docs', {id: `${collection.country.key}-${collection.name}`, ...docsOf(collection)}] as [string, any]),
    hebrewAsText,
    pageDefaults,
    textPages,
    siteMap,
    groupPages,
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
    image: 'img/preview.jpg',
    colorMode: {
      respectPrefersColorScheme: true,
    },
    navbar: {
      title: 'Codex Civica',
      items: [
        {
          href: 'https://justsocial.io',
          label: 'by JustSocial',
          position: 'left',
          className: 'by-justsocial',
        },
        ...READY.map(({collections: {laws}, flag}) => ({
          type: 'html' as const,
          position: 'left' as const,
          value: `<a href="/${laws.path}" class="navbar__link navbar-flag" title="${laws.indexLabel}" aria-label="${laws.indexLabel}">${flag}</a>`,
        })),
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
            {label: 'Site map', to: '/site-map'},
          ],
        },
      ],
      copyright: 'Codex Civica — Civic legislation, made readable.',
    },
    prism: {
      theme: prismThemes.github,
      darkTheme: prismThemes.dracula,
    },
  } satisfies Preset.ThemeConfig,
};

export default config;
