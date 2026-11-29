// The page shell: runs the call's side effects, feeds what happens into reduce(), and renders the state.
import {
  DisconnectReason,
  ParticipantKind,
  Room,
  RoomEvent,
  Track,
  createAudioAnalyser,
  createLocalAudioTrack,
} from './vendor/livekit-client.esm.mjs';
import { AGENT_JOIN_TIMEOUT_MS, initialState, isLive, parseAgentState, reduce } from './call.js';

const AGENT_STATE_ATTRIBUTE = 'lk.agent.state';
const TRANSCRIPTION_TOPIC = 'lk.transcription';
const APP_NAME = '音声エージェント';

const AGENT_STATE_LABELS = {
  initializing: '準備しています',
  idle: '待機しています',
  listening: '聞いています',
  thinking: '考えています',
  speaking: '話しています',
};

const FAILURES = {
  'mic-denied': {
    icon: 'mic-denied',
    status: 'マイクの使用が許可されていません',
    detail: 'アドレスバーのサイト設定でマイクを「許可」にしてから、もう一度かけてください。',
  },
  'mic-unavailable': {
    icon: 'mic-alert',
    status: 'マイクを使えません',
    detail: 'マイクがつながっているか、ほかのアプリが使っていないかを確かめてから、もう一度かけてください。',
  },
  'no-agent': {
    icon: 'person-off',
    status: 'エージェントが参加しませんでした',
    detail: `${AGENT_JOIN_TIMEOUT_MS / 1000} 秒待っても参加しませんでした。agent コンテナが動いているか（docker compose ps）を確かめてから、もう一度かけてください。`,
  },
  network: {
    icon: 'cloud-off',
    status: '接続できませんでした',
    detail: 'LiveKit サーバーにつながらないか、通話の途中で接続が切れました。サーバーが動いているかを確かめてから、もう一度かけてください。',
  },
};

const $ = (id) => document.getElementById(id);
const ui = {
  app: $('app'),
  orb: document.querySelector('.orb'),
  orbIcon: $('orb-icon'),
  spinner: document.querySelector('.spinner'),
  status: $('status'),
  detail: $('detail'),
  controls: document.querySelector('.controls'),
  start: $('start'),
  startLabel: $('start-label'),
  mute: $('mute'),
  end: $('end'),
  endLabel: $('end-label'),
  empty: $('empty'),
  lines: $('lines'),
  polite: $('announce-polite'),
  alert: $('announce-alert'),
};
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

let state = initialState;
let session = null;
let clock = 0;

function dispatch(event) {
  const prev = state;
  state = reduce(state, event);
  if (state === prev) return;
  if (isLive(prev) && !isLive(state)) {
    hangUp(session);
    session = null;
  }
  if (state.phase !== prev.phase) {
    clearInterval(clock);
    if (state.phase === 'in-call') clock = setInterval(render, 1000);
    announce(state);
  }
  render();
}

// ---- side effects -------------------------------------------------------------------------

