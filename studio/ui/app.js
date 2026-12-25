const $ = id => document.getElementById(id);
const player = $('player');
const {invoke, convertFileSrc} = window.__TAURI__.core;
let clip, running = false;
const examples = {
  events: 'SELECT t_s, kind, value, unit\nFROM events\nORDER BY t_s, kind',
  frames: 'SELECT t_s, frame_no, brightness_pct, change_pct\nFROM frames\nORDER BY t_s',
  audio: 'SELECT t_s, end_s, rms_dbfs, peak_dbfs\nFROM audio\nORDER BY rms_dbfs DESC, t_s',
  both: `SELECT v.t_s, v.frame_no, a.value AS dbfs
FROM events v JOIN events a
  ON abs(v.t_s - a.t_s) <= 0.2
WHERE v.kind = 'Visual change'
  AND a.kind = 'Loud audio'
ORDER BY v.t_s`,
};

for (let x = 24; x < 620; x += 6) {
  const line = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  const envelope = 45 * Math.exp(-((x - 310) ** 2) / 20100);
  line.setAttribute('d', `M${x} 120v${1 + envelope * (.55 + .3*Math.sin(x) + .15*Math.cos(x*.2))}`);
  $('reflection').append(line);
}
function stamp(seconds, precise = true) {
  const n = Math.round(seconds * 1000);
  const pad = x => String(x).padStart(2, '0');
  return pad(Math.floor(n/60000)) + ':' + pad(Math.floor(n/1000)%60) +
    (precise ? '.' + String(n%1000).padStart(3, '0') : '');
}
function error(message) {
  $('error').textContent = String(message).slice(0, 700);
  $('alert').hidden = false;
}
$('dismiss').onclick = () => $('alert').hidden = true;
async function openVideo(kind) {
  if (!$('busy').hidden || running) return;
  $('alert').hidden = true;
  player.pause();
  try {
    if (kind === 'choose' && !await invoke('choose_video')) return;
    $('progress').textContent = kind === 'sample' ? 'Generating the sample…' : 'Indexing video and audio…';
    $('busy').hidden = false;
    clip = await invoke('load_clip', {sample:kind === 'sample'});
    $('filename').textContent = clip.filename;
    $('welcome').hidden = true;
    $('workspace').hidden = false;
    $('dimensions').textContent = clip.width + ' × ' + clip.height;
    $('counts').textContent = `${clip.frames} frames sampled  ·  ${clip.windows} audio windows  ·  ${clip.events} events`;
    $('length').textContent = '/ ' + stamp(clip.duration, false);
    $('scrub').max = clip.duration;
    $('playbackError').hidden = true;
    $('still').hidden = true;
    player.src = convertFileSrc(clip.path);
    player.playbackRate = parseFloat($('rate').value);
    $('mute').disabled = !clip.hasAudio;
    $('audioLabel').textContent = clip.hasAudio ? 'Audio peak' : 'No audio track';
    $('ticks').replaceChildren();
    for (let i=0; i<=8; i++) {
      const tick = document.createElement('span');
      tick.style.left = i*12.5 + '%';
      tick.textContent = stamp(i*clip.duration/8, true).replace(/\.000$/, '').replace(/(\.\d)00$/, '$1');
      $('ticks').append(tick);
    }
    draw();
    updateTime();
    await preset(clip.events ? 'events' : 'frames');
  } catch (err) {
    error(err);
  } finally {
    $('busy').hidden = true;
  }
}
$('open').onclick = $('browse').onclick = () => openVideo('choose');
$('sample').onclick = () => openVideo('sample');
window.__TAURI__.event.listen('movie-drop', () => openVideo('drop')).catch(error);

function draw() {
  if (!clip) return;
  const canvas = $('chart'), ctx = canvas.getContext('2d');
  const w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * devicePixelRatio;
  canvas.height = h * devicePixelRatio;
  ctx.scale(devicePixelRatio, devicePixelRatio);
  ctx.fillStyle = '#11171b';
  ctx.fillRect(0,0,w,h);
  ctx.fillStyle = '#283237';
  for (let i=0; i<=16; i++) ctx.fillRect(i*w/16,0,1,h);
  ctx.fillRect(0,h*.46,w,1);
  const step = w/clip.traces.length;
  clip.traces.forEach(([change, peak], i) => {
    const x = step*i, width = Math.max(1,step*.88);
    ctx.fillStyle = '#86ebc4';
    const height = Math.max(1, Math.min(1, change*3)*h*.40);
    ctx.fillRect(x, h*.46-height, width, height);
    if (clip.hasAudio) {
      ctx.fillStyle = '#78b5ff';
      const amplitude = Math.max(.6, Math.sqrt(Math.min(1,peak))*h*.235);
      ctx.fillRect(x,h*.74-amplitude,width,2*amplitude);
    }
  });
}
new ResizeObserver(draw).observe($('track'));
function updateTime() {
  const time = player.currentTime || 0;
  $('elapsed').textContent = stamp(time);
  $('scrub').value = time;
  $('cursor').style.left = Math.min(100,100*time/clip.duration) + '%';
}
function seek(time) {
  player.pause();
  player.currentTime = time;
  updateTime();
}
$('scrub').oninput = e => seek(Number(e.target.value));
$('play').onclick = player.onclick = () => {
  if (player.paused) player.play().catch(error);
  else player.pause();
};
// Keep the decoded evidence frame visible even when the native video layer
// isn't being composited, for example in a background window.
function showStill() {
  if (!player.paused || player.readyState < 2) return;
  const still = $('still');
  const scale = Math.min(1, 1920 / Math.max(player.videoWidth, player.videoHeight));
  still.width = Math.round(player.videoWidth * scale);
  still.height = Math.round(player.videoHeight * scale);
  still.getContext('2d').drawImage(player, 0, 0, still.width, still.height);
  still.hidden = false;
}
player.onplay = () => {
  $('still').hidden = true;
  $('play').textContent = 'Ⅱ';
};
player.onpause = () => {
  $('play').textContent = '▶';
  showStill();
};
player.onloadeddata = showStill;
player.ontimeupdate = updateTime;
player.onseeked = () => { updateTime(); showStill(); };
player.onerror = () => $('playbackError').hidden = false;
$('full').onclick = () => player.requestFullscreen().catch(error);
$('rate').onchange = e => player.playbackRate = parseFloat(e.target.value);
$('mute').onclick = () => {
  player.muted = !player.muted;
  $('mute').textContent = player.muted ? 'Unmute' : 'Mute';
};

