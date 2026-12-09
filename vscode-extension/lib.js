'use strict';
// Pure logic of the LeafGit extension: no `vscode` import, so `node --test` can run it.

const REF_SCHEME = 'leafgit-ref';
const GH_SCHEME = 'leafgit-gh';
const WORKTREE = 'WORKTREE';

/** A server address that is safe to call: http(s) only, no trailing slash. */
function normalizeServer(value) {
  let url;
  try {
    url = new URL(String(value || '').trim());
  } catch (_) {
    throw new Error('LeafGit server address is not a URL: ' + value);
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') {
    throw new Error('LeafGit server address must start with http:// or https://');
  }
  return (url.origin + url.pathname).replace(/\/+$/, '');
}

function buildUrl(server, path, params) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params || {})) {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value));
  }
  const text = query.toString();
  return normalizeServer(server) + path + (text ? '?' + text : '');
}

function headers(token, json) {
  const out = {};
  if (token) out['x-leafgit-token'] = token;
  if (json) out['content-type'] = 'application/json';
  return out;
}

/** The virtual document of a file at a ref: `leafgit-ref:/dir/file.tex?ref=<ref>`. */
function refUriParts(ref, path) {
  return { scheme: REF_SCHEME, path: '/' + path, query: new URLSearchParams({ ref }).toString() };
}

function parseRefUri(path, query) {
  const ref = new URLSearchParams(query).get('ref');
  if (!ref || !path.startsWith('/')) throw new Error('Not a LeafGit file address');
  return { ref, path: path.slice(1) };
}

/** `leafgit-gh:/issues/12.md` and `/pulls/3.md` are the pages of GitHub items. */
function ghUriPath(kind, number) {
  return `/${kind}/${number}.md`;
}

function parseGhUri(path) {
  const m = /^\/(issues|pulls)\/(\d+)\.md$/.exec(path);
  if (!m) throw new Error('Not a LeafGit GitHub address');
  return { kind: m[1], number: Number(m[2]) };
}

const STATUS_LETTER = {
  modified: 'M', added: 'A', deleted: 'D', renamed: 'R', copied: 'C', untracked: 'U',
};

function changeLabel(change) {
  return `${STATUS_LETTER[change.status] || '?'}${change.staged ? ' (staged)' : ''}`;
}

/** What a diff compares: HEAD against the working tree, or a deleted/new side is empty. */
function diffSides(change) {
  return {
    left: change.status === 'added' || change.status === 'untracked' ? null : 'HEAD',
    right: change.status === 'deleted' ? null : WORKTREE,
  };
}

function commitDiffSides(commit, file) {
  return {
    left: file.status === 'added' || !commit.parent ? null : { ref: commit.parent, path: file.old || file.path },
    right: file.status === 'deleted' ? null : { ref: commit.sha, path: file.path },
  };
}

/** Folder tree of a flat path list: [{name, path, children|null}], folders first. */
function buildTree(paths) {
  const root = { children: new Map() };
  for (const full of paths) {
    let node = root;
    const parts = full.split('/');
    parts.forEach((name, i) => {
      if (!node.children.has(name)) {
        node.children.set(name, { name, path: parts.slice(0, i + 1).join('/'), children: i < parts.length - 1 ? new Map() : null });
      }
      node = node.children.get(name);
    });
  }
  const finish = map => [...map.values()]
    .map(n => ({ name: n.name, path: n.path, children: n.children ? finish(n.children) : null }))
    .sort((a, b) => (a.children ? 0 : 1) - (b.children ? 0 : 1) || a.name.localeCompare(b.name));
  return finish(root.children);
}

/** Query of a `vscode://leafgit.leafgit/open?server=...` link: a server to offer, never to trust. */
function parseOpenLink(query) {
  const server = new URLSearchParams(query).get('server');
  return server ? normalizeServer(server) : null;
}

function issueMarkdown(kind, item) {
  const who = item.author && item.author.login ? item.author.login : 'unknown';
  const lines = [`# #${item.number} ${item.title}`, '', `${item.state} · ${who}`];
  if (item.headRefName) lines.push(`${item.headRefName} → ${item.baseRefName}`);
  lines.push('', item.body || '_No description._');
  for (const c of item.comments || []) {
    lines.push('', '---', `**${(c.author && c.author.login) || 'unknown'}**`, '', c.body || '');
  }
  return lines.join('\n') + '\n';
}

module.exports = {
  REF_SCHEME, GH_SCHEME, WORKTREE, normalizeServer, buildUrl, headers, refUriParts, parseRefUri,
  ghUriPath, parseGhUri, changeLabel, diffSides, commitDiffSides, buildTree, parseOpenLink,
  issueMarkdown,
};
