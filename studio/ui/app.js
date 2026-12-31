const $ = id => document.getElementById(id);
const player = $('player');
const {invoke, convertFileSrc} = window.__TAURI__.core;
const presets = [...document.querySelectorAll('[data-query]')];
let clip, running = false, loading = false, results, rowTimes = [], comparisonSql;
let markers = true, startTime = null;

function stamp(seconds, precise = true) {
  const n = Math.round(seconds * 1000);
  const pad = x => String(x).padStart(2, '0');
  return pad(Math.floor(n/60000)) + ':' + pad(Math.floor(n/1000)%60) +
    (precise ? '.' + String(n%1000).padStart(3, '0') : '');
}
function shortTime(seconds) {
  return stamp(seconds).replace(/\.?0+$/, '');
}
function error(message) {
  $('error').textContent = String(message).slice(0, 700);
  $('alert').hidden = false;
}
$('dismiss').onclick = () => $('alert').hidden = true;
async function openVideo(source) {
  if (loading || running) return;
  loading = true;
  $('alert').hidden = true;
  $('drop').hidden = true;
  player.pause();
  try {
    if (source === 'choose') {
      if (!await invoke('choose_video')) return;
      source = 'import';
    }
    $('progress').textContent = source === 'sample' ? 'Opening Daybreak…' :
      source === 'robot' ? 'Preparing motion forks…' : 'Indexing video and audio…';
    $('busy').hidden = false;
    const data = await invoke('load_clip', {source});
    clip = data;
    comparisonSql = data.examples.forecasts;
    $('filename').textContent = clip.filename;
    $('empty').hidden = true;
    $('workspace').hidden = false;
    $('dimensions').textContent = clip.width + ' × ' + clip.height;
    $('counts').textContent = clip.robot ? clip.robot.samples.length + ' sensor readings  ·  10 Hz' :
      clip.frames + ' frame samples  ·  ' + clip.windows + ' audio windows  ·  ' + clip.events + ' events';
    $('length').textContent = '/ ' + shortTime(clip.duration);
    $('scrub').max = clip.duration;
    $('playbackError').hidden = true;
    $('still').hidden = true;
    $('rate').value = '1×';
    startTime = source === 'sample' ? 4 : source === 'robot' ? 2 : 0;
    player.src = convertFileSrc(clip.path);
    player.playbackRate = 1;
    $('mute').disabled = !clip.hasAudio;
    $('visualLabel').textContent = clip.robot ? 'Tracking error' : 'Visual change';
    $('audioLabel').textContent = clip.robot ? 'Tool speed' : clip.hasAudio ? 'Audio peak' : 'No audio';
    $('mode').hidden = $('legend').hidden = !clip.robot;
    markers = true;
    $('speed').value = '100';
    $('horizon').max = 12;
    $('horizon').value = 6;
    if (source === 'import') {
      $('recent').hidden = false;
      $('recent').querySelector('span').textContent = clip.filename;
      $('recent').title = clip.filename;
    }
    for (const id of ['sample','robot','recent']) {
      $(id).classList.toggle('active', id === (source === 'import' ? 'recent' : source));
    }
    for (const button of presets) {
      const key = button.dataset.query;
      button.hidden = (['motion','forecasts'].includes(key) && !clip.robot) ||
        (['audio','sounds','both'].includes(key) && !clip.hasAudio);
    }
    $('ticks').replaceChildren();
    const divisions = clip.robot ? 5 : 8;
    for (let i=0; i<=divisions; i++) {
      const tick = document.createElement('span');
      tick.style.left = i*100/divisions + '%';
      tick.textContent = shortTime(i*clip.duration/divisions);
      $('ticks').append(tick);
    }
    setMode(false);
    updateTime();
    await preset(clip.robot ? 'motion' : clip.events ? 'events' : 'frames');
    if (clip.robot) fork(2);
  } catch (err) {
    if (!clip) $('empty').hidden = false;
    error(err);
  } finally {
    $('busy').hidden = true;
    loading = false;
  }
}
$('open').onclick = $('browse').onclick = () => openVideo('choose');
$('sample').onclick = $('retry').onclick = () => openVideo('sample');
$('robot').onclick = () => openVideo('robot');
$('recent').onclick = () => openVideo('recent');
$('collapse').onclick = () => {
  $('sidebar').hidden = !$('sidebar').hidden;
  $('collapse').setAttribute('aria-expanded', String(!$('sidebar').hidden));
};
window.__TAURI__.event.listen('movie-drop', () => {
  if (loading || running) return error('Wait for the current operation to finish, then drop the file again.');
  $('details').close();
  openVideo('import');
}).catch(error);
window.__TAURI__.event.listen('drag-state', e => $('drop').hidden = !e.payload).catch(error);

