// The call as one state machine: reduce(state, event) -> state. It is pure; app.js runs the
// side effects (microphone, audio, the relay's WebSocket, timers) and renders whatever state comes out.

/**
 * @typedef {'mic-denied' | 'mic-unavailable' | 'wrong-key' | 'no-bridge' | 'network'} FailReason
 * @typedef {{ phase: 'idle' }
 *   | { phase: 'connecting', step: 'mic' | 'relay' }
 *   | { phase: 'in-call', muted: boolean, agentAudible: boolean, since: number }
 *   | { phase: 'ended', by: 'user' | 'agent', durationMs: number }
 *   | { phase: 'error', reason: FailReason }} CallState
 * @typedef {{ type: 'call' }
 *   | { type: 'mic-ready' }
 *   | { type: 'started', at: number }
 *   | { type: 'agent-audio', audible: boolean }
 *   | { type: 'muted', muted: boolean }
 *   | { type: 'hang-up', at: number }
 *   | { type: 'closed', code: number, at: number }
 *   | { type: 'fail', reason: FailReason }} CallEvent
 */

// The codes the relay closes the socket with (relay/app/main.py). Anything else is the network.
const CLOSE_NORMAL = 1000;
const CLOSE_REASONS = { 1008: 'wrong-key', 1013: 'no-bridge' };

/** @type {CallState} */
export const initialState = Object.freeze({ phase: 'idle' });

/** @param {CallState} state */
export function isLive(state) {
  return state.phase === 'connecting' || state.phase === 'in-call';
}

/**
 * @param {CallState} state
 * @param {CallEvent} event
 * @returns {CallState} the same object when the event changes nothing
 */
export function reduce(state, event) {
  switch (event.type) {
    case 'call':
      return isLive(state) ? state : { phase: 'connecting', step: 'mic' };
    case 'mic-ready':
      return state.phase === 'connecting' ? { phase: 'connecting', step: 'relay' } : state;
    case 'started':
      if (state.phase !== 'connecting' || state.step !== 'relay') return state;
      return { phase: 'in-call', muted: false, agentAudible: false, since: event.at };
    case 'agent-audio':
      return state.phase === 'in-call' && state.agentAudible !== event.audible ? { ...state, agentAudible: event.audible } : state;
    case 'muted':
      return state.phase === 'in-call' && state.muted !== event.muted ? { ...state, muted: event.muted } : state;
    case 'hang-up':
      if (state.phase === 'connecting') return initialState;
      return state.phase === 'in-call' ? ended(state, 'user', event.at) : state;
    case 'closed':
      if (state.phase === 'connecting') return { phase: 'error', reason: CLOSE_REASONS[event.code] ?? 'network' };
      if (state.phase !== 'in-call') return state;
      return event.code === CLOSE_NORMAL ? ended(state, 'agent', event.at) : { phase: 'error', reason: 'network' };
    case 'fail':
      return isLive(state) ? { phase: 'error', reason: event.reason } : state;
    default:
      return state;
  }
}

function ended(state, by, at) {
  return { phase: 'ended', by, durationMs: at - state.since };
}
