// The call as one state machine: reduce(state, event) -> state. It is pure; app.js runs the
// side effects (microphone, token, LiveKit room, timers) and renders whatever state comes out.

/**
 * @typedef {'initializing' | 'idle' | 'listening' | 'thinking' | 'speaking'} AgentState
 * @typedef {'mic-denied' | 'mic-unavailable' | 'no-agent' | 'network'} FailReason
 * @typedef {{ id: string, speaker: 'user' | 'agent', text: string, final: boolean }} Segment
 * @typedef {{ phase: 'idle', transcript: Segment[] }
 *   | { phase: 'connecting', step: 'room' | 'agent', transcript: Segment[] }
 *   | { phase: 'in-call', agent: AgentState, muted: boolean, since: number, transcript: Segment[] }
 *   | { phase: 'ended', by: 'user' | 'agent', durationMs: number, transcript: Segment[] }
 *   | { phase: 'error', reason: FailReason, transcript: Segment[] }} CallState
 * @typedef {{ type: 'call' }
 *   | { type: 'room-connected' }
 *   | { type: 'agent-joined', agent: AgentState, at: number }
 *   | { type: 'agent-timeout' }
 *   | { type: 'agent-state', agent: AgentState }
 *   | { type: 'muted', muted: boolean }
 *   | { type: 'transcript', segment: Segment }
 *   | { type: 'hang-up', at: number }
 *   | { type: 'agent-left', at: number }
 *   | { type: 'fail', reason: FailReason }} CallEvent
 */

export const AGENT_JOIN_TIMEOUT_MS = 15_000;

const AGENT_STATES = new Set(['initializing', 'idle', 'listening', 'thinking', 'speaking']);

/** @type {CallState} */
export const initialState = Object.freeze({ phase: 'idle', transcript: [] });

/** @returns {AgentState | null} the `lk.agent.state` attribute, or null when it is missing or unknown */
export function parseAgentState(value) {
  return AGENT_STATES.has(value) ? value : null;
}

/** @param {CallState} state */
export function isLive(state) {
  return state.phase === 'connecting' || state.phase === 'in-call';
}

/**
 * @param {CallState} state
 * @param {CallEvent} event
 * @returns {CallState} the same object when the event does not apply to this phase
 */
export function reduce(state, event) {
  switch (event.type) {
    case 'call':
      return isLive(state) ? state : { phase: 'connecting', step: 'room', transcript: [] };
    case 'room-connected':
      return state.phase === 'connecting' ? { ...state, step: 'agent' } : state;
    case 'agent-joined':
      if (state.phase !== 'connecting') return state;
      return { phase: 'in-call', agent: event.agent, muted: false, since: event.at, transcript: state.transcript };
    case 'agent-timeout':
      return state.phase === 'connecting' ? { phase: 'error', reason: 'no-agent', transcript: state.transcript } : state;
    case 'agent-state':
      return state.phase === 'in-call' ? { ...state, agent: event.agent } : state;
    case 'muted':
      return state.phase === 'in-call' ? { ...state, muted: event.muted } : state;
    case 'transcript':
      return isLive(state) ? { ...state, transcript: upsert(state.transcript, event.segment) } : state;
    case 'hang-up':
      if (state.phase === 'connecting') return initialState;
      return state.phase === 'in-call' ? ended(state, 'user', event.at) : state;
    case 'agent-left':
      return state.phase === 'in-call' ? ended(state, 'agent', event.at) : state;
    case 'fail':
      return isLive(state) ? { phase: 'error', reason: event.reason, transcript: state.transcript } : state;
    default:
      return state;
  }
}

function ended(state, by, at) {
  return { phase: 'ended', by, durationMs: at - state.since, transcript: state.transcript };
}

/** Interim and final text of one segment share its id, so a segment keeps its place as it updates. */
function upsert(transcript, segment) {
  const at = transcript.findIndex((s) => s.id === segment.id);
  if (at === -1) return [...transcript, segment];
  return transcript.with(at, segment);
}