function surface(canvas) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * devicePixelRatio;
  canvas.height = h * devicePixelRatio;
  const ctx = canvas.getContext('2d');
  ctx.scale(devicePixelRatio,devicePixelRatio);
  return {ctx,w,h};
}

function draw() {
  if (!clip) return;
  const {ctx,w,h} = surface($('chart'));
  ctx.fillStyle = '#121318';
  ctx.fillRect(0,0,w,h);
  ctx.fillStyle = '#272830';
  for (let i=0; i<=32; i++) ctx.fillRect(i*w/32,0,.75,h);
  ctx.fillRect(0,h*.5,w,1);
  const traces = clip.robot ? clip.robot.samples.map((s,i,a) => {
    const prev = a[Math.max(0,i-1)].position;
    return [s.miss == null ? null : s.miss/210,
      Math.hypot(s.position[0]-prev[0],s.position[1]-prev[1])/15];
  }) : clip.traces;
  const step = w/traces.length;
  traces.forEach(([change, peak], i) => {
    const x = step*i, width = Math.max(1,step*.83);
    if (change !== null) {
      ctx.fillStyle = '#a9a6ff';
      const height = Math.max(1,Math.min(1,change*(clip.robot ? 1 : 3.6))*h*.4);
      ctx.fillRect(x,h*.45-height,width,height);
    }
    if (clip.hasAudio || clip.robot) {
      ctx.fillStyle = '#60d6bd';
      const amplitude = Math.max(.8,Math.sqrt(Math.min(1,peak))*h*.218);
      ctx.fillRect(x,h*.75-amplitude,width,2*amplitude);
    }
  });
  if (origin !== null) {
    ctx.fillStyle = '#9f99ff33';
    const scale = w/clip.duration/10;
    ctx.fillRect(origin*scale,0,Number($('horizon').value)*scale,h);
    ctx.fillStyle = '#b3acff';
    ctx.fillRect(origin*scale,0,2,h);
  }
}
new ResizeObserver(draw).observe($('track'));

function frameAt(time) {
  return Math.max(0, Math.min(clip.robot.samples.length-1, Math.floor(time*10+1e-5)));
}
function showMarkers() {
  const canvas = $('markers');
  $('overlay').setAttribute('aria-pressed',String(markers));
  canvas.hidden = !clip?.robot || !markers || player.readyState < 2;
  if (canvas.hidden) return;
  const {ctx,w,h} = surface(canvas);
  const scale = Math.min(w/clip.width,h/clip.height);
  const current = clip.robot.samples[frameAt(player.currentTime)];
  ctx.translate((w-clip.width*scale)/2,(h-clip.height*scale)/2);
  for (const [point,color,r] of [[current.marker,'#ffbf74',14],[current.camera,'#b3acff',8]]) {
    if (point[0] === null) continue;
    ctx.beginPath();
    ctx.arc(point[0]*scale,point[1]*scale,r,0,2*Math.PI);
    ctx.lineWidth = 4;
    ctx.strokeStyle = '#181821a0';
    ctx.stroke();
    ctx.lineWidth = 2;
    ctx.strokeStyle = color;
    ctx.stroke();
  }
}
$('overlay').onclick = () => {markers = !markers; showMarkers();};
new ResizeObserver(showMarkers).observe($('picture'));

