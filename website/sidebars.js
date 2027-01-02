// Derived from Snapchat/KeyDB-docs sidebars.js (commit 3fef1d1717dadc8aae7d7e5ed2810072ed2f9a6e).
// Upstream Snapchat/EQ-Alpha distribution and support channels (download, ppa-deb, rpm,
// docker-*, support, coming-soon, open-source-getting-started, ami) are intentionally
// omitted from the main navigation because they do not represent ixbtcom/KeyDB channels.

/** @type {import('@docusaurus/plugin-content-docs').SidebarsConfig} */
const sidebars = {
  docs: [
    {
      type: 'category',
      label: 'KeyDB Docs',
      collapsed: false,
      items: ['intro', 'about', 'compatibility'],
    },
    {
      type: 'category',
      label: 'Getting Started',
      collapsed: false,
      items: [
        {type: 'link', label: 'Install ixbtcom/KeyDB 6.3.7', href: '/fork/install/'},
        'build',
        'first-test',
        'migration',
        'config-file',
        'intro-admin',
      ],
    },
    {
      type: 'category',
      label: 'Benchmarking',
      items: ['benchmarking', 'keydbdiagnostictool', 'latency', 'latency-monitor'],
    },
    {
      type: 'category',
      label: 'Server Infrastructure',
      items: [
        'active-rep',
        'multi-master',
        'replication',
        'cluster-spec',
        'cluster-man',
        'cluster-create',
        'cluster-tutorial',
        'sentinel',
        'sentinel-clients',
        'mvcc',
      ],
    },
    {
      type: 'category',
      label: 'Data Types & Commands',
      items: [
        'commands',
        'pubsub',
        'transactions',
        'data-types-intro',
        'data-types',
        'indexes',
        'signals',
        'notifications',
        'pipelining',
        'streams-intro',
        'partitioning',
        'mass-insert',
      ],
    },
    {
      type: 'category',
      label: 'Configuration',
      collapsed: true,
      items: ['flash', 'flash-sizing', 'persistence', 'client-side-caching', 'lru-cache'],
    },
    {
      type: 'category',
      label: 'Load Balancers',
      items: ['haproxy'],
    },
    {
      type: 'category',
      label: 'Security',
      items: ['security', 'acl', 'encryption'],
    },
    {
      type: 'category',
      label: 'Troubleshooting',
      items: ['debugging', 'ldb'],
    },
    {
      type: 'category',
      label: 'Clients/APIs/Protocols',
      items: ['clients', 'keydbcli', 'protocol', 'gopher'],
    },
    {
      type: 'category',
      label: 'More',
      items: [
        {type: 'link', label: 'ixbtcom/KeyDB Releases', href: 'https://github.com/ixbtcom/KeyDB/releases'},
        'ARM',
        'faq',
        'memory-optimization',
        'license',
      ],
    },
  ],
};

module.exports = sidebars;
