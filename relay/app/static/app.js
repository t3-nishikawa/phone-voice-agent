// The page shell: runs the call's side effects, feeds what happens into reduce(), and renders the state.
// The page is a phone to the relay: Twilio Media Streams over a WebSocket, 8 kHz μ-law each way.
import { initialState, isLive, reduce } from './call.js';

const APP_NAME = '音声エージェント';
const KEY_STORAGE = 'browser-key';
// The agent counts as speaking while what it plays is louder than this (RMS of full scale) ...
const AUDIBLE_RMS = 0.01;
// ... and for this long after, so the status does not flip between words.
const AUDIBLE_HOLD_MS = 1000;
// The telephone band. The worklet resamples by interpolation, so these filters stop aliasing.
const BAND_HZ = 3400;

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
  'wrong-key': {
    icon: 'key-off',
    status: 'キーが違います',
    detail: '接続キーを確かめて入れ直してから、もう一度かけてください。',
  },
  'no-bridge': {
    icon: 'person-off',
    status: 'エージェントが出られません',
    detail: 'relay に待機中の bridge がありません。bridge（本番では Colab の VM）が動いているかを確かめてから、もう一度かけてください。',
  },
  network: {
    icon: 'cloud-off',
    status: '接続できませんでした',
    detail: 'relay につながらないか、通話の途中で接続が切れました。relay が動いているかを確かめてから、もう一度かけてください。',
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
  form: $('call-form'),
  key: $('key'),
  keyError: $('key-error'),
  reveal: $('reveal'),
  controls: document.querySelector('.controls'),
  start: $('start'),
  startLabel: $('start-label'),
  mute: $('mute'),
  end: $('end'),
  endLabel: $('end-label'),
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
  if (state.phase !== prev.phase && state.phase === 'error' && state.reason === 'wrong-key') {
    forget();
    ui.key.setAttribute('aria-invalid', 'true');
    ui.key.select();
    ui.key.focus();
  }
}

// ---- side effects -------------------------------------------------------------------------

async function startCall() {
  dispatch({ type: 'call' });
  const key = ui.key.value;
  // Made inside the click, so the browser lets it play.
  const s = { ctx: new AudioContext({ latencyHint: 'interactive' }), stream: null, ws: null, started: false };
  s.ctx.resume();
  session = s;
  const live = () => session === s;
  const send = (event) => live() && dispatch(event);

  try {
    s.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
  } catch (error) {
    send({ type: 'fail', reason: isPermissionError(error) ? 'mic-denied' : 'mic-unavailable' });
    return;
  }
  if (!live()) return hangUp(s);

  let mic, speaker;
  try {
    await s.ctx.audioWorklet.addModule('phone-worklet.js');
    if (!live()) return hangUp(s);
    mic = new AudioWorkletNode(s.ctx, 'mic', { numberOfOutputs: 0 });
    speaker = new AudioWorkletNode(s.ctx, 'speaker', { numberOfInputs: 0, outputChannelCount: [1] });
  } catch {
    send({ type: 'fail', reason: 'network' });
    return;
  }
  s.ctx.createMediaStreamSource(s.stream).connect(band(s.ctx)).connect(band(s.ctx)).connect(mic);
  speaker.connect(band(s.ctx)).connect(band(s.ctx)).connect(s.ctx.destination);
  send({ type: 'mic-ready' });

  const url = new URL('ws', location.href);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  const ws = (s.ws = new WebSocket(url));
  ws.onopen = () => ws.send(JSON.stringify({ event: 'auth', key }));
  ws.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    if (message.event === 'start') {
      s.started = true;
      remember(key);
      send({ type: 'started', at: Date.now() });
    } else if (message.event === 'media') {
      const frame = Uint8Array.from(atob(message.media.payload), (c) => c.charCodeAt(0));
      speaker.port.postMessage(frame, [frame.buffer]);
    } else if (message.event === 'clear') {
      speaker.port.postMessage('clear');
    }
  };
  ws.onclose = ({ code }) => send({ type: 'closed', code, at: Date.now() });

  // Frames flow from the start of the call to its end, muted or not, as on a phone line.
  mic.port.onmessage = ({ data }) => {
    if (s.started && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ event: 'media', media: { payload: btoa(String.fromCharCode(...data)) } }));
    }
  };
  let level = 0;
  let loudAt = -Infinity;
  speaker.port.onmessage = ({ data: rms }) => {
    if (!live()) return;
    const now = performance.now();
    if (rms > AUDIBLE_RMS) loudAt = now;
    level = Math.max(Math.min(1, rms * 5), level * 0.6);
    ui.orb.style.setProperty('--level', reducedMotion.matches ? '0' : level.toFixed(3));
    send({ type: 'agent-audio', audible: now - loudAt < AUDIBLE_HOLD_MS });
  };
}