function updateTime() {
  if (!clip) return;
  const time = player.currentTime || 0;
  $('elapsed').textContent = stamp(time);
  $('scrub').value = time;
  $('cursor').style.left = Math.min(100,100*time/clip.duration) + '%';
  showMarkers();
  syncFork();
}
function seek(time) {
  player.pause();
  if (!player.readyState) {startTime = time; return;}
  player.currentTime = time;
  updateTime();
}
function jump(direction) {
  const times = direction === 1 ? rowTimes : [...rowTimes].reverse();
  const target = times.find(t => (t-player.currentTime)*direction > .001);
  seek(target ?? (direction === 1 ? clip.duration : 0));
}
$('back').onclick = () => jump(-1);
$('next').onclick = () => jump(1);
$('scrub').oninput = e => seek(Number(e.target.value));
$('play').onclick = player.onclick = () => {
  if (player.paused) player.play().catch(error);
  else player.pause();
};
function showStill() {
  if (!player.paused || player.readyState < 2) return;
  const still = $('still');
  const scale = Math.min(1, 1920 / Math.max(player.videoWidth, player.videoHeight));
  still.width = Math.round(player.videoWidth * scale);
  still.height = Math.round(player.videoHeight * scale);
  still.getContext('2d').drawImage(player, 0, 0, still.width, still.height);
  still.hidden = false;
}
function playing() {
  if (player.paused) return;
  updateTime();
  requestAnimationFrame(playing);
}
player.onplay = () => {
  $('still').hidden = true;
  $('play').innerHTML = icon('pause');
  $('play').setAttribute('aria-label','Pause');
  playing();
};
player.onpause = () => {
  $('play').innerHTML = icon('play');
  $('play').setAttribute('aria-label','Play');
  showStill();
};
player.onloadedmetadata = () => {
  if (startTime !== null) seek(startTime);
  startTime = null;
};
player.onloadeddata = () => {showStill(); updateTime();};
player.ontimeupdate = updateTime;
player.onseeked = () => { updateTime(); showStill(); };
player.onerror = () => {
  $('playbackError').hidden = false;
  $('markers').hidden = $('still').hidden = true;
};
$('full').onclick = () => player.requestFullscreen().catch(error);
$('rate').onchange = e => player.playbackRate = parseFloat(e.target.value);
$('mute').onclick = () => {
  player.muted = !player.muted;
  $('mute').innerHTML = icon(player.muted ? 'muted' : 'volume');
  $('mute').title = player.muted ? 'Unmute' : 'Mute';
  $('mute').setAttribute('aria-label',$('mute').title);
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
  for (const row of rows) {
    const tr = document.querySelector('tbody').insertRow();
    const time = row[index];
    const linked = Number.isFinite(time) && time >= 0 && time <= clip.duration;
    if (linked) {
      rowTimes.push(time);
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
  rowTimes.sort((a,b)=>a-b);
  $('feedback').textContent = truncated ? 'First 500 rows' : rows.length + (rows.length === 1 ? ' row' : ' rows');
  $('copy').disabled = !rows.length;
  if (!rows.length) showMessage('No matching rows. Try Frames to inspect the recording.');
  $('linkHint').textContent = rowTimes.length ? (clip.robot && $('sql').value === clip.examples.motion ?
    '600 ms displacement error · Select a row to inspect the start.' : 'Select a row to jump to the recording.') :
    'Include a numeric t_s column to link results to playback.';
}
async function run() {
  if (running || !clip) return;
  running = true;
  rowTimes = [];
  $('run').disabled = $('copy').disabled = true;
  $('feedback').textContent = 'Running…';
  $('linkHint').textContent = '';
  document.querySelector('thead').replaceChildren();
  document.querySelector('tbody').replaceChildren();
  document.querySelector('.results').scrollTop = 0;
  showMessage('');
  try {
    results = await invoke('query', {sql:$('sql').value});
    render(results);
  } catch (err) {
    $('feedback').textContent = 'Query failed';
    showMessage(String(err),true);
  } finally {
    running = false;
    $('run').disabled = false;
  }
}
function highlight() {
  if (!clip) return;
  $('viewTitle').textContent = origin !== null ? 'Motion fork' : 'Custom query';
  const q = $('sql').value;
  for (const button of presets) {
    const active = origin === null && !button.hidden && clip.examples[button.dataset.query] === q;
    button.classList.toggle('active', active);
    if (active) $('viewTitle').textContent = button.textContent;
  }
  // Keep highlighted text in a separate, non-interactive layer behind the editor.
  const pre = $('highlight');
  pre.replaceChildren();
  const pattern = /('(?:''|[^'])*')|\b(select|from|order|by|where|as|join|on|and|or|limit|desc|asc|group|is|null|not|with|having|distinct|between|in)\b|\b(\d+\.?\d*)\b/gi;
  let pos = 0;
  for (const match of q.matchAll(pattern)) {
    const token = document.createElement(match[1] ? 'em' : match[2] ? 'b' : 'span');
    token.textContent = match[0];
    pre.append(q.slice(pos,match.index),token);
    pos = match.index + match[0].length;
  }
  pre.append(q.slice(pos)+'\n');
  syncScroll();
}
function syncScroll() {
  $('highlight').scrollTop = $('sql').scrollTop;
  $('highlight').scrollLeft = $('sql').scrollLeft;
}
async function preset(name) {
  if (running || !clip) return;
  if (name === 'forecasts') {
    const frame = origin ?? frameAt(player.currentTime);
    const ms = Math.min(Number($('horizon').value),clip.robot.samples.length-frame-1)*100;
    if (!frame || !ms) return error('Choose a point with a previous and a later sensor reading.');
    clip.examples.forecasts = comparisonSql.replace('{time}', frame/10).replace('{ms}', ms);
  }
  $('sql').value = clip.examples[name];
  $('sql').scrollLeft = $('sql').scrollTop = 0;
  setMode(false);
  await run();
}
$('sql').oninput = highlight;
$('sql').onscroll = syncScroll;
for (const button of presets) button.onclick = () => preset(button.dataset.query);
$('run').onclick = run;
$('copy').onclick = async () => {
  const csv = [results.columns,...results.rows].map(row => row.map(v => {
    const s = v === null ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v);
    return '"' + s.replaceAll('"','""') + '"';
  }).join(',')).join('\r\n');
  try {
    await navigator.clipboard.writeText(csv);
    $('copy').innerHTML = icon('check');
    setTimeout(() => $('copy').innerHTML = icon('copy'),1400);
  } catch { error('Could not copy. Select the table text and press ⌘C.'); }
};
function explain(title, text) {
  $('title').textContent = title;
  $('description').textContent = text;
  $('details').showModal();
}
$('info').onclick = () => {
  if (!clip) return;
  const r = clip.robot;
  const lines = [clip.width+' × '+clip.height+'  ·  '+stamp(clip.duration)+'  ·  '+(clip.hasAudio?'Audio and video':'Video only'),
    r ? 'Movensys Dobot CR3A Push-T · Recording 128\nMohsin Ali / Movensys · Apache 2.0\nPlayback uses an H.264 copy. Markers show the grayscale tracker and the robot reading mapped onto the image. The tracker sometimes follows the wrong object.' :
    'Visual change measures the difference between grayscale samples. Audio peaks show the loudest sample in each window. Traces are scaled for visibility.',
    r ? 'Forks start from measured tool XY, using the last 100 ms of motion. Blood projects independent paths. These experiments establish neither block motion nor contact.' :
    'The temporary index is replaced on import. Originals stay on this Mac.',
    'Playback SHA-256\n'+clip.sha256];
  if (r) lines.push('Original video SHA-256\n'+r.video,'Robot log SHA-256\n'+r.log,'Dataset revision\n'+r.revision);
  explain(clip.filename,lines.join('\n\n'));
};
$('schema').onclick = () => explain('Tables and measurements',
  (clip.robot ? 'motion  ·  t_s, frame_index, sensor_x_mm, sensor_y_mm, camera_x_mm, camera_y_mm, error_mm\nZero-based, 10 Hz. Error compares camera and sensor displacement over the following 600 ms.\n\nprojections  ·  t_s, frame_index, speed_pct, horizon_ms, x_mm, y_mm, miss_mm\nSimulated tool positions at 0, 50, 100 or 150% of measured velocity. Miss is distance to the recorded endpoint.\n\n' : '') +
  'frames  ·  t_s, frame_no, brightness_pct, change_pct\nSampled up to five times per second. Frame numbers start at one.\n\naudio  ·  t_s, end_s, rms_dbfs, peak_dbfs\n100 ms windows relative to full scale. Silence is capped at −120 dBFS.\n\nevents  ·  t_s, kind, value, unit, frame_no\nVisual changes of at least 12% and the start of audio runs at or above −20 dBFS RMS. Coincidences pairs these within 200 ms.\n\nsource  ·  sha256, filename, duration_s, width, height, has_audio');
$('shortcuts').onclick = () => explain('Keyboard shortcuts',
  '⌘ O     Open video\n⌘ B     Toggle sidebar\n⌘ ↵     Run SQL query\nSpace     Play or pause\n←   →     Previous or next result time\nEnter     Seek to the focused result\n?     Show shortcuts\nEsc     Close dialog');
document.addEventListener('keydown', e => {
  if ($('details').open || loading) return;
  const mod = e.metaKey || e.ctrlKey;
  if (mod && e.key.toLowerCase() === 'o') openVideo('choose');
  else if (mod && e.key.toLowerCase() === 'b') $('collapse').click();
  else if (clip && mod && e.key === 'Enter' && origin === null) run();
  else if (mod || ['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName)) return;
  else if (e.key === '?') $('shortcuts').click();
  else if (clip && e.code === 'Space' && e.target.tagName !== 'BUTTON') $('play').click();
  else if (clip && ['ArrowLeft','ArrowRight'].includes(e.key)) jump(e.key === 'ArrowLeft' ? -1 : 1);
  else return;
  e.preventDefault();
});
initComparison();
openVideo('sample');
