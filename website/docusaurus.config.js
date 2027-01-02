// @ts-check
const {themes: prismThemes} = require('prism-react-renderer');

/** @type {import('@docusaurus/types').Config} */
const config = {
  title: 'KeyDB (ixbtcom Fork)',
  tagline: 'Community-maintained continuation of KeyDB 6.3.x — stability, active-replica & security fixes',
  favicon: 'img/logo.svg',

  url: 'https://ixbtcom.github.io',
  baseUrl: '/KeyDB/',
  organizationName: 'ixbtcom',
  projectName: 'KeyDB',
  trailingSlash: true,

  onBrokenLinks: 'throw',
  onBrokenAnchors: 'throw',

  markdown: {
    format: 'detect',
    hooks: {
      onBrokenMarkdownLinks: 'throw',
      onBrokenMarkdownImages: 'throw',
    },
  },

  i18n: {
    defaultLocale: 'en',
    locales: ['en'],
  },

  presets: [
    [
      'classic',
      /** @type {import('@docusaurus/preset-classic').Options} */
      ({
        docs: {
          path: '../docs',
          routeBasePath: 'docs',
          sidebarPath: require.resolve('./sidebars.js'),
          exclude: ['README.md', 'LICENSE'],
          editUrl: 'https://github.com/ixbtcom/KeyDB/edit/main/docs/',
        },
        blog: false,
        theme: {
          customCss: require.resolve('./src/css/custom.css'),
        },
      }),
    ],
  ],

  plugins: [
    [
      '@docusaurus/plugin-content-docs',
      {
        id: 'fork',
        path: './fork-docs',
        routeBasePath: 'fork',
        sidebarPath: require.resolve('./sidebarsFork.js'),
        editUrl: 'https://github.com/ixbtcom/KeyDB/edit/main/website/fork-docs/',
      },
    ],
  ],

  themes: [
    [
      require.resolve('@easyops-cn/docusaurus-search-local'),
      /** @type {import('@easyops-cn/docusaurus-search-local').PluginOptions} */
      ({
        hashed: true,
        language: ['en'],
        indexDocs: true,
        indexBlog: false,
        indexPages: true,
        docsDir: ['../docs', './fork-docs'],
        docsRouteBasePath: ['docs', 'fork'],
        highlightSearchTermsOnTargetPage: true,
      }),
    ],
  ],

  themeConfig:
    /** @type {import('@docusaurus/preset-classic').ThemeConfig} */
    ({
      colorMode: {
        defaultMode: 'light',
        disableSwitch: false,
        respectPrefersColorScheme: true,
      },
      announcementBar: {
        id: 'fork_disclaimer',
        content:
          'Community-maintained fork (<strong>ixbtcom/KeyDB 6.3.7</strong>) — not an official Snap Inc. / Snapchat release. <a href="/KeyDB/fork/">See what changed since v6.3.4</a>.',
        backgroundColor: '#1e293b',
        textColor: '#f8fafc',
        isCloseable: false,
      },
      navbar: {
        title: 'KeyDB (ixbtcom Fork)',
        logo: {
          alt: 'KeyDB Fork Logo',
          src: 'img/logo.svg',
        },
        items: [
          {
            to: '/fork/',
            label: 'Fork',
            position: 'left',
          },
          {
            to: '/fork/install/',
            label: 'Install 6.3.7',
            position: 'left',
          },
          {
            to: '/fork/upgrade/',
            label: 'Upgrade',
            position: 'left',
          },
          {
            to: '/docs/intro/',
            label: 'Reference Docs',
            position: 'left',
          },
          {
            href: 'https://github.com/ixbtcom/KeyDB/releases/latest',
            label: 'Releases',
            position: 'right',
          },
          {
            href: 'https://github.com/ixbtcom/KeyDB',
            label: 'GitHub',
            position: 'right',
          },
        ],
      },
      footer: {
        style: 'dark',
        links: [
          {
            title: 'ixbtcom/KeyDB Fork',
            items: [
              {label: 'Overview & Why this fork', to: '/fork/'},
              {label: 'Install 6.3.7', to: '/fork/install/'},
              {label: 'Upgrade Notes', to: '/fork/upgrade/'},
              {label: 'Changes & Upstream PRs', to: '/fork/changes/'},
            ],
          },
          {
            title: 'Reference Docs',
            items: [
              {label: 'Introduction', to: '/docs/intro/'},
              {label: 'Active Replication', to: '/docs/active-rep/'},
              {label: 'Multi-Master', to: '/docs/multi-master/'},
              {label: 'Configuration File', to: '/docs/config-file/'},
            ],
          },
          {
            title: 'Project',
            items: [
              {label: 'GitHub Releases', href: 'https://github.com/ixbtcom/KeyDB/releases'},
              {label: 'PATCHES.md', href: 'https://github.com/ixbtcom/KeyDB/blob/main/PATCHES.md'},
              {label: 'CHANGELOG.md', href: 'https://github.com/ixbtcom/KeyDB/blob/main/CHANGELOG.md'},
              {label: 'Upstream Snapchat/KeyDB', href: 'https://github.com/Snapchat/KeyDB'},
            ],
          },
        ],
        copyright: `Independent community-maintained fork of Snapchat/KeyDB — not affiliated with Snap Inc. / Snapchat.<br/>Docs adapted from <a href="https://github.com/Snapchat/KeyDB-docs/tree/3fef1d1717dadc8aae7d7e5ed2810072ed2f9a6e">Snapchat/KeyDB-docs</a> (commit <code>3fef1d17</code>, modified from upstream) under <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC-BY-SA-4.0</a> (<a href="https://github.com/ixbtcom/KeyDB/blob/main/docs/LICENSE">LICENSE</a>).<br/>KeyDB server source code is licensed separately under <a href="https://github.com/ixbtcom/KeyDB/blob/main/COPYING">BSD-3-Clause</a>.`,
      },
      prism: {
        theme: prismThemes.github,
        darkTheme: prismThemes.dracula,
        additionalLanguages: ['bash', 'ini', 'lua', 'json'],
      },
    }),
};

module.exports = config;
