const test = require('node:test');
const assert = require('node:assert');
const { load } = require('./page');

test('reconnects with the same token after a drop', () => {
  const page = load();
  page.socket().drop();
  page.runTimers();
  assert.strictEqual(page.sockets.length, 2);
  assert.strictEqual(page.socket().url, 'ws://mac:8000/ws?token=ABC');
});

test('reconnects once when the screen wakes up', () => {
  const page = load();
  page.socket().drop();
  page.listeners.visibilitychange();
  page.runTimers();
  assert.strictEqual(page.sockets.length, 2);
});

test('keeps a live connection when the screen wakes up', () => {
  const page = load();
  page.listeners.visibilitychange();
  assert.strictEqual(page.sockets.length, 1);
});
