'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const lib = require('../lib.js');

test('normalizeServer accepts http(s) only and drops the trailing slash', () => {
  assert.equal(lib.normalizeServer('http://127.0.0.1:8765/'), 'http://127.0.0.1:8765');
  assert.equal(lib.normalizeServer(' https://pc.example/leaf// '), 'https://pc.example/leaf');
  assert.throws(() => lib.normalizeServer('file:///etc'), /http/);
  assert.throws(() => lib.normalizeServer('not a url'), /not a URL/);
  assert.throws(() => lib.normalizeServer(undefined), /not a URL/);
});

test('buildUrl encodes parameters and skips empty ones', () => {
  assert.equal(
    lib.buildUrl('http://h:1', '/api/scm/file', { path: 'a b/c.tex', ref: 'x&y', skip: '', n: 0 }),
    'http://h:1/api/scm/file?path=a+b%2Fc.tex&ref=x%26y&n=0',
  );
  assert.equal(lib.buildUrl('http://h:1/', '/api/x'), 'http://h:1/api/x');
});

test('headers carry the token only when there is one', () => {
  assert.deepEqual(lib.headers('', false), {});
  assert.deepEqual(lib.headers('t', true), { 'x-leafgit-token': 't', 'content-type': 'application/json' });
});

test('ref addresses round-trip, including odd refs', () => {
  const parts = lib.refUriParts('feature/a b', 'sections/intro.tex');
  assert.equal(parts.scheme, 'leafgit-ref');
  assert.deepEqual(lib.parseRefUri(parts.path, parts.query), { ref: 'feature/a b', path: 'sections/intro.tex' });
  assert.throws(() => lib.parseRefUri('/x', ''), /Not a LeafGit/);
  assert.throws(() => lib.parseRefUri('x', 'ref=HEAD'), /Not a LeafGit/);
});

test('GitHub addresses round-trip and reject others', () => {
  assert.deepEqual(lib.parseGhUri(lib.ghUriPath('issues', 12)), { kind: 'issues', number: 12 });
  assert.deepEqual(lib.parseGhUri(lib.ghUriPath('pulls', 3)), { kind: 'pulls', number: 3 });
  assert.throws(() => lib.parseGhUri('/issues/x.md'), /Not a LeafGit/);
});

test('change labels and diff sides', () => {
  assert.equal(lib.changeLabel({ status: 'modified', staged: false }), 'M');
  assert.equal(lib.changeLabel({ status: 'added', staged: true }), 'A (staged)');
  assert.equal(lib.changeLabel({ status: 'weird', staged: false }), '?');
  assert.deepEqual(lib.diffSides({ status: 'modified' }), { left: 'HEAD', right: 'WORKTREE' });
  assert.deepEqual(lib.diffSides({ status: 'untracked' }), { left: null, right: 'WORKTREE' });
  assert.deepEqual(lib.diffSides({ status: 'deleted' }), { left: 'HEAD', right: null });
});

test('commit diff sides use the first parent and the old name of a rename', () => {
  const commit = { sha: 'c1', parent: 'p1' };
  assert.deepEqual(lib.commitDiffSides(commit, { status: 'renamed', path: 'n', old: 'o' }), {
    left: { ref: 'p1', path: 'o' }, right: { ref: 'c1', path: 'n' },
  });
  assert.deepEqual(lib.commitDiffSides(commit, { status: 'added', path: 'n' }).left, null);
  assert.equal(lib.commitDiffSides(commit, { status: 'deleted', path: 'n' }).right, null);
  assert.equal(lib.commitDiffSides({ sha: 'c1', parent: '' }, { status: 'modified', path: 'n' }).left, null);
});

test('buildTree nests folders and sorts them first', () => {
  const tree = lib.buildTree(['main.tex', 'sections/b.tex', 'sections/a.tex', 'a.bib', 'sections/deep/x.tex']);
  assert.deepEqual(tree.map(n => n.name), ['sections', 'a.bib', 'main.tex']);
  assert.deepEqual(tree[0].children.map(n => n.name), ['deep', 'a.tex', 'b.tex']);
  assert.equal(tree[0].children[1].path, 'sections/a.tex');
  assert.equal(tree[1].children, null);
  assert.deepEqual(lib.buildTree([]), []);
});

test('open links offer a server and reject anything but http(s)', () => {
  assert.equal(lib.parseOpenLink('server=http%3A%2F%2F127.0.0.1%3A9000%2F'), 'http://127.0.0.1:9000');
  assert.equal(lib.parseOpenLink(''), null);
  assert.throws(() => lib.parseOpenLink('server=javascript%3Aalert(1)'), /http/);
});

test('issue and pull request pages', () => {
  const md = lib.issueMarkdown('issues', {
    number: 4, title: 'Typo', state: 'OPEN', author: { login: 'ann' }, body: '', comments: [{ author: null, body: 'me too' }],
  });
  assert.match(md, /^# #4 Typo/);
  assert.match(md, /_No description._/);
  assert.match(md, /\*\*unknown\*\*/);
  const pr = lib.issueMarkdown('pulls', { number: 5, title: 'T', state: 'OPEN', headRefName: 'a', baseRefName: 'main', body: 'b' });
  assert.match(pr, /a → main/);
  assert.match(pr, /unknown/);
});