function band(ctx) {
  return new BiquadFilterNode(ctx, { type: 'lowpass', frequency: BAND_HZ });
}

/** Safe to call more than once, and on a session that is still starting. */
function hangUp(s) {
  if (s.started && s.ws.readyState === WebSocket.OPEN) s.ws.send(JSON.stringify({ event: 'stop' }));
  s.ws?.close(1000);
  s.stream?.getTracks().forEach((track) => track.stop());
  s.ctx.close().catch(() => {});
  ui.orb.style.setProperty('--level', '0');
}

function isPermissionError(error) {
  return error?.name === 'NotAllowedError' || error?.name === 'SecurityError';
}

// The key lives only in this tab's sessionStorage, and only once the relay has accepted it.
function remember(key) {
  try {
    sessionStorage.setItem(KEY_STORAGE, key);
  } catch {}
}

function forget() {
  try {
    sessionStorage.removeItem(KEY_STORAGE);
  } catch {}
}

try {
  ui.key.value = sessionStorage.getItem(KEY_STORAGE) ?? '';
} catch {}

ui.form.addEventListener('submit', (event) => {
  event.preventDefault();
  startCall();
});
ui.key.addEventListener('input', () => ui.key.removeAttribute('aria-invalid'));
ui.reveal.addEventListener('click', () => {
  const show = ui.key.type === 'password';
  ui.key.type = show ? 'text' : 'password';
  ui.reveal.setAttribute('aria-pressed', String(show));
});
ui.end.addEventListener('click', () => dispatch({ type: 'hang-up', at: Date.now() }));
ui.mute.addEventListener('click', () => {
  if (state.phase !== 'in-call' || !session) return;
  const muted = !state.muted;
  session.stream.getAudioTracks().forEach((track) => (track.enabled = !muted));
  dispatch({ type: 'muted', muted });
});

// ---- rendering ----------------------------------------------------------------------------

function describe(s) {
  switch (s.phase) {
    case 'idle':
      return {
        icon: 'graphic-eq',
        status: 'エージェントと話してみましょう',
        detail: '接続キーを入れてかけると、マイクで話しかけた声にエージェントが答えます。音質は電話と同じです。',
        title: APP_NAME,
      };
    case 'connecting':
      return s.step === 'mic'
        ? { icon: 'graphic-eq', status: 'マイクを準備しています', detail: 'マイクの使用を求められたら、許可してください。', title: `接続中 | ${APP_NAME}` }
        : { icon: 'graphic-eq', status: 'エージェントを呼んでいます', detail: 'まもなくつながります。', title: `接続中 | ${APP_NAME}` };
    case 'in-call':
      return {
        icon: 'graphic-eq',
        status: s.agentAudible ? 'エージェントが話しています' : '通話中',
        detail: duration(Date.now() - s.since),
        title: `通話中 | ${APP_NAME}`,
      };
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
  const wrongKey = state.phase === 'error' && state.reason === 'wrong-key';

  ui.app.dataset.phase = state.phase;
  ui.app.dataset.speaking = String(state.phase === 'in-call' && state.agentAudible);
  ui.app.dataset.reason = state.phase === 'error' ? state.reason : '';
  ui.orbIcon.setAttribute('href', `#i-${view.icon}`);
  ui.spinner.hidden = state.phase !== 'connecting';
  ui.status.textContent = view.status;
  ui.detail.textContent = view.detail;
  document.title = view.title;

  ui.form.hidden = isLive(state);
  ui.keyError.hidden = !wrongKey;
  ui.start.hidden = isLive(state);
  ui.startLabel.textContent = state.phase === 'idle' ? '通話を始める' : 'もう一度かける';
  ui.mute.hidden = state.phase !== 'in-call';
  ui.mute.setAttribute('aria-pressed', String(state.phase === 'in-call' && state.muted));
  ui.end.hidden = !isLive(state);
  ui.endLabel.textContent = state.phase === 'connecting' ? 'キャンセル' : '通話を終了';

  if (focusInControls && !ui.controls.contains(document.activeElement)) {
    ui.controls.querySelector('button:not([hidden])')?.focus();
  }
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