async function startCall() {
  dispatch({ type: 'call' });
  const s = { room: new Room(), mic: null, joinTimer: 0, audio: [], stopLevels: () => {} };
  session = s;
  const live = () => session === s;
  const send = (event) => live() && dispatch(event);

  try {
    s.mic = await createLocalAudioTrack();
  } catch (error) {
    send({ type: 'fail', reason: isPermissionError(error) ? 'mic-denied' : 'mic-unavailable' });
    return;
  }
  if (!live()) return s.mic.stop();

  let call;
  try {
    const response = await fetch('/api/token', { method: 'POST' });
    if (!response.ok) throw new Error(`token: HTTP ${response.status}`);
    call = await response.json();
  } catch {
    send({ type: 'fail', reason: 'network' });
    return;
  }
  if (!live()) return;

  const { room } = s;
  const isAgent = (p) => p.kind === ParticipantKind.AGENT;
  const agentJoined = (p) => {
    if (!isAgent(p)) return;
    clearTimeout(s.joinTimer);
    send({ type: 'agent-joined', agent: parseAgentState(p.attributes[AGENT_STATE_ATTRIBUTE]) ?? 'initializing', at: Date.now() });
  };
  room
    .on(RoomEvent.ParticipantConnected, agentJoined)
    .on(RoomEvent.ParticipantAttributesChanged, (_changed, p) => {
      const agent = isAgent(p) && parseAgentState(p.attributes[AGENT_STATE_ATTRIBUTE]);
      if (agent) send({ type: 'agent-state', agent });
    })
    .on(RoomEvent.ParticipantDisconnected, (p) => isAgent(p) && send({ type: 'agent-left', at: Date.now() }))
    .on(RoomEvent.TrackSubscribed, (track, _publication, p) => {
      if (isAgent(p) && track.kind === Track.Kind.Audio) playAgent(s, track);
    })
    .on(RoomEvent.Disconnected, (reason) =>
      send(reason === DisconnectReason.ROOM_DELETED ? { type: 'agent-left', at: Date.now() } : { type: 'fail', reason: 'network' }),
    );
  room.registerTextStreamHandler(TRANSCRIPTION_TOPIC, (reader, { identity }) =>
    readSegment(reader, identity === room.localParticipant.identity ? 'user' : 'agent', send),
  );

  try {
    await room.connect(call.url, call.token);
    if (!live()) return;
    send({ type: 'room-connected' });
    s.joinTimer = setTimeout(() => send({ type: 'agent-timeout' }), AGENT_JOIN_TIMEOUT_MS);
    room.remoteParticipants.forEach(agentJoined);
    await room.localParticipant.publishTrack(s.mic, { source: Track.Source.Microphone });
  } catch {
    send({ type: 'fail', reason: 'network' });
  }
}

function hangUp(s) {
  clearTimeout(s.joinTimer);
  s.stopLevels();
  s.audio.forEach((el) => el.remove());
  s.mic?.stop();
  s.room.disconnect();
}

function isPermissionError(error) {
  return error?.name === 'NotAllowedError' || error?.name === 'SecurityError';
}

/** A segment's latest stream carries its whole text so far: chunks append, and a newer stream replaces it. */
async function readSegment(reader, speaker, send) {
  const id = reader.info.attributes?.['lk.segment_id'] ?? reader.info.id;
  let text = '';
  try {
    for await (const chunk of reader) {
      text += chunk;
      if (text.trim()) send({ type: 'transcript', segment: { id, speaker, text, final: false } });
    }
  } catch {
    return;
  }
  const final = reader.info.attributes?.['lk.transcription_final'] === 'true';
  if (text.trim()) send({ type: 'transcript', segment: { id, speaker, text, final } });
}

function playAgent(s, track) {
  const el = track.attach();
  document.body.append(el);
  s.audio.push(el);
  s.stopLevels = followLevels(track);
}

/** Scales the orb with the agent's voice. Under reduced motion the orb stays still. */
function followLevels(track) {
  const { calculateVolume, cleanup } = createAudioAnalyser(track, { cloneTrack: true });
  let level = 0;
  let frame = 0;
  const tick = () => {
    const volume = Math.min(1, calculateVolume() * 2.5);
    level = volume > level ? volume : level * 0.85 + volume * 0.15;
    ui.orb.style.setProperty('--level', level.toFixed(3));
    frame = requestAnimationFrame(tick);
  };
  const follow = () => {
    cancelAnimationFrame(frame);
    ui.orb.style.setProperty('--level', '0');
    if (!reducedMotion.matches) frame = requestAnimationFrame(tick);
  };
  reducedMotion.addEventListener('change', follow);
  follow();
  return () => {
    reducedMotion.removeEventListener('change', follow);
    cancelAnimationFrame(frame);
    ui.orb.style.setProperty('--level', '0');
    cleanup();
  };
}

ui.start.addEventListener('click', startCall);
ui.end.addEventListener('click', () => dispatch({ type: 'hang-up', at: Date.now() }));
ui.mute.addEventListener('click', async () => {
  if (state.phase !== 'in-call' || !session) return;
  const muted = !state.muted;
  await (muted ? session.mic.mute() : session.mic.unmute());
  dispatch({ type: 'muted', muted });
});

