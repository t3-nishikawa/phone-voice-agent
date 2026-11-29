import assert from 'node:assert/strict';
import test from 'node:test';

import { initialState, parseAgentState, reduce } from '../static/call.js';

const run = (events, from = initialState) => events.reduce(reduce, from);

const user = (text, final) => ({ type: 'transcript', segment: { id: 'SG_user', speaker: 'user', text, final } });
const agent = (text, final) => ({ type: 'transcript', segment: { id: 'SG_agent', speaker: 'agent', text, final } });

const inCall = [{ type: 'call' }, { type: 'room-connected' }, { type: 'agent-joined', agent: 'initializing', at: 1_000 }];

test('a call goes idle -> connecting -> in-call and follows the agent state', () => {
  assert.deepEqual(run([{ type: 'call' }]), { phase: 'connecting', step: 'room', transcript: [] });
  assert.deepEqual(run([{ type: 'call' }, { type: 'room-connected' }]), { phase: 'connecting', step: 'agent', transcript: [] });

  const states = [];
  let state = run(inCall);
  for (const next of ['listening', 'thinking', 'speaking', 'listening']) {
    state = reduce(state, { type: 'agent-state', agent: next });
    states.push(`${state.phase}:${state.agent}`);
  }
  assert.deepEqual(states, ['in-call:listening', 'in-call:thinking', 'in-call:speaking', 'in-call:listening']);
  assert.equal(state.muted, false);
});

test('interim text updates its segment in place and the final text replaces it', () => {
  const state = run([
    ...inCall,
    agent('お電話', false),
    agent('お電話ありがとうございます。', true),
    user('明日の', false),
    user('明日の天気を教えてください。', true),
  ]);
  assert.deepEqual(state.transcript, [
    { id: 'SG_agent', speaker: 'agent', text: 'お電話ありがとうございます。', final: true },
    { id: 'SG_user', speaker: 'user', text: '明日の天気を教えてください。', final: true },
  ]);
});

test('hanging up ends the call with its duration and keeps the transcript', () => {
  const state = run([...inCall, agent('こんにちは。', true), { type: 'hang-up', at: 43_000 }]);
  assert.deepEqual(state, {
    phase: 'ended',
    by: 'user',
    durationMs: 42_000,
    transcript: [{ id: 'SG_agent', speaker: 'agent', text: 'こんにちは。', final: true }],
  });
});

test('the agent leaving ends the call', () => {
  const state = run([...inCall, { type: 'agent-left', at: 5_000 }]);
  assert.equal(state.phase, 'ended');
  assert.equal(state.by, 'agent');
});

test('cancelling while connecting goes back to idle', () => {
  assert.deepEqual(run([{ type: 'call' }, { type: 'room-connected' }, { type: 'hang-up', at: 1 }]), initialState);
});

test('each failure while live becomes an error with its reason', () => {
  for (const reason of ['mic-denied', 'mic-unavailable', 'network']) {
    assert.deepEqual(run([{ type: 'call' }, { type: 'fail', reason }]), { phase: 'error', reason, transcript: [] });
  }
  const dropped = run([...inCall, user('もしもし', true), { type: 'fail', reason: 'network' }]);
  assert.equal(dropped.phase, 'error');
  assert.equal(dropped.reason, 'network');
  assert.equal(dropped.transcript.length, 1, 'what was said before the drop stays readable');
});

test('no agent joining in time is an error only while still waiting for one', () => {
  const waiting = run([{ type: 'call' }, { type: 'room-connected' }]);
  assert.deepEqual(reduce(waiting, { type: 'agent-timeout' }), { phase: 'error', reason: 'no-agent', transcript: [] });
  const joined = run(inCall);
  assert.equal(reduce(joined, { type: 'agent-timeout' }), joined, 'a timer that fires after the agent joined changes nothing');
});

test('a new call starts from an empty transcript', () => {
  const ended = run([...inCall, user('もしもし', true), { type: 'hang-up', at: 2_000 }]);
  assert.deepEqual(reduce(ended, { type: 'call' }), { phase: 'connecting', step: 'room', transcript: [] });
  const failed = run([{ type: 'call' }, { type: 'agent-timeout' }]);
  assert.equal(reduce(failed, { type: 'call' }).phase, 'connecting');
});

test('events that do not apply to the phase leave the state as it is', () => {
  const idle = initialState;
  for (const event of [
    { type: 'agent-state', agent: 'speaking' },
    { type: 'muted', muted: true },
    user('x', true),
    { type: 'hang-up', at: 1 },
    { type: 'fail', reason: 'network' },
  ]) {
    assert.equal(reduce(idle, event), idle);
  }
  const ended = run([...inCall, { type: 'hang-up', at: 2_000 }]);
  assert.equal(reduce(ended, { type: 'fail', reason: 'network' }), ended, 'our own disconnect after hanging up is not a failure');
  const live = run(inCall);
  assert.equal(reduce(live, { type: 'call' }), live);
  assert.equal(reduce(run([{ type: 'call' }]), { type: 'agent-left', at: 1 }).phase, 'connecting');
});

test('mute is part of the in-call state', () => {
  assert.equal(run([...inCall, { type: 'muted', muted: true }]).muted, true);
  assert.equal(run([...inCall, { type: 'muted', muted: true }, { type: 'muted', muted: false }]).muted, false);
});

test('only the agent states LiveKit Agents publishes are accepted', () => {
  for (const s of ['initializing', 'idle', 'listening', 'thinking', 'speaking']) assert.equal(parseAgentState(s), s);
  for (const s of [undefined, '', 'Speaking', 'away']) assert.equal(parseAgentState(s), null);
});
