const icons = {
  plus: 'M12 5v14M5 12h14',
  video: 'M4 5h10q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2ZM16 10l6-4v12l-6-4',
  panel: 'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2ZM9 4v16',
  sun: 'M3 17h18M6 21h12M12 3v4M3 8l3 3M21 8l-3 3M7 17a5 5 0 1 1 10 0',
  arm: 'M4 21h13M7 21l2-7-4-6 3-4 10 4-1 4-7-2 3 4 1 7M18 10l3 2-1 4m-4-3v3M7 7h.1',
  fork: 'M6 16V8M8 17c7 0 10-3 10-9M3 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0M15 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0M3 19a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
  list: 'M9 6h12M9 12h12M9 18h12M3 6h1M3 12h1M3 18h1',
  target: 'M4 12a8 8 0 1 0 16 0 8 8 0 1 0-16 0M12 2v4m0 12v4M2 12h4m12 0h4m-10 0h.1',
  image: 'M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM3 17l6-6 5 5 3-3 4 4M16 8a1 1 0 1 0 .01 0',
  wave: 'M2 12h4l3-9 5 18 3-12 2 3h3',
  audio: 'M3 10v4M7.5 6v12M12 3v18M16.5 7v10M21 10v4',
  overlap: 'M1 12a7 7 0 1 0 14 0 7 7 0 1 0-14 0M9 12a7 7 0 1 0 14 0 7 7 0 1 0-14 0',
  film: 'M3 4h18v16H3ZM7 4v16M17 4v16M7 12h10M3 9h4m10 0h4M3 15h4m10 0h4',
  keyboard: 'M4 5h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2ZM6 9h.1m4 0h.1m4 0h.1m4 0h.1M6 12h.1m4 0h.1m4 0h.1m4 0h.1M8 15h8',
  chevron: 'M9 6l6 6-6 6', arrow:'M4 12h16m-6-6 6 6-6 6',
  info: 'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M12 11v5M12 8h.01',
  full: 'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',
  eye: 'M2 12Q12-4 22 12 12 28 2 12ZM9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
  previous: 'M6 5v14M18 5 8 12l10 7Z', next: 'M18 5v14M6 5l10 7-10 7Z',
  play: 'M6 4v16l13-8Z', pause:'M6 5h4v14H6ZM14 5h4v14h-4Z',
  volume: 'M3 9h4l5-4v14l-5-4H3ZM16 9q3 3 0 6m3-9q5 6 0 12',
  muted: 'M3 9h4l5-4v14l-5-4H3ZM16 10l5 5m0-5-5 5',
  code: 'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
  db: 'M4 6a8 3 0 1 0 16 0 8 3 0 1 0-16 0M4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0',
  copy: 'M9 9h12v12H9ZM15 5V3H3v12h2', check: 'M5 12l5 5L20 6',
  timeline:'M3 5v14M21 5v14M6 8h8v3H6ZM11 14h7v3h-7Z'
};
function icon(name) {
  const fill = ['pause','play'].includes(name) ? 'currentColor' : 'none';
  return `<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="${fill}" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[name]}"/></svg>`;
}
document.querySelectorAll('[data-icon]').forEach(el => el.innerHTML = icon(el.dataset.icon));
