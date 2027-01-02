import React from 'react';
import clsx from 'clsx';
import Link from '@docusaurus/Link';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import Layout from '@theme/Layout';

const features = [
  {
    title: 'Active-Replica & Partial Resync',
    description: (
      <>
        Fixes full-resync loops after restart, preserves secondary replication IDs across full
        copies, persists per-origin replay marks (<code>repl-replay-marks</code>), and propagates
        blocked <code>XREADGROUP</code> wakeups cleanly.
      </>
    ),
  },
  {
    title: 'Critical Stability & Concurrency Fixes',
    description: (
      <>
        Resolves deterministic <code>clients_timeout_table</code> UAF/deadlocks,{' '}
        <code>redisFork()</code> vs <code>AsyncWorkQueue</code> lock inversion,{' '}
        <code>m_numexpires</code> / <code>BGSAVE</code> crash-loops, and full-ring{' '}
        <code>writeToClient()</code> spin deadlocks.
      </>
    ),
  },
  {
    title: 'Permissive Security Backports',
    description: (
      <>
        Backports 16+ CVEs covering Lua 5.1, networking/auth, HyperLogLog, glob matching, RDB{' '}
        <code>RESTORE</code>, and TLS strictly from BSD-3-Clause / BSD-2-Clause / MIT sources — no
        Redis 7.4+ RSALv2 / SSPLv1 code.
      </>
    ),
  },
];

const upstreamPrs = [
  ['#996', 'Fix clients_timeout_table leak, UAF, and deadlock on early unblock'],
  ['#997', 'Repair m_numexpires counter desync in MVCCRESTORE, snapshots, and RDB'],
  ['#998', 'Fix writeToClient() infinite loop on full replication backlog ring and zero-offset trim'],
  ['#999', 'Fix replication batch start index assertion and stale backlog offset on resize'],
  ['#1000', 'Keep partial resync possible after active-replica restart and full copy'],
  ['#1001', 'fix(streams): propagate blocked XREADGROUP updates after replica replay'],
  ['#1002', 'Persist per-origin replay marks across active-replica restart'],
];

export default function Home() {
  const {siteConfig} = useDocusaurusContext();
  return (
    <Layout
      title={`${siteConfig.title} — Documentation`}
      description="Community-maintained KeyDB 6.3.x fork documentation, release notes, upgrade guide, and upstream reference docs."
    >
      <header className={clsx('hero hero--primary', 'heroBanner')}>
        <div className="container">
          <div className="heroBadge">
            Independent community fork — NOT an official Snap Inc. / Snapchat site
          </div>
          <h1 className="hero__title">{siteConfig.title}</h1>
          <p className="hero__subtitle">{siteConfig.tagline}</p>
          <p>
            Based on <code>Snapchat/KeyDB</code> <code>v6.3.4</code> plus 12 post-release upstream
            commits (<code>603ebb27f</code>). Latest release: <strong>6.3.7</strong>.
          </p>
          <div className="heroButtons">
            <Link className="button button--secondary button--lg" to="/fork/install/">
              Install 6.3.7
            </Link>
            <Link className="button button--outline button--lg" style={{color: '#fff', borderColor: 'rgba(255,255,255,0.6)'}} to="/fork/">
              Why this fork?
            </Link>
            <Link className="button button--outline button--lg" style={{color: '#fff', borderColor: 'rgba(255,255,255,0.6)'}} to="/docs/intro/">
              Reference Docs
            </Link>
            <Link className="button button--outline button--lg" style={{color: '#fff', borderColor: 'rgba(255,255,255,0.6)'}} href="https://github.com/ixbtcom/KeyDB/releases/latest">
              GitHub Releases
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="featureGrid">
          <div className="container">
            <div className="row">
              {features.map((item) => (
                <div key={item.title} className="col col--4 margin-bottom--lg">
                  <div className="card padding--lg" style={{height: '100%'}}>
                    <h3>{item.title}</h3>
                    <p>{item.description}</p>
                  </div>
                </div>
              ))}
            </div>

            <div className="row margin-top--md">
              <div className="col col--7 margin-bottom--lg">
                <h2>Submitted upstream pull requests</h2>
                <p>
                  Core fixes from this fork have been opened against{' '}
                  <a href="https://github.com/Snapchat/KeyDB">Snapchat/KeyDB</a> (currently open):
                </p>
                <table>
                  <thead>
                    <tr>
                      <th>PR</th>
                      <th>Title</th>
                    </tr>
                  </thead>
                  <tbody>
                    {upstreamPrs.map(([num, title]) => (
                      <tr key={num}>
                        <td>
                          <a href={`https://github.com/Snapchat/KeyDB/pull/${num.slice(1)}`}>
                            {num}
                          </a>
                        </td>
                        <td>{title}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="col col--5 margin-bottom--lg">
                <h2>Quick links</h2>
                <ul>
                  <li>
                    <Link to="/fork/install/">Install 6.3.7 (.deb packages &amp; source build)</Link>
                  </li>
                  <li>
                    <Link to="/fork/upgrade/">Upgrade notes (6.3.4/6.3.5 -&gt; 6.3.6 -&gt; 6.3.7)</Link>
                  </li>
                  <li>
                    <Link to="/fork/changes/">Release highlights (6.3.5 – 6.3.7)</Link>
                  </li>
                  <li>
                    <Link to="/docs/active-rep/">Active Replication reference</Link>
                  </li>
                  <li>
                    <Link to="/docs/multi-master/">Multi-Master reference</Link>
                  </li>
                  <li>
                    <a href="https://github.com/ixbtcom/KeyDB/blob/main/PATCHES.md">
                      Full patch provenance (PATCHES.md)
                    </a>
                  </li>
                  <li>
                    <a href="https://github.com/ixbtcom/KeyDB/blob/main/CHANGELOG.md">
                      Release notes (CHANGELOG.md)
                    </a>
                  </li>
                </ul>
                <div className="alert alert--warning margin-top--md" role="alert">
                  <strong>Upgrading from 6.3.5 or older?</strong> Upgrade to{' '}
                  <strong>6.3.6 first</strong>, then to 6.3.7, and always pause with{' '}
                  <code>CLIENT PAUSE &lt;ms&gt; ALL</code> (never <code>WRITE</code>). See{' '}
                  <Link to="/fork/upgrade/">Upgrade notes</Link>.
                </div>
                <p className="licenseNote">
                  Server code license: <strong>BSD-3-Clause</strong> (<code>COPYING</code>).
                  Documentation license: <strong>CC-BY-SA-4.0</strong> (adapted from{' '}
                  <code>Snapchat/KeyDB-docs</code>, modified).
                </p>
              </div>
            </div>
          </div>
        </section>
      </main>
    </Layout>
  );
}
