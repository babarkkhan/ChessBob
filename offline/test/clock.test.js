import assert from 'node:assert/strict';
import test from 'node:test';
import { ChessClock, formatClock } from '../ui/clock.js';

test('White starts and only the active side loses time', () => {
  let time = 200;
  const clock = new ChessClock(300_000, () => time);
  time += 2_500;
  assert.deepEqual(clock.read(), { w: 297_500, b: 300_000, active: 'w', paused: false });
  clock.switchTo('b');
  time += 1_200;
  assert.deepEqual(clock.read(), { w: 297_500, b: 298_800, active: 'b', paused: false });
});

test('pause, resume, and takeback never return spent time', () => {
  let time = 0;
  const clock = new ChessClock(180_000, () => time);
  time = 3_000;
  clock.switchTo('b');
  time = 4_500;
  clock.togglePause();
  time = 80_000;
  assert.deepEqual(clock.read(), { w: 177_000, b: 178_500, active: 'b', paused: true });
  clock.switchTo('w');
  assert.deepEqual(clock.read(), { w: 177_000, b: 178_500, active: 'w', paused: true });
  clock.togglePause();
  time += 500;
  assert.equal(clock.read().w, 176_500);
});

test('expiry clamps at zero and stopping freezes the final clocks', () => {
  let time = 0;
  const clock = new ChessClock(10_000, () => time);
  time = 9_999;
  assert.equal(formatClock(clock.read().w), '0:01');
  time = 12_000;
  assert.equal(formatClock(clock.read().w), '0:00');
  clock.stop();
  time = 60_000;
  assert.deepEqual(clock.read(), { w: 0, b: 10_000, active: null, paused: false });
  assert.equal(formatClock(300_000), '5:00');
});