function showMessage(text, isError = false) {
  $('message').textContent = text;
  $('message').classList.toggle('error',isError);
  $('message').hidden = !text;
}
function render({columns,rows,truncated}) {
  const head = document.querySelector('thead').insertRow();
  for (const name of columns) {
    const cell = document.createElement('th');
    cell.textContent = name;
    head.append(cell);
  }
  const index = columns.findIndex(name => name.toLowerCase() === 't_s');
  let links = 0;
  for (const row of rows) {
    const tr = document.querySelector('tbody').insertRow();
    const time = row[index];
    const linked = Number.isFinite(time) && time >= 0 && time <= clip.duration;
    if (linked) {
      links++;
      tr.tabIndex = 0;
      tr.className = 'linked';
      tr.title = 'Go to ' + stamp(time);
      tr.onclick = () => {
        document.querySelector('tr.selected')?.classList.remove('selected');
        tr.classList.add('selected');
        seek(time);
      };
      tr.onkeydown = e => { if (e.key === 'Enter') tr.click(); };
    }
    row.forEach((value, i) => {
      const cell = tr.insertCell();
      if (linked && i === index) cell.className = 'seek';
      if (value === null) cell.className = 'null';
      cell.textContent = value === null ? '—' : typeof value === 'object' ? JSON.stringify(value) : value;
    });
  }
  $('feedback').textContent = truncated ? 'First 500 rows' : rows.length + (rows.length === 1 ? ' row' : ' rows');
  if (!rows.length) showMessage('No matching rows. Try Frames to inspect the recording.');
  $('linkHint').textContent = links ? 'Select a row to seek to its timestamp.' : 'Return a numeric t_s in seconds to link rows to playback.';
}
async function run() {
  if (running || !clip) return;
  running = true;
  $('run').disabled = true;
  $('feedback').textContent = 'Running…';
  document.querySelector('thead').replaceChildren();
  document.querySelector('tbody').replaceChildren();
  document.querySelector('.results').scrollTop = 0;
  showMessage('');
  try {
    render(await invoke('query', {sql:$('sql').value}));
  } catch (err) {
    $('feedback').textContent = 'Query failed';
    showMessage(String(err),true);
  } finally {
    running = false;
    $('run').disabled = false;
  }
}
function highlight() {
  for (const button of $('examples').children) {
    button.classList.toggle('active',examples[button.dataset.query] === $('sql').value);
  }
}
function preset(name) {
  if (running) return;
  $('sql').value = examples[name];
  highlight();
  return run();
}
$('sql').oninput = highlight;
for (const button of $('examples').children) button.onclick = () => preset(button.dataset.query);
$('run').onclick = run;
function explain(title, text) {
  $('title').textContent = title;
  $('description').textContent = text;
  $('details').showModal();
}
$('info').onclick = () => explain(clip.filename,
  `${clip.width} × ${clip.height}  ·  ${stamp(clip.duration)}  ·  ${clip.hasAudio ? 'Audio and video' : 'Video only'}

The upper trace shows brightness changes between sampled frames. The lower trace shows audio peaks. Both are scaled for visibility. Query the tables for exact values.

The temporary index is replaced when you open another recording. The original stays on disk.

Source SHA-256
${clip.sha256}`);
$('schema').onclick = () => explain('Tables and measurements',
  `frames  ·  t_s, frame_no, brightness_pct, change_pct
At most five samples per second. Change is the mean absolute pixel difference from the previous grayscale sample, as a percentage of full scale.

audio  ·  t_s, end_s, rms_dbfs, peak_dbfs
Levels in 100 ms windows relative to digital full scale. Silence is capped at −120 dBFS.

events  ·  t_s, kind, value, unit, frame_no
Visual changes of at least 12% and the start of audio runs at or above −20 dBFS RMS. Coincidences pairs these within 0.2 seconds. These are signal measurements, not object or speech labels.

source  ·  sha256, filename, duration_s, width, height, has_audio
One row identifies the original recording.`);
document.addEventListener('keydown', e => {
  if ($('details').open || !$('busy').hidden) return;
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'o') {
    e.preventDefault();
    openVideo('choose');
  } else if (clip && (e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    e.preventDefault();
    run();
  } else if (clip && e.code === 'Space' && e.target === document.body) {
    e.preventDefault();
    $('play').click();
  }
});
