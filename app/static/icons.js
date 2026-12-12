const paths = {
  example:'M10 3L8 9l-6 2 6 2 2 6 2-6 6-2-6-2zM19 3v4m-2-2h4M18 16v5m-2.5-2.5h5',
  studio:'M3 10v4m4-8v12m5-15v18m5-14v10m4-7v4',
  models:'M3 7l9-4 9 4-9 4-9-4zm0 5 9 4 9-4M3 17l9 4 9-4',
  history:'M3 4v5h5M3 9a9 9 0 1 1 .5 7M12 7v5l3 2',
  library:'M4 5v14M8 5v14m4-14v14m3-13 5 12',
  settings:'M3 7h3m4 0h11M3 17h11m4 0h3M10 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0zm8 10a2 2 0 1 1-4 0 2 2 0 0 1 4 0z',
  upload:'M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5',
  download:'M12 3v13m-5-5 5 5 5-5M4 16v4h16v-4',
  doc:'M6 3h8l5 5v13H5V3h1zm8 0v6h5M9 13h6m-6 4h6',
  parts:'M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5',
  chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
  fish:'M3 12c4-7 11-7 15-1l4-4v10l-4-4c-4 6-11 6-15-1zm5-1v1',
  moss:'M2 5h14v10h-6l-4 4v-4H2zM19 8h3v11h-3v2l-4-2h-4M7 9v2m4-2v2',
  omnivoice:'M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0M3 12h18M12 3q-8 9 0 18 8-9 0-18',
  voxtral:'M3 5v14m4-9v9m5-5v5m5-9v9m4-14v14',
  pocket:'M3 5h18v7a9 9 0 0 1-18 0zM8 10l4 4 4-4',
  qwen3:'M12 3 21 9l-3 11H6L3 9zM3 9l9 5 9-5M12 3v11l-6 6m6-6 6 6',
  kokoro:'M20 3C18 6 5 3 5 13a6 6 0 0 0 6 6c9 0 10-10 9-16zM3 21l12-11',
  chatterbox:'M4 4h16v12h-9l-6 4v-4H3V4zm4 5v2m4-4v6m4-4v2',
  voxcpm2:'M3 12h3l3-8 5 16 3-8h4',
  dia2:'M3 4h13v10H9l-5 4v-4H3zM19 8h2v11h-2v3l-5-3h-4v-2',
  play:'M7 4l13 8-13 8z', pause:'M7 5v14M17 5v14', close:'M6 6l12 12M6 18 18 6',
  moon:'M19 14a8 8 0 0 1-9-10 8.5 8.5 0 1 0 9 10z',
  help:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM9 9a3 3 0 1 1 4 3c-1 .6-1 1-1 2m0 3h.01',
};
export function icon(name) {
  return `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name] || paths.studio}"/></svg>`;
}
