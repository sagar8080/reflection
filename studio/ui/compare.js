// The recording playhead can move without changing the pinned fork.
let origin = null;

function setMode(compare) {
  $('console').hidden = compare;
  $('comparison').hidden = !compare;
  $('mode').innerHTML = compare ? icon('code') + 'SQL editor' : icon('fork') + 'Fork motion';
  if (!compare) origin = null;
  highlight();
  draw();
}

function fork(at = player.currentTime) {
  const points = clip.robot.samples;
  player.pause();
  const frame = frameAt(at);
  if (!frame || frame >= points.length-1) {
    error('Choose a point with a previous and a later sensor reading.');
    return;
  }
  origin = frame;
  seek(frame / 10);
  setMode(true);
  $('origin').textContent = 'From ' + stamp(frame/10);
  $('horizon').max = Math.min(12, points.length-1-frame);
  comparePaths();
}

function syncFork() {
  if (origin === null) return;
  const frame = frameAt(player.currentTime);
  $('refork').disabled = frame === origin;
  const atEnd = frame === origin + Number($('horizon').value);
  $('outcome').textContent = atEnd ? 'Back to start' : 'View outcome';
}

function comparePaths() {
  if (origin === null) return;
  const samples = clip.robot.samples;
  const count = Number($('horizon').value), speed = Number($('speed').value);
  syncFork();
  const recorded = samples.slice(origin, origin+count+1).map(p => p.position);
  const simulated = [recorded[0], ...samples[origin].branches[speed].slice(0,count)];
  $('distance').textContent = simulated.at(-1)[2].toFixed(2) + ' mm apart';
  $('ahead').textContent = (count*100) + ' ms';
  $('assumption').textContent = speed === 0 ?
    'Hold the tool at its measured starting point. The recorded path shows what happened.' :
    'Project ' + speed + '% of the last measured velocity in a straight line. No forces or collisions.';
  const {ctx, w, h} = surface($('paths'));
  if (!w || !h) return;
  ctx.fillStyle = '#101115';
  ctx.fillRect(0,0,w,h);
  const points = recorded.concat(simulated);
  const range = [0,1].map(k => {
    const values = points.map(p => p[k]);
    const low = Math.min(...values), high = Math.max(...values);
    return {mid:(low+high)/2, span:Math.max(10,high-low)};
  });
  const scale = Math.min((w-62)/range[0].span, (h-40)/range[1].span);
  const px = p => [w/2+(p[0]-range[0].mid)*scale, h/2-(p[1]-range[1].mid)*scale];
  const step = [1,2,5,10,20,50,100,200,500,1000].find(n => n*scale > 22) || 1000;
  ctx.fillStyle = '#24252c';
  for (let x=0;x<w;x+=step*scale) ctx.fillRect(x,0,1,h);
  for (let y=0;y<h;y+=step*scale) ctx.fillRect(0,y,w,1);
  ctx.fillStyle = '#a7a8b2';
  ctx.font = '11px Menlo';
  ctx.fillText(step+' mm grid',10,h-9);
  function path(series, color, dashed) {
    ctx.strokeStyle = ctx.fillStyle = color;
    ctx.lineWidth = 2.4;
    ctx.setLineDash(dashed ? [6,4] : []);
    ctx.beginPath();
    series.forEach(p => ctx.lineTo(...px(p)));
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.arc(...px(series.at(-1)),5,0,Math.PI*2);
    ctx.fill();
  }
  path(recorded, '#ffbf74',false);
  path(simulated, '#b3acff',true);
  ctx.beginPath();
  ctx.arc(...px(recorded[0]),3,0,Math.PI*2);
  ctx.fillStyle = 'white';
  ctx.fill();
  draw();
}

function initComparison() {
  $('mode').onclick = () => origin === null ? fork() : setMode(false);
  $('refork').onclick = () => fork();
  $('outcome').onclick = () => {
    const end = origin + Number($('horizon').value);
    seek((frameAt(player.currentTime) === end ? origin : end)/10);
  };
  $('speed').onchange = $('horizon').oninput = comparePaths;
  new ResizeObserver(comparePaths).observe($('paths'));
}