// ---- rendering ----------------------------------------------------------------------------

function describe(s) {
  switch (s.phase) {
    case 'idle':
      return {
        icon: 'graphic-eq',
        status: 'エージェントと話してみましょう',
        detail: 'マイクで話しかけると、エージェントが声で答えます。電話はかかりません。',
        title: APP_NAME,
      };
    case 'connecting':
      return s.step === 'room'
        ? { icon: 'graphic-eq', status: 'つないでいます', detail: 'マイクの使用を求められたら、許可してください。', title: `接続中 | ${APP_NAME}` }
        : { icon: 'graphic-eq', status: 'エージェントを呼んでいます', detail: 'まもなく通話に参加します。', title: `接続中 | ${APP_NAME}` };
    case 'in-call':
      return { icon: 'graphic-eq', status: AGENT_STATE_LABELS[s.agent], detail: duration(Date.now() - s.since), title: `通話中 | ${APP_NAME}` };
    case 'ended':
      return {
        icon: 'call-end',
        status: s.by === 'agent' ? 'エージェントが通話を終了しました' : '通話を終了しました',
        detail: `通話時間 ${duration(s.durationMs)}`,
        title: `通話終了 | ${APP_NAME}`,
      };
    case 'error':
      return { ...FAILURES[s.reason], title: `エラー | ${APP_NAME}` };
  }
}

function duration(ms) {
  const total = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}

function render() {
  const view = describe(state);
  const focusInControls = ui.controls.contains(document.activeElement);

  ui.app.dataset.phase = state.phase;
  ui.app.dataset.agent = state.phase === 'in-call' ? state.agent : '';
  ui.app.dataset.reason = state.phase === 'error' ? state.reason : '';
  ui.orbIcon.setAttribute('href', `#i-${view.icon}`);
  ui.spinner.hidden = state.phase !== 'connecting';
  ui.status.textContent = view.status;
  ui.detail.textContent = view.detail;
  document.title = view.title;

  ui.start.hidden = isLive(state);
  ui.startLabel.textContent = state.phase === 'idle' ? '通話を始める' : 'もう一度かける';
  ui.mute.hidden = state.phase !== 'in-call';
  ui.mute.setAttribute('aria-pressed', String(state.phase === 'in-call' && state.muted));
  ui.end.hidden = !isLive(state);
  ui.endLabel.textContent = state.phase === 'connecting' ? 'キャンセル' : '通話を終了';

  if (focusInControls && !ui.controls.contains(document.activeElement)) {
    ui.controls.querySelector('button:not([hidden])')?.focus();
  }
  renderTranscript(state.transcript);
}

const lineEls = new Map();

function renderTranscript(segments) {
  if (segments.length < lineEls.size) {
    ui.lines.replaceChildren();
    lineEls.clear();
  }
  const { lines } = ui;
  const pinned = lines.scrollHeight - lines.scrollTop - lines.clientHeight < 48;
  for (const segment of segments) {
    let line = lineEls.get(segment.id);
    if (!line) {
      line = newLine(segment.speaker);
      lineEls.set(segment.id, line);
      lines.append(line.el);
    }
    line.el.dataset.final = String(segment.final);
    line.text.textContent = segment.text;
  }
  ui.empty.hidden = segments.length > 0;
  if (pinned) lines.scrollTop = lines.scrollHeight;
}

function newLine(speaker) {
  const el = document.createElement('li');
  el.className = 'line';
  el.dataset.speaker = speaker;
  const who = document.createElement('span');
  who.className = 'who';
  who.textContent = speaker === 'user' ? 'あなた' : 'エージェント';
  const text = document.createElement('p');
  text.className = 'text';
  el.append(who, text);
  return { el, text };
}

function announce(s) {
  if (s.phase === 'error') {
    ui.alert.textContent = `${FAILURES[s.reason].status}。${FAILURES[s.reason].detail}`;
    return;
  }
  ui.alert.textContent = '';
  if (s.phase === 'in-call') ui.polite.textContent = '通話がつながりました。';
  else if (s.phase === 'ended') ui.polite.textContent = describe(s).status;
}

render();
