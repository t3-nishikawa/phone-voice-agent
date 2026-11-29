import assert from 'node:assert/strict';
import test from 'node:test';

import { initialState, reduce } from '../app/static/call.js';

const run = (events, from = initialState) => events.reduce(reduce, from);

const connecting = [{ type: 'call' }, { type: 'mic-ready' }];
const inCall = [...connecting, { type: 'started', at: 1_000 }];

test('a call goes idle -> connecting (mic, relay) -> in-call', () => {
  assert.deepEqual(run([{ type: 'call' }]), { phase: 'connecting', step: 'mic' });
  assert.deepEqual(run(connecting), { phase: 'connecting', step: 'relay' });
  assert.deepEqual(run(inCall), { phase: 'in-call', muted: false, agentAudible: false, since: 1_000 });
});

test('the relay starting the call before the mic is ready changes nothing', () => {
  const waiting = run([{ type: 'call' }]);
  assert.equal(reduce(waiting, { type: 'started', at: 1 }), waiting);
});

test('the agent audio level and mute are part of the in-call state', () => {
  const speaking = run([...inCall, { type: 'agent-audio', audible: true }]);
  assert.equal(speaking.agentAudible, true);
  assert.equal(run([{ type: 'agent-audio', audible: false }], speaking).agentAudible, false);
  assert.equal(run([...inCall, { type: 'muted', muted: true }]).muted, true);
});

test('repeating the current level or mute returns the same state, so nothing re-renders', () => {
  const live = run(inCall);
  assert.equal(reduce(live, { type: 'agent-audio', audible: false }), live);
  assert.equal(reduce(live, { type: 'muted', muted: false }), live);
});

test('hanging up ends the call with its duration', () => {
  assert.deepEqual(run([...inCall, { type: 'hang-up', at: 43_000 }]), { phase: 'ended', by: 'user', durationMs: 42_000 });
});

test('the relay closing normally mid-call means the agent hung up; any other close is the network', () => {
  assert.deepEqual(run([...inCall, { type: 'closed', code: 1000, at: 6_000 }]), { phase: 'ended', by: 'agent', durationMs: 5_000 });
  assert.deepEqual(run([...inCall, { type: 'closed', code: 1006, at: 6_000 }]), { phase: 'error', reason: 'network' });
});

test('the relay refusing a call while connecting says why', () => {
  const closed = (code) => run([...connecting, { type: 'closed', code, at: 1 }]);
  assert.deepEqual(closed(1008), { phase: 'error', reason: 'wrong-key' });
  assert.deepEqual(closed(1013), { phase: 'error', reason: 'no-bridge' });
  assert.deepEqual(closed(1006), { phase: 'error', reason: 'network' });
});

test('cancelling while connecting goes back to idle', () => {
  assert.deepEqual(run([...connecting, { type: 'hang-up', at: 1 }]), initialState);
});

test('each failure while live becomes an error with its reason', () => {
  for (const reason of ['mic-denied', 'mic-unavailable', 'network']) {
    assert.deepEqual(run([{ type: 'call' }, { type: 'fail', reason }]), { phase: 'error', reason });
  }
});

test('a new call can start after an end or an error', () => {
  assert.equal(reduce(run([...inCall, { type: 'hang-up', at: 2_000 }]), { type: 'call' }).phase, 'connecting');
  assert.equal(reduce(run([...connecting, { type: 'closed', code: 1008, at: 1 }]), { type: 'call' }).phase, 'connecting');
});

test('events that do not apply to the phase leave the state as it is', () => {
  for (const event of [
    { type: 'mic-ready' },
    { type: 'started', at: 1 },
    { type: 'agent-audio', audible: true },
    { type: 'muted', muted: true },
    { type: 'hang-up', at: 1 },
    { type: 'closed', code: 1006, at: 1 },
    { type: 'fail', reason: 'network' },
  ]) {
    assert.equal(reduce(initialState, event), initialState);
  }
  const ended = run([...inCall, { type: 'hang-up', at: 2_000 }]);
  assert.equal(reduce(ended, { type: 'closed', code: 1000, at: 3_000 }), ended, 'our own close after hanging up is not the agent hanging up');
  const live = run(inCall);
  assert.equal(reduce(live, { type: 'call' }), live);
});
