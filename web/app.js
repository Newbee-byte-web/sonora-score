/* Sonora 声谱 — local-first front-end with real local-server accounts and a real transcription bridge. */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const STORAGE_KEY = 'sonora.app.v1';
  const NEXT_KEY = 'sonora.next';
  const API_KEY = 'sonora.apiKey';
  const AUDIO_EXTENSIONS = ['mp3', 'wav', 'flac', 'm4a', 'aac', 'ogg', 'oga', 'opus', 'wma', 'aiff', 'aif', 'amr', 'webm', 'mp4'];
  const AUDIO_ACCEPT = AUDIO_EXTENSIONS.map(ext => '.' + ext).concat(['audio/*']).join(',');
  const MAX_CLIP_SECONDS = 600;
  const MIN_CLIP_SECONDS = 1;
  const PORTABLE_PIANO_ONLY = window.__SONORA_PORTABLE_PROFILE__ === 'piano';

  const ICON_PATHS = {
    arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    upload: '<path d="M12 16V4m0 0L7 9m5-5 5 5"/><path d="M4 20h16"/>',
    download: '<path d="M12 4v12m0 0 5-5m-5 5-5-5"/><path d="M4 20h16"/>',
    play: '<path d="M8 5.3v13.4L19 12 8 5.3Z" fill="currentColor" stroke="none"/>',
    pause: '<path d="M7.5 5h3v14h-3zM13.5 5h3v14h-3z" fill="currentColor" stroke="none"/>',
    music: '<path d="M9 18V5l10-2v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/>',
    wave: '<path d="M2 12h3l2-7 4 14 3-11 2 6h6"/>',
    spark: '<path d="m12 3-1.6 5.2L5 10l5.4 1.8L12 17l1.6-5.2L19 10l-5.4-1.8L12 3Z"/><path d="m19 16-.7 2.3L16 19l2.3.7L19 22l.7-2.3L22 19l-2.3-.7L19 16Z"/>',
    user: '<circle cx="12" cy="8" r="3.5"/><path d="M4.5 20c.7-3.4 3.4-5.5 7.5-5.5s6.8 2.1 7.5 5.5"/>',
    users: '<circle cx="9" cy="8" r="3"/><path d="M3 19c.6-3 2.7-4.7 6-4.7s5.4 1.7 6 4.7"/><path d="M16 5.2a1.5 1.5 0 0 1 0 2.9M17 14c2.2.4 3.6 1.9 4 4.3"/>',
    switch: '<path d="M4 7h15m0 0-3-3m3 3-3 3M20 17H5m0 0 3 3m-3-3 3-3"/>',
    logout: '<path d="M10 5H5v14h5M13 8l4 4-4 4M17 12H9"/>',
    login: '<path d="M14 5h5v14h-5M10 8l4 4-4 4M4 12h10"/>',
    userPlus: '<circle cx="9" cy="8" r="3.3"/><path d="M3 19c.6-3 2.8-4.7 6-4.7 1.5 0 2.8.3 3.8.9M18 9v6m-3-3h6"/>',
    mail: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m4 7 8 6 8-6"/>',
    lock: '<rect x="5" y="10" width="14" height="10" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v2"/>',
    eye: '<path d="M2.5 12s3.4-6 9.5-6 9.5 6 9.5 6-3.4 6-9.5 6-9.5-6-9.5-6Z"/><circle cx="12" cy="12" r="2.5"/>',
    eyeOff: '<path d="m4 4 16 16M10.2 6.3A10 10 0 0 1 12 6c6.1 0 9.5 6 9.5 6a16 16 0 0 1-3.2 3.7M7 7.5A16 16 0 0 0 2.5 12s3.4 6 9.5 6c1.3 0 2.5-.2 3.6-.6"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    link: '<path d="M10 13a5 5 0 0 0 7.1.1l2-2a5 5 0 0 0-7.1-7.1l-1 1"/><path d="M14 11a5 5 0 0 0-7.1-.1l-2 2A5 5 0 0 0 12 20l1-1"/>',
    library: '<path d="M4 5h4v14H4zM10 5h4v14h-4zM16.5 5.5l3 13.5-3 .7-3-13.5z"/>',
    home: '<path d="M3.5 11 12 4l8.5 7"/><path d="M5.5 10v10h13V10M10 20v-6h4v6"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-9.5v.2"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3m-8 0 1 13h8l1-13M10 11v6m4-6v6"/>',
    outer: '<path d="M14 4h6v6M20 4 11 13M10 5H5v14h14v-5"/>',
    key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9 2 2-2 2 2 2-2 2-2-2-2 2"/>',
    refresh: '<path d="M20 5v5h-5M4 19v-5h5"/><path d="M6.1 8.7A7 7 0 0 1 19 9M17.9 15.3A7 7 0 0 1 5 15"/>',
    fileText: '<path d="M6 3h8l4 4v14H6zM14 3v5h5M9 13h6M9 17h6"/>',
    shield: '<path d="M12 3 4.5 6v6c0 4.2 3.1 7.2 7.5 9 4.4-1.8 7.5-4.8 7.5-9V6L12 3Z"/><path d="m8.5 12 2.4 2.4 4.5-4.8"/>',
    piano: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M8 4v10M12 4v10M16 4v10M6.5 14v6M10 14v6M14 14v6M17.5 14v6"/>',
    guitar: '<path d="M15 4h4v4l-5 4c2.2 3.1 1.8 8-2.6 8-2.2 0-4.4-1.8-4.4-4.2 0-4.2 4.6-5.2 7.5-3.8L15 4Z"/><circle cx="9" cy="15" r="1"/><path d="m12 9 3-3"/>',
    hourglass: '<path d="M6 3h12M6 21h12M7 3c0 5 4 5 5 9-1 4-5 4-5 9M17 3c0 5-4 5-5 9 1 4 5 4 5 9"/>'
  };

  function icon(name, cls = 'icon') {
    return `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON_PATHS[name] || ''}</svg>`;
  }

  function logoMark() {
    return `<svg class="brand-mark" viewBox="0 0 40 40" fill="none" aria-hidden="true"><circle cx="20" cy="20" r="15.5" stroke="currentColor" stroke-width="2.2"/><path d="M11 22v-4m4.5 7V15m4.5 10V11m4.5 10V13m4.5 9v-7" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>`;
  }

  function brand(href = '#/') {
    return `<a class="brand" href="${href}" aria-label="Sonora 声谱，首页">${logoMark()}<span class="brand-word">SONORA<span class="brand-cn">声谱</span></span></a>`;
  }

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  }

  const SAMPLE_PROJECT = {
    id: 'sample-sonora-original', title: 'Sonora 示例练习', artist: 'Sonora 原创示例', durationSec: 11.8,
    noteCount: 24, measureCount: 5, bpm: 50, key: 'C major', badge: '内置示例',
    status: 'ready', createdAt: '2026-12-21', sourceType: 'sample', transcriptionMode: 'piano',
    audio: 'assets/sonora-demo.wav', link: 'assets/sample-sonora.html', midi: 'assets/sample-sonora.mid'
  };
  const GUITAR_SAMPLE_PROJECT = {
    id: 'sample-sonora-guitar', title: 'Sonora 吉他示例练习', artist: 'Sonora 原创吉他示例', durationSec: 14.2,
    noteCount: 108, measureCount: 7, bpm: 81.08, key: 'C major', badge: '内置吉他示例',
    status: 'ready', createdAt: '2026-12-22', sourceType: 'sample', transcriptionMode: 'guitar',
    audio: 'assets/sonora-guitar-demo.wav', link: 'assets/sample-sonora-guitar.html',
    midi: 'assets/sample-sonora-guitar.mid'
  };
  // v1.9.1: three public-domain piano editions fetched from the Mutopia
  // Project.  PDFs, original MIDI and LilyPond source stay local inside the
  // app; the license/source details are recorded in SOURCES.json beside them.
  const PUBLIC_PIANO_SCORES = [
    {
      id: 'public-bach-bwv-anh118', title: '小步舞曲 · 降B大调（BWV Anh. 118）', artist: 'J. S. Bach · Mutopia 公版',
      durationSec: 78, noteCount: 225, measureCount: 26, bpm: 60, key: 'B-flat major', badge: '公版曲谱 · Mutopia',
      status: 'ready', createdAt: '2026-12-24', sourceType: 'public-score', transcriptionMode: 'piano',
      link: 'assets/public-scores/bach-bwv-anh118.pdf', linkLabel: '打开公版乐谱 PDF',
      midi: 'assets/public-scores/bach-bwv-anh118.midi', midiFilename: 'Bach-BWV-Anh118.midi',
      sourceUrl: 'https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=1014', sourceLabel: 'Mutopia Project · Public Domain',
      license: 'Public Domain'
    },
    {
      id: 'public-bach-bwv-anh120', title: '小步舞曲 · A小调（BWV Anh. 120）', artist: 'J. S. Bach · Mutopia 公版',
      durationSec: 63.75, noteCount: 165, measureCount: 28, bpm: 80, key: 'A minor', badge: '公版曲谱 · Mutopia',
      status: 'ready', createdAt: '2026-12-24', sourceType: 'public-score', transcriptionMode: 'piano',
      link: 'assets/public-scores/bach-bwv-anh120.pdf', linkLabel: '打开公版乐谱 PDF',
      midi: 'assets/public-scores/bach-bwv-anh120.midi', midiFilename: 'Bach-BWV-Anh120.midi',
      sourceUrl: 'https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=1612', sourceLabel: 'Mutopia Project · Public Domain',
      license: 'Public Domain'
    },
    {
      id: 'public-bach-bwv-anh121', title: '小步舞曲 · C小调（BWV Anh. 121）', artist: 'J. S. Bach · Mutopia 公版',
      durationSec: 40, noteCount: 149, measureCount: 24, bpm: 108, key: 'C minor', badge: '公版曲谱 · Mutopia',
      status: 'ready', createdAt: '2026-12-24', sourceType: 'public-score', transcriptionMode: 'piano',
      link: 'assets/public-scores/bach-bwv-anh121.pdf', linkLabel: '打开公版乐谱 PDF',
      midi: 'assets/public-scores/bach-bwv-anh121.midi', midiFilename: 'Bach-BWV-Anh121.midi',
      sourceUrl: 'https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=1613', sourceLabel: 'Mutopia Project · Public Domain',
      license: 'Public Domain'
    }
  ];
  const BUILTIN_PROJECTS = [GUITAR_SAMPLE_PROJECT, SAMPLE_PROJECT, ...PUBLIC_PIANO_SCORES];
  const WORKSPACE_META = {
    piano: {
      mode: 'piano', route: '/app/piano', number: '01', label: '钢琴转谱', icon: 'piano',
      eyebrow: 'PIANO TRANSCRIPTION', tag: '大钢琴采样',
      title: '把钢琴的声音，写成可跟弹的谱。',
      description: 'Transkun 2 识别钢琴音符，Beat This! 估计节拍；保留踏板与更细的演奏细节。',
      enter: '进入钢琴工作台', sampleLabel: '内置钢琴示例', note: 'Transkun 2 · 踏板延音 · 五线谱与 MIDI'
    },
    guitar: {
      mode: 'guitar', route: '/app/guitar', number: '02', label: '吉他转谱', icon: 'guitar',
      eyebrow: 'GUITAR TRANSCRIPTION', tag: '原声吉他采样',
      title: '把拨弦的声音，写成六线谱。',
      description: '干净吉他由 SynthTab 直接识别六弦品位，Basic Pitch 只补重复拨弦；听的是原声吉他采样。',
      enter: '进入吉他工作台', sampleLabel: '内置吉他示例', note: 'SynthTab · 六线谱/弦品 · “现在怎么弹”'
    }
  };
  function workspaceModeForPath(path) {
    if (path === '/app/piano') return 'piano';
    if (path === '/app/guitar') return 'guitar';
    return null;
  }
  function workspaceRoute(mode) { return WORKSPACE_META[mode === 'guitar' ? 'guitar' : 'piano'].route; }
  function projectMode(project) {
    if (!project) return 'piano';
    if (project.transcriptionMode === 'guitar' || project.mode === 'guitar' ||
        project.report?.mode === 'guitar') return 'guitar';
    return 'piano';
  }
  function sampleProjectForMode(mode) {
    return mode === 'guitar' ? GUITAR_SAMPLE_PROJECT : SAMPLE_PROJECT;
  }

  const DEMO_ACCOUNTS = [
    {
      id: 'u_lin', name: '林夏', email: 'demo@sonora.app',
      plan: '探索者', createdAt: '2026-12-01T10:00:00.000Z', colorA: '#61ead2', colorB: '#5c75ef'
    },
    {
      id: 'u_mira', name: 'Mira', email: 'mira@sonora.app',
      plan: '夜曲收藏家', createdAt: '2026-11-18T18:00:00.000Z', colorA: '#ffd166', colorB: '#ff8d74'
    }
  ];
  const PROVIDERS = {
    'local-bridge': {
      title: 'Sonora 本地转谱服务', short: '本地转谱', badge: '推荐',
      desc: '连接本机运行的 Sonora 转谱服务：同一连接下使用钢琴独奏或吉他六线谱模式。',
      baseUrl: 'http://127.0.0.1:8765', model: 'transkun-2+beat-this'
    },
    custom: {
      title: '自定义转谱 API', short: '自定义 API', badge: '可扩展',
      desc: '任何实现同一套作业协议的服务都可以接入：填写 Base URL、密钥和模型 ID。',
      baseUrl: '', model: ''
    }
  };
  const ENGINE_META = {
    piano: {
      index: '01', name: '钢琴转谱', badge: '钢琴 · 独立工作区', engine: 'Transkun 2 + Beat This!',
      description: 'Transkun 2 识别钢琴音符，Beat This! 估计节拍；保留踏板与钢琴细节，量化到五线谱、卷帘与 MIDI。',
      bestFor: '较纯净的钢琴独奏录音'
    },
    guitar: {
      index: '02', name: '吉他转谱', badge: '吉他 · 独立工作区', engine: 'SynthTab TabCNNx4 直接弦品 + Basic Pitch 起音辅助（干净吉他）',
      description: '较纯净吉他由 SynthTab 直接逐弦逐品识别；混音走 HTDemucs_6s 隔离回退。原声吉他采样试听，出六线谱与“现在怎么弹”提示。',
      bestFor: '较纯净的吉他独奏，或吉他为主的清唱伴奏'
    }
  };

  function freshState() {
    return JSON.parse(JSON.stringify({
      version: 3, accounts: DEMO_ACCOUNTS, sessionEmail: null,
      connection: null, projects: [SAMPLE_PROJECT, GUITAR_SAMPLE_PROJECT, ...PUBLIC_PIANO_SCORES], drafts: [],
      activeJobs: { piano: null, guitar: null }, activeJob: null
    }));
  }

  let state;
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
    state = saved && typeof saved === 'object' ? saved : freshState();
    if (!Array.isArray(state.accounts)) state.accounts = [];
    for (const demo of DEMO_ACCOUNTS) {
      if (!state.accounts.some(a => a.email.toLowerCase() === demo.email)) state.accounts.push({ ...demo });
    }
    if (!Array.isArray(state.projects)) state.projects = [SAMPLE_PROJECT, GUITAR_SAMPLE_PROJECT, ...PUBLIC_PIANO_SCORES];
    // v1.4.0 shipped a One night placeholder that only existed on the author's
    // machine. Replace old sample cards in existing localStorage with the
    // self-contained, public-safe original demo shipped in web/assets/.
    state.projects = state.projects.filter(p => !(p && ['sample', 'public-score'].includes(p.sourceType)));
    state.projects.unshift(...BUILTIN_PROJECTS);
    if (!Array.isArray(state.drafts)) state.drafts = [];
    for (const d of state.drafts) if (d && !['piano', 'guitar'].includes(d.mode)) d.mode = 'piano';
    if (!('connection' in state)) state.connection = null;
    if (!state.activeJobs || typeof state.activeJobs !== 'object') {
      const legacy = state.activeJob && typeof state.activeJob === 'object' ? state.activeJob : null;
      state.activeJobs = { piano: null, guitar: null };
      if (legacy) state.activeJobs[projectMode(legacy)] = legacy;
    }
    state.activeJob = state.activeJobs[workspaceModeForPath(routeParts().path) || 'piano'] || null;
    delete state.transcriptionMode;
    if (state.connection && Array.isArray(state.connection.modes) &&
        state.connection.modes.some(m => m && m.id === 'general')) {
      state.connection.status = 'saved';
      state.connection.modes = [];
      delete state.connection.engineCache;
      delete state.connection.engineProbe;
    }
    if (state.sessionEmail && !state.accounts.some(a => a.email === state.sessionEmail)) state.sessionEmail = null;
    for (const account of state.accounts) delete account.passwordHash;
    state.version = 3;
    saveState();
  } catch (err) {
    state = freshState();
  }

  let draft = null;
  let draftWorkspaceMode = null;
  const draftCache = { piano: null, guitar: null };
  let pendingNext = '';
  let lastFocused = null;
  let modalSeq = 0;
  let dbPromise = null;
  let connectionBusy = false;
  const jobPoll = {
    piano: { timer: null, id: null, failures: 0 },
    guitar: { timer: null, id: null, failures: 0 }
  };
  let appBooted = false;
  let heroWheelAccum = 0;
  let heroWheelDirection = 0;
  let heroWheelResetTimer = null;
  let heroWheelLocked = false;
  let checkupSnapshot = null;
  let checkupLoading = false;
  let checkupError = '';
  let engineRepair = null;
  let engineRepairBusy = false;
  let engineRepairPollTimer = null;
  let engineRepairRefreshKey = '';
  let engineRepairSawRunning = false;
  let recentNoteRainTimer = null;
  const HERO_WHEEL_FLIP_THRESHOLD = 48;
  const HERO_WHEEL_RESET_MS = 260;
  const HERO_WHEEL_LOCK_MS = 480;

  function saveState() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); } catch (err) { /* private mode / quota */ }
  }
  function activeJobForMode(mode) {
    if (!state.activeJobs) state.activeJobs = { piano: null, guitar: null };
    return state.activeJobs[mode === 'guitar' ? 'guitar' : 'piano'] || null;
  }
  function activeJob(mode = workspaceModeForPath(routeParts().path) || draftWorkspaceMode || 'piano') {
    return activeJobForMode(mode);
  }
  function setActiveJob(job, mode = workspaceModeForPath(routeParts().path) || draftWorkspaceMode || 'piano') {
    const key = mode === 'guitar' ? 'guitar' : 'piano';
    if (!state.activeJobs) state.activeJobs = { piano: null, guitar: null };
    state.activeJobs[key] = job || null;
    if (workspaceModeForPath(routeParts().path) === key) state.activeJob = job || null;
  }
  function allActiveJobs() {
    return ['piano', 'guitar'].map(mode => [mode, activeJobForMode(mode)]).filter(([, job]) => !!job);
  }
  function currentWorkspaceMode() { return workspaceModeForPath(routeParts().path); }
  function draftsFor(account, mode) {
    if (!account) return [];
    return state.drafts.filter(d => d && d.ownerEmail === account.email &&
      (mode === 'guitar' ? d.mode === 'guitar' : d.mode !== 'guitar'));
  }
  function projectsForMode(account, mode, generatedOnly = false) {
    const items = generatedOnly ? generatedProjects(account) : visibleProjects(account);
    return items.filter(p => p && projectMode(p) === (mode === 'guitar' ? 'guitar' : 'piano'));
  }
  function currentAccount() {
    if (!state.sessionEmail) return null;
    return state.accounts.find(a => a.email === state.sessionEmail) || null;
  }
  function visibleProjects(account) {
    if (!account) return [];
    return state.projects.filter(p => !p.ownerEmail || p.ownerEmail === account.email);
  }
  function generatedProjects(account) {
    if (!account) return [];
    return state.projects.filter(p => p.ownerEmail === account.email && p.sourceType !== 'sample');
  }
  function initialsOf(name) {
    const t = String(name || '').trim();
    if (!t) return 'S';
    const words = t.split(/\s+/);
    if (words.length > 1 && /^[\x00-\x7F]/.test(words[0])) return (words[0][0] + words[1][0]).toUpperCase();
    return t.slice(-2).toUpperCase();
  }
  function avatarStyle(account) {
    return `--avatar-a:${account.colorA || '#61ead2'};--avatar-b:${account.colorB || '#5c75ef'}`;
  }
  function avatar(account, extra = '') {
    if (!account) return `<span class="avatar guest ${extra}">访</span>`;
    return `<span class="avatar ${extra}" style="${avatarStyle(account)}" aria-hidden="true">${esc(initialsOf(account.name))}${extra.includes('large') ? '' : '<span class="online"></span>'}</span>`;
  }
  function formatBytes(bytes) {
    if (!Number.isFinite(bytes)) return '';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(0) + ' KB';
    return (bytes / 1024 / 1024).toFixed(1) + ' MB';
  }
  function formatSeconds(sec, decimals = 1) {
    if (!Number.isFinite(sec)) return '—';
    const m = Math.floor(sec / 60);
    const s = (sec - m * 60).toFixed(decimals).padStart(decimals ? 3 + decimals : 2, '0');
    return `${String(m).padStart(2, '0')}:${s}`;
  }
  function formatDate(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '—';
    return `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日`;
  }
  function formatShare(share) {
    const value = Number(share);
    if (!Number.isFinite(value)) return '—';
    if (value <= 0) return '0%';
    if (value < 0.0001) return '<0.01%';
    return (value * 100).toFixed(value < 0.1 ? 2 : 1).replace(/\.?0+$/, '') + '%';
  }
  function formatDurationWords(seconds) {
    const value = Number(seconds);
    if (!Number.isFinite(value) || value < 0) return '—';
    if (value < 60) return value.toFixed(value < 10 ? 1 : 0) + ' 秒';
    const minutes = Math.floor(value / 60);
    const rest = Math.round(value - minutes * 60);
    return minutes + ' 分钟' + (rest ? ' ' + rest + ' 秒' : '');
  }
  function titleFromName(name) {
    const base = String(name || '').replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim();
    return (base || '我的录音').slice(0, 80);
  }

  function clipBounds(d) {
    const source = Math.max(0, Number(d && d.durationSec) || 0);
    let start = Number(d && d.clipStart);
    let end = Number(d && d.clipEnd);
    if (!Number.isFinite(start)) start = 0;
    if (!Number.isFinite(end)) end = Math.min(source, MAX_CLIP_SECONDS);
    start = Math.max(0, Math.min(start, source));
    end = Math.max(start, Math.min(end, source));
    return { start, end, duration: end - start, source };
  }

  function clipError(d) {
    const b = clipBounds(d);
    if (b.source < MIN_CLIP_SECONDS) return '音频短于 1 秒，无法转谱。';
    if (b.duration < MIN_CLIP_SECONDS) return '所选区间短于 1 秒，请扩大区间再试。';
    if (b.duration > MAX_CLIP_SECONDS) return '所选区间超过 10 分钟（600 秒），请缩短区间再试。';
    return '';
  }

  /* ---------- server account API (same-origin at 8765, or loopback 8765 from static 4321) ---------- */
  function accountApiBase() {
    if (window.SONORA_ACCOUNT_API) return String(window.SONORA_ACCOUNT_API).replace(/\/+$/, '');
    if (location.protocol === 'file:') return 'http://127.0.0.1:8765';
    if (location.port === '4321') return 'http://127.0.0.1:8765';
    return location.origin;
  }
  async function authRequest(path, { method = 'GET', body = undefined } = {}) {
    const options = { method, credentials: 'include', headers: { Accept: 'application/json' } };
    if (body !== undefined) {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(accountApiBase() + path, options);
    } catch (err) {
      throw new Error('无法连接账号服务。请确认 http://127.0.0.1:8765 上的 Sonora 服务已启动。');
    }
    let data = null;
    try { data = await response.json(); } catch (err) { /* handled below */ }
    if (!response.ok || !data || data.ok === false) {
      const error = new Error(data && data.error ? data.error : `账号服务返回 HTTP ${response.status}`);
      error.status = response.status;
      throw error;
    }
    return data;
  }
  function rememberUser(user) {
    if (!user || !user.email) return null;
    const profile = {
      id: user.id || ('u_' + user.email), name: user.name || user.email.split('@')[0],
      email: String(user.email).toLowerCase(), plan: user.plan || '探索者',
      createdAt: user.createdAt || user.created_at || new Date().toISOString(),
      colorA: user.colorA || '#61ead2', colorB: user.colorB || '#5c75ef',
      accountType: 'server'
    };
    const existing = state.accounts.find(a => a.email.toLowerCase() === profile.email);
    if (existing) Object.assign(existing, profile); else state.accounts.push(profile);
    return existing || profile;
  }
  function setSessionUser(user) {
    if (!user) return;
    rememberUser(user);
    state.sessionEmail = String(user.email).toLowerCase();
  }
  function clearSessionUser() {
    state.sessionEmail = null;
  }
  async function restoreServerSession() {
    try {
      const response = await fetch(accountApiBase() + '/api/auth/me', {
        method: 'GET', credentials: 'include', headers: { Accept: 'application/json' }
      });
      if (response.ok) {
        const data = await response.json();
        if (data && data.ok && data.user) {
          setSessionUser(data.user); saveState();
          return true;
        }
      }
    } catch (err) {
      console.warn('account session check failed', err);
    }
    clearSessionUser(); saveState();
    return false;
  }
  async function bootApp() {
    await restoreServerSession();
    if (PORTABLE_PIANO_ONLY) await connectPortableRuntime();
    for (const [jobMode, job] of allActiveJobs()) {
      if (job.status === 'preparing' && !job.jobId) {
        job.status = 'error'; job.stage = 'error'; job.stageLabel = '上传未完成';
        job.error = '页面刷新时上传还没有完成。请回到草稿，再点一次“开始转谱”。';
      }
    }
    saveState();
    if (!location.hash) history.replaceState(null, '', location.pathname + location.search + '#/');
    appBooted = true;
    renderRoute();
    if (currentAccount()) syncScoresFromServer({ silent: true }).catch(() => {});
  }

  function toast(message, type = '') {
    const root = $('#toastRoot');
    const el = document.createElement('div');
    el.className = 'toast ' + type;
    el.textContent = message;
    root.appendChild(el);
    setTimeout(() => {
      el.classList.add('out');
      setTimeout(() => el.remove(), 220);
    }, 2800);
    while (root.children.length > 3) root.firstElementChild.remove();
  }

  function go(path) {
    if (!path) path = '/';
    if (location.hash === '#' + path) renderRoute();
    else location.hash = path;
  }
  function routeParts() {
    const raw = (location.hash || '#/').replace(/^#/, '') || '/';
    const [pathPart, queryPart = ''] = raw.split('?');
    const path = ('/' + pathPart.replace(/^\/+/, '')).replace(/\/+$/, '') || '/';
    return { path, query: new URLSearchParams(queryPart) };
  }
  function takeNext() {
    const fromSession = sessionStorage.getItem(NEXT_KEY) || '';
    const next = pendingNext || fromSession;
    pendingNext = '';
    sessionStorage.removeItem(NEXT_KEY);
    return next && next.startsWith('/') && !next.startsWith('//') ? next : '/app';
  }

  function closeAccountMenu() {
    const menu = $('#accountMenu');
    const box = $('#navAccount');
    const btn = $('.avatar-btn');
    if (menu) menu.hidden = true;
    if (box) box.classList.remove('open');
    if (btn) btn.setAttribute('aria-expanded', 'false');
  }
  function closeModal() {
    const root = $('#modalRoot');
    if (root.innerHTML) root.innerHTML = '';
    document.body.style.overflow = '';
    if (lastFocused && document.body.contains(lastFocused)) lastFocused.focus();
    lastFocused = null;
  }
  function openModal(html, small = false) {
    lastFocused = document.activeElement;
    const root = $('#modalRoot');
    root.innerHTML = `<div class="modal-backdrop" role="presentation"><div class="modal ${small ? 'small' : ''}" role="dialog" aria-modal="true" aria-label="账号操作"><button class="modal-close" type="button" data-action="close-modal" aria-label="关闭">${icon('close')}</button>${html}</div></div>`;
    document.body.style.overflow = 'hidden';
    const dialog = root.querySelector('.modal');
    const heading = dialog && dialog.querySelector('h2');
    if (heading) {
      heading.id = 'modal-title-' + (++modalSeq);
      dialog.removeAttribute('aria-label');
      dialog.setAttribute('aria-labelledby', heading.id);
    }
    const focusTarget = root.querySelector('.modal [data-modal-autofocus]') ||
      root.querySelector('.modal input, .modal select, .modal textarea') ||
      root.querySelector('.modal .modal-actions .btn:not(.danger)') ||
      root.querySelector('.modal button:not(.modal-close)') || root.querySelector('.modal-close');
    if (focusTarget) setTimeout(() => focusTarget.focus(), 30);
  }

  function accountMenuHtml(account) {
    if (!account) {
      return `<div class="account-menu" id="accountMenu" role="menu" hidden>
        <div class="account-head"><span class="avatar guest">访</span><div><strong>访客</strong><small>登录后保存你的谱库与连接</small></div></div>
        <a class="menu-item menu-feature" role="menuitem" href="#/my-scores">${icon('music')}我的谱子<span class="menu-note">登录后查看</span></a>
        <a class="menu-item" role="menuitem" href="#/login">${icon('login')}登录<span class="menu-note">ENTER</span></a>
        <a class="menu-item" role="menuitem" href="#/register">${icon('userPlus')}创建账号<span class="menu-note">NEW</span></a>
      </div>`;
    }
    return `<div class="account-menu" id="accountMenu" role="menu" hidden>
      <div class="account-head">${avatar(account)}<div><strong>${esc(account.name)}</strong><small>${esc(account.email)}</small></div></div>
      <a class="menu-item menu-feature" role="menuitem" href="#/my-scores">${icon('music')}我的谱子<span class="menu-note">${generatedProjects(account).length} 张</span></a>
      <button class="menu-item" type="button" role="menuitem" data-action="open-profile">${icon('user')}个人信息<span class="menu-note">PROFILE</span></button>
      <button class="menu-item" type="button" role="menuitem" data-action="open-switch">${icon('switch')}切换账号<span class="menu-note">SWITCH</span></button>
      <div class="menu-sep"></div>
      <button class="menu-item danger" type="button" role="menuitem" data-action="logout">${icon('logout')}退出登录</button>
    </div>`;
  }

  function renderNav(path) {
    const root = $('#navRoot');
    if (path === '/login' || path === '/register') {
      root.hidden = true;
      root.innerHTML = '';
      return;
    }
    root.hidden = false;
    const user = currentAccount();
    const links = [['/', '首页', 'home'], ['/app', '工作台', 'wave'], ['/library', '谱库', 'library'], ['/connect', '转谱引擎', 'link'], ['/checkup', '环境体检', 'shield']];
    const linkHtml = links.map(([href, label, ico]) => {
      const active = path === href || (href === '/library' && path === '/my-scores') ||
        (href !== '/' && path.startsWith(href + '/'));
      const current = path === href ? 'aria-current="page"' : active ? 'aria-current="location"' : '';
      return `<a class="nav-link ${active ? 'active' : ''}" href="#${href}" ${current}>${icon(ico)}${label}</a>`;
    }).join('');
    const accountBtn = user
      ? `<button class="avatar-btn" type="button" data-action="toggle-account-menu" aria-haspopup="menu" aria-expanded="false" aria-controls="accountMenu">${avatar(user)}${icon('arrow', 'icon chevron')}</button>`
      : `<button class="avatar-btn" type="button" data-action="toggle-account-menu" aria-haspopup="menu" aria-expanded="false" aria-controls="accountMenu" aria-label="访客菜单"><span class="avatar guest">访</span>${icon('arrow', 'icon chevron')}</button>`;
    root.innerHTML = `<header class="site-nav"><div class="nav-inner" id="navInner">
      ${brand('#/')}
      <button class="nav-toggle" type="button" data-action="toggle-nav" aria-label="打开导航" aria-expanded="false" aria-controls="navShell">${icon('menu')}</button>
      <div class="nav-shell" id="navShell">
        <nav class="nav-links" aria-label="主导航">${linkHtml}</nav>
        <div class="nav-account" id="navAccount">
          <span class="nav-note">${user ? 'LOCAL SERVER' : 'WELCOME'}</span>
          ${accountBtn}
          ${accountMenuHtml(user)}
        </div>
      </div>
    </div></header>`;
  }

  function landingHtml() {
    const user = currentAccount();
    const start = user ? '#/app' : '#/register';
    const startLabel = user ? '回到工作台' : '开始转谱';
    return `<div class="route-in">
      <section class="hero-wrap"><div class="container hero">
        <div class="hero-copy">
          <span class="eyebrow">PIANO TRANSCRIPTION · 让练习有迹可循</span>
          <h1><span class="line">把每一段旋律，</span><span class="line line-2"><span class="grad-text">变成可触的光。</span></span></h1>
          <p class="hero-lede">上传一段钢琴录音，听见音高、节奏与呼吸。Sonora 把它变成会流动的乐谱、能跟弹的卷帘，还有一份可以带走的 MIDI。</p>
          <div class="hero-actions">
            <a class="btn primary" href="${start}">${startLabel}${icon('arrow')}</a>
            <a class="btn ghost" href="assets/sample-sonora.html" target="_blank" rel="noopener">${icon('music')}试听内置示例的谱面</a>
          </div>
          <div class="hero-meta"><span><i></i>24 个音，从原创示例中还原</span><span><i></i>5 小节 · 内置可玩页</span><span><i></i>零外链 · 离线可听</span></div>
          <div class="hero-wheel-note"><span class="hero-wheel-glyph" aria-hidden="true">↕</span><span>把鼠标停在卡片上，滚动滚轮翻到“结果面”。</span></div>
        </div>
        <div class="hero-art" aria-hidden="true">
          <span class="orbit orbit-one"></span><span class="orbit orbit-two"></span>
          <span class="hero-glow"></span>
          <div class="hero-deck">
            <div class="hero-flipper">
              <div class="console console-front"><div class="console-inner">
                <div class="console-top"><span><i></i>LIVE SCORE · SONORA 示例</span><span>PPQ 480</span></div>
                <img src="assets/sample-roll.png" alt="">
                <div class="console-bottom"><span class="eq"><i></i><i></i><i></i><i></i><i></i></span><span>NOW PLAYING</span><span class="console-tail">24 NOTES</span></div>
              </div></div>
              <div class="console console-back" aria-hidden="true"><div class="console-inner console-back-inner">
                <div class="console-top"><span><i></i>RESULT · SIDE B</span><span>READY</span></div>
                <div class="score-back">
                  <span class="back-kicker">SOUND → SCORE</span>
                  <div class="back-title">一束声音，<br><span class="grad-text">三种读法。</span></div>
                  <div class="back-pills"><span>下落卷帘</span><span>五线谱</span><span>简谱</span></div>
                  <div class="back-stats"><div><b>24</b><span>NOTES</span></div><div><b>5</b><span>MEASURES</span></div><div><b>480</b><span>PPQ</span></div></div>
                  <div class="back-export"><span class="eq"><i></i><i></i><i></i><i></i><i></i></span><span>MIDI READY</span><span class="back-arrow">↓</span></div>
                  <span class="back-watermark" aria-hidden="true">SONORA</span>
                </div>
                <div class="console-bottom"><span>PLAYABLE SCORE</span><span>DOWNLOAD MIDI</span><span class="console-tail">LOCAL</span></div>
              </div></div>
            </div>
          </div>
          <div class="float-tag one"><span class="dot-live"></span><span>HEARD</span><b>24 notes</b></div>
          <div class="float-tag two"><span>EXPORTED</span><b>MIDI</b><span>↓</span></div>
        </div>
      </div></section>
      <div class="container"><div class="marquee"><div class="marquee-track" aria-hidden="true">
        ${Array(2).fill('<b>LISTEN</b><em>✦</em><span>UPLOAD</span><em>✦</em><b>TRANSCRIBE</b><em>✦</em><span>PLAY</span><em>✦</em><b>REPEAT</b><em>✦</em>').join('')}
      </div></div></div>
      <section class="section" id="features"><div class="container">
        <div class="section-head reveal"><div><span class="eyebrow">THE SONORA WAY</span><h2>不止是一张谱。<br><span class="grad-text">是一段声音的第二次生命。</span></h2></div><p>从第一颗音符落下，到最后一个键亮起——每个细节都为“看懂自己在弹什么”而做。</p></div>
        <div class="feature-grid">
          <article class="feature-card reveal"><div class="feature-num"><span>01 / LISTEN</span>${icon('wave', 'feature-icon')}</div><h3>先听见，再落笔。</h3><p>保留 Transkun 的原始时长，再按踏板延音。听见的不是被网格切齐的节奏，而是你真正弹下的呼吸。</p></article>
          <article class="feature-card gold reveal d1"><div class="feature-num"><span>02 / TRANSLATE</span>${icon('music', 'feature-icon')}</div><h3>三种视角，一份答案。</h3><p>下落卷帘、五线谱、简谱——在同一套谱码上对齐。白键淡青，黑键深青，跟着光就能找到下一个键。</p></article>
          <article class="feature-card violet reveal d2"><div class="feature-num"><span>03 / TAKE IT WITH YOU</span>${icon('download', 'feature-icon')}</div><h3>谱面，可以带走。</h3><p>浏览、重听、下载 MIDI，还可以继续接到你自己的转谱 API。学习不是一次性播放，而是可以反复回看的作品。</p></article>
        </div>
      </div></section>
      <section class="section"><div class="container">
        <div class="section-head"><div><span class="eyebrow">FROM SOUND TO SCORE</span><h2>四步，把声音变成谱。</h2></div></div>
        <div class="steps">
          <div class="step"><b>01 / 导入</b><strong>放下你的录音</strong><p>MP3、WAV、FLAC、M4A、OGG、Opus…拖进来，或者从文件里选。</p></div>
          <div class="step"><b>02 / 连接</b><strong>选择转谱引擎</strong><p>用本地服务或自己的 API，测试连接后保存模型配置。</p></div>
          <div class="step"><b>03 / 转谱</b><strong>听见，然后记下</strong><p>模型输出音高、起点和时长；踏板让声音保持自然。</p></div>
          <div class="step"><b>04 / 保存</b><strong>放进你的谱库</strong><p>随时打开跟弹页，也能下载标准 MIDI 继续创作。</p></div>
        </div>
      </div></section>
      <div class="container"><section class="cta-band"><h2>把下一首，变成你的下一张谱。</h2><p>从一次上传开始。不用安装插件，也不用先学会读谱。</p><a class="btn primary" href="${start}">${startLabel}${icon('arrow')}</a></section></div>
      <footer class="container site-footer"><div><b>SONORA 声谱</b> · 听见练习的声音</div><div>本地版 · 账号与谱库保存在本机服务 · 仅回环访问</div></footer>
    </div>`;
  }

  function authStory() {
    return `<section class="auth-story" aria-label="品牌宣言">
      ${brand('#/')}
      <div><h1>每一次练习，<br>都值得被<span class="grad-text">听见。</span></h1><p>让一段录音成为一面镜子：看见音高，看见节奏，也看见你正在变好的地方。</p></div>
      <div class="story-quote"><b>SONORA 示例练习 · 原创示例</b>“把声音折成光，落在琴键上。”</div>
    </section>`;
  }

  function authHtml(mode) {
    const isLogin = mode === 'login';
    const title = isLogin ? '欢迎回来。' : '创建你的声谱。';
    const sub = isLogin ? '登录后继续你的谱库、音频草稿与 API 连接。' : '只需要一个名字和一个邮箱，三十秒开始。';
    return `<div class="auth-shell route-in">
      ${authStory()}
      <section class="auth-card" aria-label="${isLogin ? '登录' : '注册'}">
        <div class="auth-top"><a class="btn small ghost" href="#/">← 返回首页</a><span class="tag">LOCAL SERVER</span></div>
        <span class="eyebrow">${isLogin ? 'WELCOME BACK' : 'JOIN THE SOUND'}</span>
        <h2>${title}</h2><p class="auth-sub">${sub}</p>
        <form id="authForm" class="form-stack" data-mode="${mode}" novalidate>
          ${isLogin ? '' : `<div class="field"><label for="authName">名字</label><div class="input-wrap">${icon('user', 'field-icon')}<input id="authName" name="name" type="text" autocomplete="name" placeholder="如何称呼你？" required></div></div>`}
          <div class="field"><label for="authEmail">邮箱</label><div class="input-wrap">${icon('mail', 'field-icon')}<input id="authEmail" name="email" type="email" autocomplete="email" placeholder="you@example.com" required></div></div>
          <div class="field"><label for="authPassword">密码</label><div class="input-wrap">${icon('lock', 'field-icon')}<input id="authPassword" name="password" type="password" autocomplete="${isLogin ? 'current-password' : 'new-password'}" placeholder="${isLogin ? '输入密码' : '至少 8 位'}" required><button class="password-toggle" type="button" data-action="toggle-password" data-target="authPassword" aria-label="显示密码">显示</button></div></div>
          ${isLogin ? '' : `<div class="field"><label for="authConfirm">确认密码</label><div class="input-wrap">${icon('lock', 'field-icon')}<input id="authConfirm" name="confirm" type="password" autocomplete="new-password" placeholder="再输入一次" required></div></div><div class="field"><label class="check"><input type="checkbox" name="agree"> 我了解这是运行在本机的 Sonora 服务账号，请妥善保管密码。</label></div>`}
          <div class="form-error" id="formError" role="alert"></div>
          <button class="btn primary wide" type="submit">${isLogin ? '进入工作台' : '创建账号'} ${icon('arrow')}</button>
        </form>
        <div class="auth-switch">${isLogin ? '还没有账号？<a class="text-link" href="#/register">创建一个</a>' : '已经有账号？<a class="text-link" href="#/login">直接登录</a>'}</div>
        ${isLogin ? `<div class="demo-creds">想先看看？演示账号 <b><code>demo@sonora.app</code></b> / <b><code>demo1234</code></b>。 <button class="demo-fill" type="button" data-action="fill-demo">一键填入</button><br>另一个账号：<code>mira@sonora.app</code> / <code>mira1234</code>。</div>` : ''}
      </section>
    </div>`;
  }

  function showFormError(form, message) {
    const el = $('.form-error', form);
    if (!el) { toast(message, 'error'); return; }
    el.textContent = message;
    el.classList.add('show');
  }

  function storedEngineModes() {
    const c = state.connection;
    return c && Array.isArray(c.modes) ? c.modes.filter(m => m && typeof m.id === 'string') : [];
  }

  function selectedModeIssue(mode = selectedTranscriptionMode()) {
    const probe = storedEngineModes().find(m => m.id === mode);
    if (!probe || probe.ready !== false) return '';
    const missing = Array.isArray(probe.missing) && probe.missing.length ? probe.missing.join('、') : '必要的模型组件';
    return `当前模式缺少组件：${missing}`;
  }

  function connectionSummary() {
    const c = state.connection;
    if (c && c.status === 'connected') {
      const modes = storedEngineModes();
      const readyCount = modes.filter(m => m.ready === true).length;
      const detail = modes.length
        ? `转谱服务在线 · ${readyCount}/${modes.length} 个模式已就绪`
        : `${PROVIDERS[c.provider]?.title || c.provider} · ${c.model || '—'}`;
      return { connected: true, title: '已连接模型', detail, statusClass: '', orbClass: 'status-orb', orbLabel: 'ONLINE' };
    }
    if (c && c.status === 'saved') return { connected: false, title: '配置已保存', detail: '尚未测试连接。前往转谱引擎点一下“重新检测”。', statusClass: 'saved', orbClass: 'status-orb off', orbLabel: 'SAVED' };
    if (c && c.status === 'error') return { connected: false, title: '连接未通过', detail: c.error || '请检查地址与本地服务。', statusClass: 'error', orbClass: 'status-orb off', orbLabel: 'OFFLINE' };
    return { connected: false, title: '尚未连接模型', detail: '连接转谱引擎后，就能把导入的音频交给模型。', statusClass: 'off', orbClass: 'status-orb off', orbLabel: 'OFFLINE' };
  }

  function selectedTranscriptionMode(mode = null) {
    if (mode === 'piano' || mode === 'guitar') return mode;
    return workspaceModeForPath(routeParts().path) || draftWorkspaceMode || 'piano';
  }

  function workspaceModeHeaderHtml(mode) {
    const meta = WORKSPACE_META[mode];
    const hint = mode === 'guitar'
      ? '请尽量找较纯净的吉他曲目：独奏或吉他为主的清唱伴奏最准。吉他能量 ≥97% 时用 SynthTab 直接识别六弦品位并补回重复拨弦；含明显人声/钢琴/鼓等的混音准确率会明显下降，只走 HTDemucs_6s 隔离回退。卷帘上方会直接提示“现在怎么弹”；标准调弦、无变调夹。'
      : '请尽量找较纯净的钢琴曲目：优先纯钢琴独奏录音，没有鼓、人声或其它乐器时准确率会明显更高。保留踏板延音与更细的演奏细节。';
    return `<div class="workspace-mode-lock ${mode}" data-fixed-mode="${mode}">
      <span class="workspace-mode-lock-icon">${icon(meta.icon)}</span>
      <div class="workspace-mode-lock-copy"><span class="eyebrow">${esc(meta.eyebrow)} · 独立工作区</span><strong>${esc(meta.label)}</strong><p class="mode-hint">${hint}</p></div>
      <a class="workspace-hub-back" href="#/app">${icon('arrow', 'icon back-arrow')}工作台入口</a>
    </div>`;
  }

  function projectCard(project, extraClass = '') {
    const tags = [
      `${project.noteCount || 0} 音`, `${project.measureCount || 0} 小节`,
      project.key || 'G major', `♩=${project.bpm || 60}`
    ].map(t => `<span class="tag">${esc(t)}</span>`).join('');
    const clipLabel = project.clip && Number.isFinite(Number(project.clip.startSec)) && Number.isFinite(Number(project.clip.endSec))
      ? ` · 片段 ${formatSeconds(Number(project.clip.startSec), 0)}–${formatSeconds(Number(project.clip.endSec), 0)}` : '';
    return `<article class="project-card${extraClass ? ' ' + extraClass : ''}">
      <div class="project-cover"><span class="tag gold project-cover-label">${esc(project.badge || '已保存')}</span><span class="project-cover-mark">SONORA · SCORE</span></div>
      <div class="project-card-body"><div><h3>${esc(project.title)}</h3><p>${esc(project.artist || (project.sourceType === 'upload' ? '我的录音' : '未知作者'))} · ${esc(formatSeconds(project.durationSec))}${esc(clipLabel)} · ${esc(project.createdAt || '')}</p></div><a class="btn small primary" href="${esc(project.link)}" target="_blank" rel="noopener">${esc(project.linkLabel || '打开跟弹页')} ${icon('outer')}</a></div>
      <div class="project-details">${tags}${project.midi ? `<a class="tag gold" href="${esc(project.midi)}" download="${esc(project.midiFilename || '')}">${icon('download')}${project.sourceType === 'public-score' ? '原始 MIDI' : 'MIDI'}</a>` : ''}${project.sourceUrl ? `<a class="tag" href="${esc(project.sourceUrl)}" target="_blank" rel="noopener noreferrer">${icon('outer')}${esc(project.sourceLabel || '来源与授权')}</a>` : ''}${project.report ? `<button class="btn small report-btn" type="button" data-action="open-report" data-id="${esc(project.id)}" aria-label="查看《${esc(project.title)}》的转谱报告">${icon('fileText')}转谱报告</button>` : ''}${project.sourceType === 'upload' && project.ownerEmail ? `<button class="btn small danger" type="button" data-action="delete-project" data-id="${esc(project.id)}">${icon('trash')}删除</button>` : ''}</div>
    </article>`;
  }

  function openTranscriptionReport(projectId) {
    const project = visibleProjects(currentAccount()).find(p => p.id === projectId);
    const report = project && project.report;
    if (!project || !report) { toast('这份谱没有保存转谱报告（可能是旧版本生成的）。', 'error'); return; }
    const general = report.mode === 'general' || report.mode === 'guitar' || report.experimental === true;
    const guitarMode = report.mode === 'guitar';
    const audio = report.inputAudio && typeof report.inputAudio === 'object' ? report.inputAudio : {};
    const sixStem = guitarMode && Number.isFinite(Number(audio.guitarEnergyShare));
    const rhythm = report.rhythm && typeof report.rhythm === 'object' ? report.rhythm : {};
    const handInfo = report.handAssignment && typeof report.handAssignment === 'object' ? report.handAssignment : null;
    const warnings = Array.isArray(rhythm.warnings) ? rhythm.warnings.filter(w => w && w.title) : [];
    const limitations = Array.isArray(report.limitations) ? report.limitations.filter(Boolean) : [];
    const drumUsed = audio.guitarFocusUsed === true || audio.drumSeparationUsed === true;
    const hasDrumShare = Number.isFinite(Number(audio.drumEnergyShare));
    const hasOtherShare = Number.isFinite(Number(audio.otherEnergyShare));
    const usedFallback = rhythm.usedFallback4 === true;
    const rhythmClass = rhythm.isRegular === true ? 'is-ok' : warnings.length ? 'is-warn' : 'is-muted';
    const rhythmTitle = warnings[0]?.title || (rhythm.isRegular === true ? '拍位规律' : '没有拍位说明');
    const rhythmDetail = warnings.length
      ? warnings.map(w => `<p class="report-warning-detail">${esc(w.detail || '')}</p>`).join('')
      : '<p class="report-ok-line">Beat This! 的拍位标签按固定顺序重复，本次没有触发不规则拍位回退。</p>';
    const stageLabels = {
      copy: '保存音频', preprocess: '预处理', separate: '旧版 HDEMUCS 声部隔离',
      general: 'Basic Pitch 识别', guitar: sixStem ? 'HTDemucs_6s 隔离 + 吉他音高/弦品解码' : '吉他音高 + 弦品解码', transkun: 'Transkun 2 识别',
      notes: '音符与踏板提取', beat: 'Beat This! 节拍', structure: '拍号与小节',
      score: '量化谱面', roll: '构建卷帘', staff: '绘制吉他五线谱', midi: '导出 MIDI', page: '构建跟弹页'
    };
    const stages = report.stageSeconds && typeof report.stageSeconds === 'object'
      ? Object.entries(report.stageSeconds).filter(([, sec]) => Number.isFinite(Number(sec))) : [];
    const stagesHtml = stages.length
      ? `<details class="report-stages"><summary><span>各阶段耗时</span><b>${stages.length} 个阶段</b></summary><ul>${stages.map(([key, sec]) => `<li><span>${esc(stageLabels[key] || key)}</span><b>${esc(formatDurationWords(Number(sec)))}</b></li>`).join('')}</ul></details>`
      : '';
    const energyNames = { drums: '鼓', bass: '贝斯', other: sixStem ? '其它（非吉他/非钢琴）' : guitarMode ? 'other 声部（通常为吉他）' : '其它和声', vocals: '人声', guitar: '吉他（独立轨）', piano: '钢琴' };
    const energyRows = audio.sourceEnergyShare && typeof audio.sourceEnergyShare === 'object'
      ? Object.entries(audio.sourceEnergyShare).filter(([, v]) => Number.isFinite(Number(v))).map(([key, v]) => `<li><span>${esc(energyNames[key] || key)}</span><b>${esc(formatShare(v))}</b></li>`).join('')
      : '';
    const energyHtml = energyRows
      ? `<details class="report-energy"><summary><span>查看 ${sixStem ? 'Demucs HTDemucs_6s 六轨' : 'HDEMUCS'} 声源能量估计</span></summary><ul>${energyRows}</ul><p>以上为模型对源音频的能量估计，不是音准或记谱准确率。</p></details>`
      : '';
    const drumLabel = guitarMode
      ? (sixStem ? (drumUsed ? '已用独立吉他轨 · 已过滤其它轨串音' : '六轨判断吉他 ≥97% · 保留原始音频') : (drumUsed ? '已用 HDEMUCS other 声部聚焦吉他' : '以吉他为主 · 保留原始音频'))
      : general ? (drumUsed ? '已用去鼓混音' : '未去鼓 · 使用原音频') : '不适用（钢琴独奏）';
    const runtime = Number(report.runtimeSeconds);
    const totalSeconds = Number.isFinite(runtime) ? runtime : stages.reduce((sum, [, sec]) => sum + Number(sec), 0);
    const thresholdShare = Number.isFinite(Number(audio.drumSeparationThreshold)) ? formatShare(Number(audio.drumSeparationThreshold)) : '0.5%';
    const actions = [];
    if (project.link) actions.push(`<a class="btn" href="${esc(project.link)}" target="_blank" rel="noopener">打开跟弹页 ${icon('outer')}</a>`);
    actions.push(`<button class="btn ghost" type="button" data-action="close-modal">关闭</button>`);
    openModal(`<div class="modal-head report-head"><div><span class="eyebrow">TRANSCRIPTION REPORT</span><h2 data-modal-autofocus tabindex="-1">转谱报告</h2><p class="report-project-title">${esc(project.title)}</p></div></div>
      <div class="report-summary"><span class="tag ${guitarMode ? 'good' : general ? 'report-tag-experimental' : 'good'}">${guitarMode ? '吉他六线谱 · 弦品对应' : general ? '通用转谱 · 实验模式' : '钢琴独奏'}</span><span class="tag">${esc(report.modeLabel || (guitarMode ? '吉他六线谱' : general ? '多乐器 / 混合音乐（实验）' : '钢琴独奏'))}</span></div>
 ${!guitarMode && handInfo ? `<div class="report-banner"><strong>左右手建议：左手 ${esc(String(handInfo.leftCount || 0))} 音 · 右手 ${esc(String(handInfo.rightCount || 0))} 音。</strong> 这是按音高、同时发声跨度与手位连续性给出的规则估计，不是原演奏者真实手别；跟弹页卷帘的青色为左手、粉色为右手，并可切换单手练习。</div>` : ''}
 ${!guitarMode && report.quantization && (Number(report.quantization.tripletOnsetCount || 0) > 0 || Number(report.quantization.graceCount || 0) > 0) ? `<div class="report-banner"><strong>节奏量化：识别三连音 ${esc(String(report.quantization.tripletOnsetCount || 0))} 音 · 装饰音候选 ${esc(String(report.quantization.graceCount || 0))} 个。</strong> 三连音按三连音网格保留，短倚音以装饰音写入谱面；这是节奏/装饰音建议，不是原谱记号真值，请对照原音。</div>` : ''}
      <div class="report-banner ${general && !guitarMode ? 'is-experimental' : ''}"><strong>${guitarMode ? '吉他六线谱初稿：音高、节奏与弦/品均为本地模型推断，请对照原音频。' : general ? '实验模式：输出的是钢琴缩谱初稿，不包含鼓谱。' : '钢琴独奏自动初稿。'}</strong>${limitations.length ? `<ul class="report-limits">${limitations.map(item => `<li>${esc(item)}</li>`).join('')}</ul>` : ''}</div>
      <section class="report-rhythm ${rhythmClass}">
        <div class="report-rhythm-head"><div><span class="eyebrow">RHYTHM CHECK</span><h3>节奏与拍号</h3></div><span class="report-rhythm-state">${esc(rhythmTitle)}</span></div>
        <p class="report-meter">${esc(rhythm.timeSignature || '—')}${usedFallback ? ' · 近似 4/4 网格' : ''}${rhythm.sourceModel ? ' · ' + esc(rhythm.sourceModel) : ''}</p>
        ${rhythmDetail}
        <p class="report-rhythm-meta">观测拍位 ${esc(String(rhythm.observedBeatCount ?? '—'))} 个 · 系统推断 ${esc(String(rhythm.inferredBeatCount ?? '—'))} 个 · 弱起 ${esc(String(rhythm.pickupBeats ?? 0))} 拍</p>
        ${rhythm.timeSignatureSource ? `<details class="report-tech"><summary><span>查看拍号判断的原始说明</span></summary><p>${esc(rhythm.timeSignatureSource)}</p></details>` : ''}
      </section>
      <div class="report-grid">
        <div class="report-fact"><span>转谱模式</span><b>${esc(report.modeLabel || (guitarMode ? '吉他六线谱' : general ? '多乐器 / 混合音乐（实验）' : '钢琴独奏'))}</b></div>
        <div class="report-fact"><span>引擎</span><b>${esc(report.engine || '—')}</b></div>
        <div class="report-fact report-fact-wide"><span>输入文件</span><b>${esc(report.sourceFilename || project.title || '—')}</b></div>
        <div class="report-fact report-fact-wide"><span>所选音频</span><b>${esc(audio.label || '—')}</b></div>
        <div class="report-fact"><span>${guitarMode ? '是否使用独立吉他轨' : '是否触发去鼓'}</span><b class="${general ? (drumUsed ? 'report-yes' : 'report-no') : ''}">${esc(drumLabel)}</b></div>
        <div class="report-fact"><span>${guitarMode ? (sixStem ? 'HTDemucs_6s 六轨能量' : 'HDEMUCS 声源能量占比') : '鼓能量占比'}</span><b>${guitarMode && sixStem ? `吉他 ${esc(formatShare(audio.guitarEnergyShare))}<small>独奏保护阈值 ${esc(formatShare(Number(audio.isolationPurityThreshold) || 0.97))}</small>` : general ? esc(hasDrumShare ? formatShare(audio.drumEnergyShare) : '—') : '不适用'}${!guitarMode && general && hasDrumShare ? `<small>鼓占比 · 阈值 ${esc(thresholdShare)}</small>` : ''}${guitarMode && !sixStem && hasOtherShare ? `<small>other 声部 ${esc(formatShare(audio.otherEnergyShare))}</small>` : ''}</b></div>
        <div class="report-fact"><span>总耗时</span><b>${esc(formatDurationWords(totalSeconds))}</b></div>
        <div class="report-fact"><span>识别音符 / 小节</span><b>${esc(String(report.noteCount ?? '—'))} 音 · ${esc(String(report.measureCount ?? '—'))} 小节</b></div>
        <div class="report-fact"><span>速度 / 调性</span><b>♩ ${esc(String(report.bpm ?? '—'))} · ${esc(report.key || '—')}</b></div>
        <div class="report-fact"><span>音频时长</span><b>${esc(formatSeconds(Number(report.audioDurationSec)))}</b></div>
      </div>
      ${stagesHtml}${energyHtml}
      <div class="modal-actions report-actions">${actions.join('')}</div>
    `);
  }

  function draftCard(dr) {
    const dm = dr.mode === 'guitar' ? '吉他' : '钢琴';
    return `<article class="project-card" style="background:linear-gradient(135deg,rgba(30,70,78,.65),rgba(17,24,47,.8))">
      <div class="project-cover" style="background:linear-gradient(135deg,#153b3f,#1a2850 60%,#33283b)"><span class="tag project-cover-label">${dm}待转谱草稿</span><span class="project-cover-mark">SONORA · DRAFT</span></div>
      <div class="project-card-body"><div><h3>${esc(dr.name)}</h3><p>${esc(dr.ext)} · ${esc(formatBytes(dr.size))} · ${esc(formatSeconds(dr.durationSec))} · 已保存</p></div><button class="btn small primary" type="button" data-action="resume-draft" data-id="${esc(dr.id)}">继续转谱 ${icon('arrow')}</button></div>
      <div class="project-details"><span class="tag">${dm}草稿</span><span class="tag">独立保存于${dm}工作台</span><button class="btn small danger" type="button" data-action="delete-draft" data-id="${esc(dr.id)}">${icon('trash')}删除</button></div>
    </article>`;
  }

  function jobPanelHtml(job) {
    const account = currentAccount();
    if (job.ownerEmail && account && job.ownerEmail !== account.email) {
      return `<div class="job-view" id="jobView"><div class="job-top"><span class="job-orb pulse">${icon('wave')}</span><div class="job-heading"><span class="eyebrow">TRANSCRIPTION IN PROGRESS</span><h3>这台电脑正在为另一个账号转谱。</h3></div></div><p class="job-note"><span>${icon('info')}</span><span>完成后，谱面会出现在那个账号的谱库。请等待任务结束后再切换回来查看。</span></p></div>`;
    }
    const status = job.status || 'preparing';
    const isError = status === 'error';
    const isCancelled = status === 'cancelled';
    const isStopped = isError || isCancelled;
    const percent = Math.max(0, Math.min(100, Math.round(Number(job.progress) || 0)));
    const statusText = isError ? '未完成' : isCancelled ? '已取消' : status === 'queued' ? '排队中' : status === 'preparing' ? '准备中' : '转谱中';
    const stageLabel = job.stageLabel || (isError ? '转谱失败' : isCancelled ? '已取消' : status === 'queued' ? '已排队，等待转谱槽位' : '正在准备音频');
    const guitarMode = job.transcriptionMode === 'guitar';
    const generalMode = guitarMode || job.transcriptionMode === 'general';
        const steps = [['准备', '上传与解码'], ['听音', guitarMode ? '干净吉他优先 SynthTab · 混音先六轨隔离' : generalMode ? '去鼓 + Basic Pitch' : 'Transkun 识别钢琴'], ['小节', 'Beat This! 节拍与量化'], ['成谱', guitarMode ? '六线谱、吉他五线谱与页面' : '谱面、五线谱与页面']];
    const doneIndex = percent >= 100 ? 4 : percent >= 86 ? 3 : percent >= 62 ? 2 : percent >= 8 ? 1 : 0;
    const stepsHtml = steps.map(([label, note], i) => `<li class="${i < doneIndex ? 'done' : i === doneIndex && !isStopped ? 'active' : ''}" data-step="${i}"><b>${esc(label)}</b><span>${esc(note)}</span></li>`).join('');
    const failure = job.failure && typeof job.failure === 'object' ? job.failure : null;
    const stoppedMessage = isError
      ? (failure?.title || (guitarMode ? '吉他转谱没有完成' : generalMode ? '通用转谱没有完成' : '这次转谱没有完成'))
      : '本次转谱已取消';
    const stoppedDetail = isError ? (job.error || '未知错误，请查看最近转谱日志。') : '音频草稿仍然保留，可以再试一次。';
    const stoppedHint = isError
      ? (failure?.hint || (guitarMode
        ? '先核对转谱引擎页的吉他六线谱模式是否就绪；用一段 15–60 秒、以吉他为主、音量清楚的录音再试。'
        : generalMode ? '先核对转谱引擎页的通用模式是否就绪，再查看最近转谱日志；也可以换一段 15–60 秒、音量更清楚的片段。'
        : '可以先查看最近转谱日志，或换一段更清晰的录音再试。'))
      : '';
    const stopped = isStopped
      ? `<div class="job-error" role="alert">${icon('info')}<div><strong>${esc(stoppedMessage)}</strong><p>${esc(stoppedDetail)}</p>${stoppedHint ? `<p class="job-error-hint"><b>下一步</b>${esc(stoppedHint)}</p>` : ''}</div></div><div class="job-actions"><button class="btn primary" type="button" data-action="retry-transcribe">${icon('switch')}再试一次</button>${isError ? `<button class="btn ghost" type="button" data-action="view-engine-log">${icon('fileText')}查看最近转谱日志</button>` : ''}<button class="btn" type="button" data-action="dismiss-job">收起任务，保留草稿</button></div>`
      : `<div class="job-note"><span>${icon('info')}</span><span>本地桥接一次只跑一个任务；CPU 模式可能要几分钟。去谱库等待也来得及。</span></div>${job.jobId ? `<div class="job-actions job-actions-live"><button class="btn ghost danger" type="button" data-action="cancel-job">取消转谱</button><span class="hint">排队或转谱中都可以取消；正在运行的模型会被中止。</span></div>` : ''}`;
    return `<div class="job-view ${isStopped ? 'is-error' : ''}" id="jobView" data-status="${esc(status)}" aria-busy="${isStopped ? 'false' : 'true'}">
      <div class="job-top"><span class="job-orb ${isStopped ? 'error' : 'pulse'}">${icon(isStopped ? 'info' : 'wave')}</span><div class="job-heading"><span class="eyebrow">TRANSCRIPTION JOB</span><h3>${isStopped ? (isCancelled ? '这次转谱已取消。' : '这次转谱没有完成。') : '正在把「' + esc(job.title || '你的音频') + '」变成谱面。'}</h3></div><span class="tag ${isStopped ? '' : 'good'}">${statusText}</span></div>
      <div class="job-stage" id="jobStageLabel" aria-live="polite" aria-atomic="true">${esc(stageLabel)}</div>
      <div class="job-progress-meta"><span class="mono" id="jobStageCode">${esc(job.stage || 'preparing')}</span><b id="jobPercent">${percent}%</b></div>
      <div class="job-progress-track" role="progressbar" aria-label="转谱进度" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}"><div class="job-progress-fill" id="jobBar" style="width:${percent}%"></div></div>
      <ol class="job-steps" id="jobSteps">${stepsHtml}</ol>
      ${stopped}
      <div class="job-foot">${job.jobId ? `<span class="file-pill">${esc(job.jobId)}</span>` : '<span class="file-pill">准备中</span>'}<span class="file-pill">${guitarMode ? '吉他六线谱' : generalMode ? 'Basic Pitch · 通用' : 'Transkun 2 · 钢琴'}</span><span class="file-pill">${esc(job.model || 'transkun-2+beat-this')}</span>${job.jobId ? '<a class="text-link" href="#/library">去谱库等待 →</a>' : ''}</div>
    </div>`;
  }

  function clipControlHtml(d) {
    if (!Number.isFinite(Number(d.durationSec))) return '';
    const b = clipBounds(d);
    const error = clipError(d);
    const maxStart = Math.max(0, b.source - MIN_CLIP_SECONDS);
    return `<section class="clip-select" id="clipSelect" aria-labelledby="clipSelectTitle">
      <div class="clip-select-head"><div><span class="eyebrow">TRANSCRIPTION RANGE</span><h3 id="clipSelectTitle">选择转谱区间</h3></div><span id="clipDuration" class="clip-duration ${error ? 'is-invalid' : ''}">${esc(error || `已选 ${formatDurationWords(b.duration)}`)}</span></div>
      <div class="clip-slider"><label for="clipStart"><span>起点 <output id="clipStartText" for="clipStart">${esc(formatSeconds(b.start, 1))}</output></span><span class="clip-scale-end">${esc(formatSeconds(b.source, 1))}</span></label><input id="clipStart" type="range" min="0" max="${maxStart.toFixed(2)}" step="0.1" value="${b.start.toFixed(1)}" aria-describedby="clipHint"></div>
      <div class="clip-slider"><label for="clipEnd"><span>终点 <output id="clipEndText" for="clipEnd">${esc(formatSeconds(b.end, 1))}</output></span></label><input id="clipEnd" type="range" min="${Math.min(b.source, MIN_CLIP_SECONDS).toFixed(2)}" max="${b.source.toFixed(2)}" step="0.1" value="${b.end.toFixed(1)}" aria-describedby="clipHint"></div>
      <div class="clip-select-foot"><span>波形亮区就是将要转谱的片段；拖动下方两个滑块调整。</span><button class="btn small ghost" type="button" data-action="clip-reset">${b.source > MAX_CLIP_SECONDS ? '选前 10 分钟' : '恢复整段'}</button></div>
      <p class="hint clip-hint ${error ? 'is-invalid' : ''}" id="clipHint" aria-live="polite">${error ? esc(error) : esc(b.source > MAX_CLIP_SECONDS ? '原音频超过 10 分钟，已先选中前 10 分钟；请按需要移动起点/终点。' : '只会把这个区间送去转谱；区间最长 10 分钟（600 秒）。')}</p>
    </section>`;
  }

  function uploadPanelHtml() {
    const mode = currentWorkspaceMode() || 'piano';
    const job = activeJob(mode);
    if (job && (!job.ownerEmail || job.ownerEmail === currentAccount()?.email || ['preparing', 'queued', 'processing'].includes(job.status))) {
      return jobPanelHtml(job);
    }
    const modeHeader = workspaceModeHeaderHtml(mode);
    if (!draft) {
      return `${modeHeader}<div id="dropzone" class="dropzone" role="button" tabindex="0" aria-label="导入音频：拖放文件，或按回车选择文件">
        <input id="fileInput" type="file" accept="${AUDIO_ACCEPT}" hidden>
        <div class="drop-empty">
          <div class="drop-icon">${icon('upload')}</div>
          <h3>把一段音乐，放进来。</h3>
          <p>拖放音频到这里，或按回车 / 点击按钮选择。</p>
          <button class="btn primary drop-choose" type="button" data-action="choose-file">选择音频 ${icon('arrow')}</button>
      <div class="drop-formats">支持 MP3 · WAV · FLAC · M4A · AAC · OGG · Opus · WMA · AIFF · AMR · WebM。导入后可选不超过 10 分钟（600 秒）的转谱区间；原音频可以更长。单个文件建议不超过 250 MB。</div>
        </div>
      </div>`;
    }
    const durationText = Number.isFinite(draft.durationSec) ? formatSeconds(draft.durationSec) : '无法读取时长';
    const saved = !!(draft.id && state.drafts.some(d => d.id === draft.id));
    const conn = connectionSummary();
    const preview = draft.decodeError
      ? `<div class="notice">浏览器无法解码这个文件来做波形预览。它仍会作为原始音频留给转谱 API；如果服务不支持该格式，请先转为 WAV 或 FLAC。</div>`
      : `<audio id="audioPreview" class="file-audio" controls preload="metadata" src="${esc(draft.url)}"></audio>`;
    return `${modeHeader}<div id="dropzone" class="dropzone has-file" aria-label="已导入的音频">
      <input id="fileInput" type="file" accept="${AUDIO_ACCEPT}" hidden>
      <div class="file-view">
        <div class="file-head"><div class="file-icon">${icon('music')}</div><div class="file-name"><strong>${esc(draft.name)}</strong><small>${esc(draft.ext)} · ${esc(formatBytes(draft.size))} · ${esc(durationText)}${draft.sampleRate ? ' · ' + Math.round(draft.sampleRate / 1000) + ' kHz' : ''}</small></div><button class="file-remove" type="button" data-action="clear-draft" aria-label="移除音频">${icon('close')}</button></div>
        <div class="wave-box"><div class="wave-caption"><span>WAVEFORM PREVIEW</span><span>${draft.decodeError ? 'NO PREVIEW' : 'READY TO TRANSCRIBE'}</span></div><canvas id="waveCanvas" aria-label="音频波形预览"></canvas></div>
        ${preview}
        ${mode === 'piano' ? clipControlHtml(draft) : ''}
        <div class="file-foot"><span class="file-pill">${esc(draft.ext)}</span><span class="file-pill">${esc(formatBytes(draft.size))}</span>${Number.isFinite(draft.durationSec) ? `<span class="file-pill">${esc(formatSeconds(draft.durationSec))}</span>` : ''}${draft.channels ? `<span class="file-pill">${draft.channels === 1 ? '单声道' : '立体声'}</span>` : ''}${draft.id ? '<span class="tag good">草稿已保存</span>' : '<span class="tag">未保存</span>'}</div>
        <div class="field title-field"><label for="jobTitleInput">谱名</label><input id="jobTitleInput" type="text" maxlength="80" value="${esc(draft.title || titleFromName(draft.name))}" placeholder="给这张谱起一个名字" aria-describedby="jobTitleHint"><span class="hint" id="jobTitleHint">最多 80 字；默认取文件名。</span></div>
        <div class="file-cta-row">
          <button class="btn primary" type="button" data-action="start-transcribe" ${mode === 'piano' && clipError(draft) ? 'disabled title="请先修正转谱区间"' : ''}>开始转谱 ${icon('arrow')}</button>
          <button class="btn" type="button" data-action="save-draft" ${saved ? 'disabled' : ''}>${saved ? '草稿已保存' : '保存草稿'}</button>
          <span class="hint">${conn.connected ? '将使用 ' + esc(state.connection.model) : '还没有连接转谱引擎，先前往「转谱引擎」。'}</span>
        </div>
      </div>
    </div>`;
  }

  function recentPlayerHtml(mode = currentWorkspaceMode() || 'piano') {
    const sample = sampleProjectForMode(mode);
    const duration = Number(sample.durationSec) || 11.8;
    const bars = Array.from({ length: 5 }, () => '<i></i>').join('');
    return `<article class="recent-player ${mode === 'guitar' ? 'guitar-sample' : 'piano-sample'}" id="recentPlayer" data-sample-mode="${mode}" data-sample-id="${esc(sample.id)}" aria-labelledby="recentPlayerTitle">
      <span class="recent-player-aura" aria-hidden="true"></span>
      <div class="recent-player-top"><span class="eyebrow">FEATURED SAMPLE · ${mode === 'guitar' ? 'GUITAR TAKE' : 'PIANO TAKE'}</span><span class="recent-player-tag">${icon(mode === 'guitar' ? 'guitar' : 'piano')} ${WORKSPACE_META[mode].tag}</span></div>
      <div class="recent-player-copy"><h3 id="recentPlayerTitle">${esc(sample.title)}</h3><p>${esc(sample.artist || 'Sonora 原创示例')} <i>·</i> ${esc(formatSeconds(duration, 0))} <i>·</i> ${esc(WORKSPACE_META[mode].sampleLabel)}</p></div>
      <div class="recent-player-stage">
        <span class="recent-orbit one" aria-hidden="true"></span>
        <span class="recent-orbit two" aria-hidden="true"></span>
        <span class="recent-eq" aria-hidden="true">${bars}</span>
        <div class="recent-note-fountain" id="recentNoteFountain" aria-hidden="true"></div>
        <button id="recentPlayBtn" class="recent-play-btn" type="button" data-action="toggle-preview" aria-label="播放 ${esc(sample.title)} 试听" aria-pressed="false">${icon('play')}</button>
      </div>
      <div class="recent-player-bottom">
        <span class="recent-player-caption" id="recentPlayCaption">轻点播放，让音符慢慢飞出来</span>
        <div class="recent-player-progress" aria-hidden="true"><span id="recentCurrentTime">00:00</span><span class="recent-progress-track"><i id="recentProgressFill"></i></span><span id="recentDuration">${esc(formatSeconds(duration, 0))}</span></div>
      </div>
      <a class="text-link recent-player-example-link" href="${esc(sample.link)}" target="_blank" rel="noopener">打开示例跟弹页 ${icon('outer')}</a>
      <audio id="recentAudio" src="${esc(sample.audio)}" preload="metadata" hidden></audio>
    </article>`;
  }

  function workspaceHubHtml(account) {
    const hour = new Date().getHours();
    const salutation = hour < 6 ? '夜深了' : hour < 12 ? '早上好' : hour < 18 ? '下午好' : '晚上好';
    const probes = storedEngineModes();
    const cards = ['piano', 'guitar'].map(mode => {
      const meta = WORKSPACE_META[mode];
      if (PORTABLE_PIANO_ONLY && mode === 'guitar') {
        return `<div class="workspace-choice guitar portable-unavailable" data-workspace="guitar" data-portable-unavailable="true" aria-label="吉他转谱：当前离线钢琴便携包不含吉他引擎">
          <span class="workspace-choice-glow" aria-hidden="true"></span>
          <div class="workspace-choice-top"><span class="workspace-choice-number">${meta.number}</span><span class="tag">钢琴便携包</span></div>
          <span class="workspace-choice-icon">${icon(meta.icon)}</span>
          <span class="workspace-choice-eyebrow">PIANO-FIRST OFFLINE</span>
          <h2>${esc(meta.label)}</h2>
          <p>此离线包专注钢琴转谱，未安装吉他引擎。钢琴的全部运行文件与权重已随包，不需要补下载。</p>
          <span class="workspace-choice-note">吉他示例仍可查看；吉他转谱需使用完整版</span>
          <div class="workspace-choice-foot"><span>此版本不提供</span><b>仅钢琴可转谱</b></div>
        </div>`;
      }
      const mine = projectsForMode(account, mode, true).length;
      const drafts = draftsFor(account, mode).length;
      const probe = probes.find(m => m.id === mode);
      const status = !probe ? '待检测引擎' : probe.ready === true ? '引擎已就绪' : '组件待补全';
      return `<a class="workspace-choice ${mode}" href="#${meta.route}" data-workspace="${mode}" aria-label="${esc(meta.label)}：${esc(meta.enter)}">
        <span class="workspace-choice-glow" aria-hidden="true"></span>
        <div class="workspace-choice-top"><span class="workspace-choice-number">${meta.number}</span><span class="tag ${probe && probe.ready === true ? 'good' : ''}">${esc(status)}</span></div>
        <span class="workspace-choice-icon">${icon(meta.icon)}</span>
        <span class="workspace-choice-eyebrow">${esc(meta.eyebrow)}</span>
        <h2>${esc(meta.label)}</h2>
        <p>${esc(meta.description)}</p>
        <span class="workspace-choice-note">${esc(meta.note)}</span>
        <div class="workspace-choice-foot"><span>${mine} 张个人谱 · ${drafts} 份草稿</span><b>${esc(meta.enter)} ${icon('arrow')}</b></div>
      </a>`;
    }).join('');
    return `<div class="app-view route-in workspace-hub"><div class="app-main container">
      <header class="app-header reveal"><div><span class="eyebrow">WORKSPACE HUB · 工作台</span><h1>${salutation}，${esc(account.name)}。</h1><p>${PORTABLE_PIANO_ONLY ? '这是离线钢琴便携包。全部运行环境、钢琴引擎与权重已随包，不需要安装 Python，也不需要再次下载。' : '先选一个转谱板块。钢琴与吉他是两个独立工作区：各自上传、示例、草稿、任务进度与最近谱面，不在同一个工作台里互相切换。'}</p></div><span class="header-note"><span class="dot-live"></span>${PORTABLE_PIANO_ONLY ? '离线钢琴版 · 开箱即用' : '三个板块 · 两个已开放'}</span></header>
      <section class="workspace-hub-grid reveal d1" aria-label="工作台板块">
        ${cards}
        <a class="workspace-choice upcoming" href="#/app/upcoming" data-workspace="upcoming" aria-label="敬请期待：更多转谱模式正在准备中">
          <span class="workspace-choice-glow" aria-hidden="true"></span>
          <div class="workspace-choice-top"><span class="workspace-choice-number">03</span><span class="tag">COMING SOON</span></div>
          <span class="workspace-choice-icon">${icon('hourglass')}</span>
          <span class="workspace-choice-eyebrow">NEXT SOUND</span>
          <h2>敬请期待</h2>
          <p>第三块音乐板块还在调音。现在可以先进入${PORTABLE_PIANO_ONLY ? '独立的钢琴工作台' : '独立的钢琴或吉他工作台'}。</p>
          <span class="workspace-choice-note">更多音乐模式 · 正在准备</span>
          <div class="workspace-choice-foot"><span>暂未开放上传</span><b>看看预告 ${icon('arrow')}</b></div>
        </a>
      </section>
      <p class="workspace-hub-legend reveal d2">${icon('info')}<span><b>${PORTABLE_PIANO_ONLY ? '离线钢琴便携版：' : '独立，不互通：'}</b>${PORTABLE_PIANO_ONLY ? '直接点击“钢琴转谱”开始使用。所有依赖与模型已在包内，不需联网安装、不需补权重；吉他转谱不在本便携包内。' : '钢琴工作台只处理钢琴转谱与自己的草稿/任务；吉他工作台只处理吉他转谱与原声吉他示例。转谱报告也不再提供跨类型“再转一次”。'} </span></p>
    </div></div>`;
  }

  function upcomingHtml() {
    if (PORTABLE_PIANO_ONLY) return `<div class="app-view route-in"><div class="app-main container"><header class="app-header reveal"><div><span class="eyebrow">NEXT MODE · 敬请期待</span><h1>新的声音，<br>还在调音。</h1><p>这是工作台的第三个板块预告。目前这里没有上传入口，也不会创建转谱任务。</p></div><span class="header-note"><span class="dot-live"></span>COMING SOON</span></header><section class="workspace-upcoming panel reveal d1"><span class="workspace-upcoming-icon">${icon('hourglass')}</span><div><span class="eyebrow">SOMETHING ELSE IS COMING</span><h2>敬请期待</h2><p>这个离线钢琴便携包目前只有钢琴转谱工作台。更多音乐模式还在准备中。</p><div class="workspace-upcoming-actions"><a class="btn primary" href="#/app/piano">${icon('piano')}钢琴转谱</a><a class="btn ghost" href="#/app">返回工作台入口</a></div></div></section></div></div>`;
    return `<div class="app-view route-in"><div class="app-main container">
      <header class="app-header reveal"><div><span class="eyebrow">NEXT MODE · 敬请期待</span><h1>新的声音，<br>还在调音。</h1><p>这是工作台的第三个板块预告。目前这里没有上传入口，也不会创建转谱任务。</p></div><span class="header-note"><span class="dot-live"></span>COMING SOON</span></header>
      <section class="workspace-upcoming panel reveal d1"><span class="workspace-upcoming-icon">${icon('hourglass')}</span><div><span class="eyebrow">SOMETHING ELSE IS COMING</span><h2>敬请期待</h2><p>更多音乐模式还在准备中。现在可以先使用两个已经开放、彼此独立的转谱工作台。</p><div class="workspace-upcoming-actions"><a class="btn primary" href="#/app/piano">${icon('piano')}钢琴转谱</a><a class="btn" href="#/app/guitar">${icon('guitar')}吉他转谱</a><a class="btn ghost" href="#/app">返回工作台入口</a></div></div></section>
    </div></div>`;
  }

  function portableGuitarUnavailableHtml() {
    return `<div class="app-main container"><header class="app-header reveal"><div><span class="eyebrow">PIANO-FIRST OFFLINE · 钢琴便携包</span><h1>这个离线包不含吉他转谱。</h1><p>它是专注钢琴的离线便携版：运行环境、钢琴引擎和模型权重都已随包，不需要安装或补下载。需要吉他转谱时请使用完整源码版。</p></div></header><div class="notice reveal d1">返回钢琴工作区即可直接导入音频。吉他示例页仍可打开试听，但不会创建吉他转谱任务。</div><div style="margin-top:18px"><a class="btn primary" href="#/app/piano">去钢琴转谱 ${icon('arrow')}</a> <a class="btn ghost" href="#/app">回到工作台</a></div></div>`;
  }

  function portableEnvironmentHtml(title, body) {
    return `<div class="app-main container"><header class="app-header reveal"><div><span class="eyebrow">OFFLINE PIANO PORTABLE · 随包环境</span><h1>${esc(title)}</h1><p>${esc(body)}</p></div></header><div class="notice reveal d1">这个包已内置 Python、钢琴转谱依赖、Transkun 权重和 Beat This! 权重。无需运行安装器、体检或补下载。请保持启动窗口打开，使用钢琴工作区。</div><div style="margin-top:18px"><a class="btn primary" href="#/app/piano">去钢琴转谱 ${icon('arrow')}</a></div></div>`;
  }

  function dashboardHtml(account, mode = currentWorkspaceMode() || 'piano') {
    const meta = WORKSPACE_META[mode];
    const hour = new Date().getHours();
    const salutation = hour < 6 ? '夜深了' : hour < 12 ? '早上好' : hour < 18 ? '下午好' : '晚上好';
    const conn = connectionSummary();
    // Curated public-domain scores live in the library, but do not inflate
    // this workspace's "my piano/guitar scores" counter.
    const ownProjects = projectsForMode(account, mode).filter(p => p.sourceType !== 'public-score');
    const ownDrafts = draftsFor(account, mode);
    const latestGenerated = projectsForMode(account, mode, true).slice().sort((a, b) => String(b.createdAt || '').localeCompare(String(a.createdAt || '')))[0] || null;
    const recentScore = latestGenerated
      ? projectCard(latestGenerated, 'recent-score-card')
      : `<article class="project-card recent-score-empty"><span class="recent-score-empty-icon">${icon(meta.icon)}</span><span class="eyebrow">YOUR NEXT ${mode === 'guitar' ? 'GUITAR' : 'PIANO'} SCORE</span><h3>还没有${mode === 'guitar' ? '吉他' : '钢琴'}谱子</h3><p>把第一段${mode === 'guitar' ? '吉他' : '钢琴'}音频交给上面的工作区，它就会出现在这里。</p></article>`;
    const job = activeJob(mode);
    const ownJob = job && ['preparing', 'queued', 'processing'].includes(job.status) ? job : null;
    const headerNote = ownJob ? `转谱${ownJob.status === 'queued' ? '排队中' : '进行中'} · ${Math.round(Number(ownJob.progress) || 0)}%` : `账号已登录 · ${ownDrafts.length} 份草稿`;
    return `<div class="app-view route-in workspace-page ${mode}" data-workspace="${mode}"><div class="app-main container">
      <header class="app-header workspace-header reveal"><div><span class="eyebrow">${esc(meta.eyebrow)} · ${esc(meta.label)} · 独立工作区</span><h1>${esc(meta.title)}</h1><p>${salutation}，${esc(account.name)}。这里只处理${mode === 'guitar' ? '吉他' : '钢琴'}；${mode === 'guitar' ? '示例是原声吉他，混音与钢琴内容不混入。' : '示例是大钢琴，吉他内容不会出现在这里。'}</p><div class="workspace-header-links"><a class="btn small ghost" href="#/app">${icon('arrow', 'icon back-arrow')}工作台入口</a><a class="text-link" href="#/library?mode=${mode}">${mode === 'guitar' ? '吉他谱库' : '钢琴谱库'} →</a></div></div><span class="header-note"><span class="dot-live"></span><span id="headerNoteText">${esc(headerNote)}</span></span></header>
      <div class="dashboard-layout">
        <section class="panel upload-panel reveal d1" aria-labelledby="uploadTitle"><div class="panel-head"><h2 id="uploadTitle">${mode === 'guitar' ? '导入吉他音频' : '导入钢琴音频'}</h2><span>STEP 01 / UPLOAD</span></div>${uploadPanelHtml()}</section>
        <aside class="sidebar-stack reveal d2">
          <section class="side-card panel"><div class="kicker"><span>TRANSCRIPTION ENGINE</span><span class="${conn.orbClass}">${conn.orbLabel}</span></div><div class="connector-row"><span class="connector-dot">${icon('link')}</span><div><strong>${esc(conn.title)}</strong><small>${esc(conn.detail)}</small></div></div><p>${conn.connected ? `当前${esc(meta.label)}工作区只读取${mode === 'guitar' ? '吉他' : '钢琴'}引擎的结果，不会自动改投另一种转谱。` : '连接转谱引擎，下一步才能把音频交给模型。支持本地服务或你自己的兼容接口。'}</p><a class="btn ${conn.connected ? '' : 'gold'} wide" href="#/connect?mode=${mode}">${conn.connected ? '查看转谱引擎' : '去配置引擎'} ${icon('arrow')}</a></section>
          <section class="side-card panel"><div class="kicker"><span>${mode === 'guitar' ? 'GUITAR SOUND' : 'PIANO SOUND'}</span><span>${mode === 'guitar' ? '♩ ' + esc(String(latestGenerated?.bpm || 81.08)) : '♩ ' + esc(String(latestGenerated?.bpm || 83.33))}</span></div><h3>只收这一种声音，<br>每一步都独立。</h3><div class="side-stat-row"><div class="mini-stat"><b>${ownProjects.length}</b><span>张${mode === 'guitar' ? '吉他' : '钢琴'}谱</span></div><div class="mini-stat"><b>${ownDrafts.length}</b><span>份草稿</span></div><div class="mini-stat"><b>2</b><span>种导出</span></div></div></section>
        </aside>
      </div>
      <section class="project-section reveal d3"><div class="section-bar"><h2>${mode === 'guitar' ? '吉他示例与最近谱面' : '钢琴示例与最近谱面'}</h2><a class="text-link" href="#/library?mode=${mode}">查看${mode === 'guitar' ? '吉他' : '钢琴'}谱库 →</a></div><div class="project-grid recent-grid">${recentPlayerHtml(mode)}${recentScore}</div></section>
    </div></div>`;
  }

  function libraryHtml(account) {
    const wanted = routeParts().query.get('mode');
    const mode = wanted === 'piano' || wanted === 'guitar' ? wanted : null;
    const draftMatches = d => !mode || (mode === 'guitar' ? d.mode === 'guitar' : d.mode !== 'guitar');
    const drafts = state.drafts.filter(d => d.ownerEmail === account.email && draftMatches(d));
    const projects = visibleProjects(account).filter(p => !mode || projectMode(p) === mode);
    const cards = projects.map(projectCard).join('') + drafts.map(draftCard).join('');
    const modeLabel = mode === 'guitar' ? '吉他谱' : mode === 'piano' ? '钢琴谱' : '谱';
    const sample = sampleProjectForMode(mode || 'piano');
    const importTarget = mode ? '#' + workspaceRoute(mode) : '#/app';
    return `<div class="app-view route-in"><div class="app-main container">
      <header class="app-header reveal"><div><span class="eyebrow">LIBRARY · ${mode === 'guitar' ? '吉他谱库' : mode === 'piano' ? '钢琴谱库' : '谱库'}</span><h1>${mode ? '你的' + modeLabel + '，<br>都收在这里。' : '你的谱，<br>都收在这里。'}</h1><p>${mode ? '这里只显示' + modeLabel + '与对应草稿；另一种转谱的内容不会混进来。' : '已经生成的乐谱和还没转谱的音频草稿。可以用页签只看钢琴或吉他，从工作区进入时会自动筛选。'}</p></div><div class="library-head-actions"><a class="btn primary" href="${importTarget}">${icon('plus')}导入新音频</a><a class="btn ghost" href="${esc(sample.midi)}" download>${icon('download')}下载${mode === 'guitar' ? '吉他' : '示例'} MIDI</a></div></header>
      <nav class="library-mode-tabs reveal" aria-label="按转谱类型查看谱库"><a class="${!mode ? 'active' : ''}" href="#/library" ${!mode ? 'aria-current="page"' : ''}>全部 ${icon('library')}</a><a class="${mode === 'piano' ? 'active' : ''}" href="#/library?mode=piano" ${mode === 'piano' ? 'aria-current="page"' : ''}>${icon('piano')}钢琴谱</a><a class="${mode === 'guitar' ? 'active' : ''}" href="#/library?mode=guitar" ${mode === 'guitar' ? 'aria-current="page"' : ''}>${icon('guitar')}吉他谱</a></nav>
      <div class="library-grid">${cards}${projects.length + drafts.length === 0 ? `<article class="project-card empty"><div><div class="empty-plus">${icon('upload')}</div>还没有${modeLabel}。<br><a class="text-link" href="${importTarget}">去${mode === 'guitar' ? '吉他' : mode === 'piano' ? '钢琴' : ''}工作台导入一段</a></div></article>` : ''}</div>
    </div></div>`;
  }

  function myScoresHtml(account) {
    const scores = generatedProjects(account);
    const cards = scores.map(projectCard).join('');
    const empty = `<section class="my-scores-empty panel reveal d2" aria-labelledby="myScoresEmptyTitle">
      <span class="my-scores-emblem">${icon('music')}</span>
      <span class="eyebrow">YOUR FIRST SCORE</span>
      <h2 id="myScoresEmptyTitle">还没有你生成的谱子。</h2>
      <p>在钢琴或吉他工作台上传一段录音，转谱完成后它会出现在这里。试听样例和尚未转谱的草稿仍留在谱库中。</p>
      <div class="my-scores-empty-actions"><a class="btn primary" href="#/app">${icon('plus')}去做第一张谱 ${icon('arrow')}</a><a class="btn ghost" href="#/library">去谱库看看</a></div>
    </section>`;
    return `<div class="app-view route-in"><div class="app-main container">
      <header class="app-header my-scores-header reveal"><div><span class="eyebrow">MY SCORES · 我的谱子</span><h1>你的谱，<br><span class="grad-text">都亮在这里。</span></h1><p>这里只显示由你的录音生成、已经保存的谱子。试听样例和还没转谱的草稿留在<a class="text-link" href="#/library">谱库</a>里。</p></div>
      <div class="library-head-actions"><a class="btn primary" href="#/app">${icon('plus')}生成新谱</a><a class="btn ghost" href="#/library">全部谱库 ${icon('arrow')}</a></div></header>
      <section class="my-scores-strip reveal d1" aria-label="我的谱子概览">
        <div class="my-scores-count"><span class="eyebrow">COLLECTION</span><strong>${String(scores.length).padStart(2, '0')}</strong><span>张个人谱子</span></div>
        <div class="my-scores-fact"><span>默认视图</span><b>卷帘 · 五线谱 · 简谱</b></div>
        <div class="my-scores-fact"><span>可带走</span><b>单文件页 · MIDI</b></div>
        <span class="my-scores-shine" aria-hidden="true"></span>
      </section>
      ${scores.length ? `<section class="my-scores-shelf reveal d2" aria-labelledby="myScoresListTitle"><div class="section-bar"><h2 id="myScoresListTitle">我的全部谱子</h2><span>${scores.length} 张 · 最新在前</span></div><div class="library-grid my-scores-grid">${cards}</div></section>` : empty}
    </div></div>`;
  }

  function engineCardHtml(modeId) {
    const meta = ENGINE_META[modeId];
    const probe = storedEngineModes().find(m => m.id === modeId);
    const ready = probe && typeof probe.ready === 'boolean' ? probe.ready : null;
    const stateClass = ready === true ? 'is-ok' : ready === false ? 'is-missing' : 'is-unknown';
    const stateText = ready === true ? '已就绪' : ready === false ? '缺少组件' : '待检测';
    const missing = Array.isArray(probe?.missing) ? probe.missing.filter(Boolean) : [];
    const checks = Array.isArray(probe?.requirements) ? probe.requirements : [];
    const passed = checks.filter(r => r && r.ready).length;
    const checkList = checks.length ? `<details class="engine-checks"${ready === false ? ' open' : ''}><summary><span>就绪检查项</span><b>${passed}/${checks.length}</b></summary><ul>${checks.map(r => `<li class="${r.ready ? 'ok' : 'missing'}">${icon(r.ready ? 'check' : 'close')}<span>${esc(r.label)}</span>${r.kind === 'weight' && r.ready ? `<small>${esc(formatBytes(r.bytes))}</small>` : ''}</li>`).join('')}</ul></details>` : '';
    return `<article class="engine-card engine-${modeId} ${ready === true ? 'is-ready' : ready === false ? 'is-missing' : ''}" aria-label="${esc(probe?.name || meta.name)}引擎">
      <div class="engine-card-top"><span class="engine-index">${meta.index}</span><span class="engine-state ${stateClass}"><i aria-hidden="true"></i>${stateText}</span></div>
      <div class="engine-tag-row"><span class="tag ${modeId === 'piano' ? 'good' : ''}">${esc(probe?.badge || meta.badge)}</span><span class="engine-current">独立工作区</span></div>
      <h2>${esc(probe?.name || meta.name)}</h2>
      <p class="engine-name">${esc(probe?.engine || meta.engine)}</p>
      <p class="engine-desc">${esc(probe?.description || meta.description)}</p>
      <p class="engine-best"><span>适合</span>${esc(probe?.bestFor || meta.bestFor)}</p>
      ${ready === false ? `<p class="engine-missing">缺少：${esc(missing.join('、') || '必要的模型组件')}</p>` : ''}
      ${checkList}
    </article>`;
  }

  const AUTO_REPAIR_INFO = {
    beat_this_weights: { label: 'Beat This! 节拍权重', bytes: 81058141 },
    demucs6s_weights: { label: 'HTDemucs_6s 吉他六轨分离权重', bytes: 54885744 },
    synthtab_weights: { label: 'SynthTab 吉他六弦/品位模型权重', bytes: 52567478 }
  };

  function engineRepairNeeds() {
    const auto = [], manual = [], seen = new Set();
    for (const mode of storedEngineModes()) {
      for (const req of (Array.isArray(mode.requirements) ? mode.requirements : [])) {
        if (req.ready) continue;
        if (req.kind === 'weight' && AUTO_REPAIR_INFO[req.id]) {
          if (!seen.has(req.id)) {
            seen.add(req.id);
            auto.push({ id: req.id, label: req.label || AUTO_REPAIR_INFO[req.id].label,
              bytes: Number(req.bytes) || AUTO_REPAIR_INFO[req.id].bytes });
          }
        } else if (!seen.has('manual:' + (req.label || req.id))) {
          seen.add('manual:' + (req.label || req.id));
          manual.push(req.label || req.id || '未知组件');
        }
      }
    }
    return { auto, manual };
  }

  function engineRepairInnerHtml() {
    const needs = engineRepairNeeds();
    const repair = engineRepair || {};
    const examined = storedEngineModes().length > 0;
    const probeReady = examined && !needs.auto.length && !needs.manual.length;
    const running = repair.status === 'running';
    const completed = repair.status === 'completed' && probeReady;
    const failed = repair.status === 'failed' && !probeReady;
    if (!needs.auto.length && !needs.manual.length && !running && !completed && !failed) return '';
    const serverTargets = Array.isArray(repair.targets) ? repair.targets : [];
    const targets = running || completed ? serverTargets : needs.auto;
    const total = Math.max(0, Number(repair.totalBytes) || 0) ||
      (targets.length ? targets.reduce((sum, item) => sum + (Number(item.bytes) || 0), 0) : 0);
    const done = running ? Math.max(0, Math.min(total, Number(repair.completedBytes) || 0)) : total;
    const percent = total > 0 ? Math.min(100, Math.round(done / total * 100)) : 0;
    const title = running ? '正在补全模型权重' : completed ? '模型权重已补全'
      : failed ? '补全没有完成' : '发现缺失的模型权重，可一键补全';
    const stateClass = completed ? 'is-ok' : failed ? 'is-failed' : running ? 'is-running' : 'is-attention';
    let message = '';
    if (running) {
      const current = repair.currentLabel || (targets[0] && targets[0].label) || '模型权重';
      message = `${current} 下载中 · ${formatBytes(done)} / ${formatBytes(total)}（${percent}%）`;
      if (repair.phase === 'preparing') message = '正在准备下载缺失权重…';
      if (repair.phase === 'retrying') message = `网络波动，正在续传 ${current} · ${formatBytes(done)} / ${formatBytes(total)}（${percent}%）`;
    } else if (completed) {
      message = '缺失权重已补全，引擎就绪状态已重新检测。以后可以直接转谱。';
    } else if (failed) {
      message = repair.message || '补全没有完成，请检查网络后重试。';
    } else if (needs.manual.length) {
      message = `还需要安装器处理：${needs.manual.join('、')}。请先关闭 Sonora 服务窗口，再双击项目根目录的 安装Sonora.cmd。`;
    } else if (needs.auto.length) {
      message = '只需要下载缺失的模型权重，不需要重新安装 Python 或改配置。下载完成会自动重新检测。';
    }
    const list = targets.length ? `<ul class="engine-repair-list" aria-label="需要补全的权重">${targets.map(item => `<li><span>${esc(item.label || item.id || '模型权重')}</span><small>${esc(formatBytes(Number(item.bytes) || 0))}</small>${running ? '' : completed ? icon('check') : ''}</li>`).join('')}</ul>` : '';
    const progress = running ? `<div class="engine-repair-progress" role="progressbar" aria-label="模型权重下载进度" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}"><i style="width:${percent}%"></i></div>` : '';
    const actions = [];
    if (running) {
      actions.push(`<button class="btn primary" type="button" disabled aria-busy="true">正在下载 ${percent}%</button><span class="engine-repair-meta">可以离开本页；请保持 Sonora 终端窗口打开。</span>`);
    } else if (!needs.manual.length && (needs.auto.length || failed)) {
      const label = failed ? '重试补全模型权重' : `一键补全 ${needs.auto.length} 项权重`;
      actions.push(`<button class="btn primary" type="button" data-action="engine-repair" ${engineRepairBusy ? 'disabled aria-busy="true"' : ''}>${icon('download')}${label}</button>`);
    }
    if (!running) actions.push(`<a class="btn ghost small" href="#/checkup">查看环境体检 ${icon('arrow')}</a>`);
    if (!needs.auto.length && !needs.manual.length && !running && !completed && !failed) return '';
    return `<div class="engine-repair-inner ${stateClass}">
      <div class="engine-repair-head"><div><span class="eyebrow">MODEL WEIGHT REPAIR</span><h2>${title}</h2><p>${esc(message)}</p></div><span class="engine-repair-icon">${icon(completed ? 'check' : failed ? 'close' : 'download')}</span></div>
      ${list}${progress}<div class="engine-repair-actions">${actions.join('')}</div>
    </div>`;
  }

  function refreshEngineRepairDom() {
    const host = $('#engineRepair');
    if (!host) return;
    const inner = engineRepairInnerHtml();
    host.innerHTML = inner;
    host.hidden = !inner;
    host.dataset.repairStatus = engineRepair ? (engineRepair.status || '') : 'idle';
  }

  function scheduleEngineRepairPoll() {
    if (engineRepairPollTimer) clearTimeout(engineRepairPollTimer);
    engineRepairPollTimer = null;
    if (!engineRepair || engineRepair.status !== 'running') return;
    engineRepairPollTimer = setTimeout(() => loadEngineRepairState(), 800);
  }

  async function refreshEngineAfterRepair() {
    if (!engineRepair || engineRepair.status !== 'completed' || !engineRepairSawRunning) return;
    const key = String(engineRepair.startedAt || engineRepair.finishedAt || 'completed');
    if (engineRepairRefreshKey === key) return;
    const form = $('#connectForm');
    if (!form || connectionBusy) return;
    engineRepairRefreshKey = key;
    engineRepairSawRunning = false;
    await testConnection(form);
  }

  function applyEngineRepairState(repair) {
    engineRepair = repair && typeof repair === 'object' ? repair : null;
    refreshEngineRepairDom();
    if (engineRepair && engineRepair.status === 'running') {
      engineRepairSawRunning = true;
      scheduleEngineRepairPoll();
    }
    else if (engineRepairPollTimer) { clearTimeout(engineRepairPollTimer); engineRepairPollTimer = null; }
    if (engineRepair && engineRepair.status === 'completed' && engineRepairSawRunning)
      refreshEngineAfterRepair().catch(() => {});
  }

  async function loadEngineRepairState() {
    if (routeParts().path !== '/connect' || !currentAccount()) return;
    try {
      const res = await fetch('/api/v1/engine/repair', {
        headers: { Accept: 'application/json' }, credentials: 'include', cache: 'no-store'
      });
      const data = await res.json().catch(() => null);
      if (res.ok && data && data.ok) applyEngineRepairState(data.repair);
      else if (engineRepair && engineRepair.status === 'running') scheduleEngineRepairPoll();
    } catch (err) {
      if (engineRepair && engineRepair.status === 'running') scheduleEngineRepairPoll();
    }
  }

  async function startEngineRepair() {
    if (engineRepairBusy) return;
    engineRepairBusy = true;
    refreshEngineRepairDom();
    try {
      const res = await fetch('/api/v1/engine/repair', {
        method: 'POST', headers: { Accept: 'application/json' }, credentials: 'include'
      });
      const data = await res.json().catch(() => null);
      if (data && data.repair) applyEngineRepairState(data.repair);
      if (!res.ok || !data || !data.ok) {
        toast((data && data.error) || `无法启动补全（HTTP ${res.status}）`, 'error');
      } else if (data.repair && data.repair.status === 'ready') {
        const form = $('#connectForm');
        if (form) await testConnection(form);
      } else if (data.repair && data.repair.status === 'running') {
        toast('已开始补全缺失权重，可在本页查看进度', '');
      }
    } catch (err) {
      toast('无法连接本地服务：' + (err.message || err), 'error');
    } finally {
      engineRepairBusy = false;
      refreshEngineRepairDom();
    }
  }

  function engineInventoryHtml() {
    const c = state.connection;
    const cache = c && c.status === 'connected' && c.engineCache ? c.engineCache : null;
    const items = cache && Array.isArray(cache.items) ? cache.items : [];
    const total = cache && Number.isFinite(Number(cache.totalBytes)) ? Number(cache.totalBytes) : null;
    const found = items.filter(item => item && item.present).length;
    const checkedAt = c?.engineProbe?.checkedAt || c?.lastTestedAt;
    const rows = items.map(item => `<li class="${item.present ? 'ok' : 'missing'}"><span class="cache-dot" aria-hidden="true"></span><span class="cache-name">${esc(item.label)}<small>${esc(item.location || '')}</small></span><b>${item.present ? esc(formatBytes(item.bytes)) : '未缓存'}</b></li>`).join('');
    return `<section class="engine-inventory panel reveal d3" aria-labelledby="engineInventoryTitle">
      <div class="engine-inventory-head"><div><span class="eyebrow">MODEL CACHE &amp; DIAGNOSTICS</span><h2 id="engineInventoryTitle">模型缓存与本地诊断</h2><p>只统计 Sonora 使用的模型权重，不读取曲目内容。最近检测：${checkedAt ? esc(formatDate(checkedAt)) : '尚未进行'}。</p></div>${total === null ? '' : `<div class="engine-cache-total"><span>已检测到的权重</span><strong>${esc(formatBytes(total))}</strong><small>${found}/${items.length} 个文件就绪</small></div>`}</div>
      ${rows ? `<ul class="engine-cache-list">${rows}</ul>` : '<p class="engine-inventory-empty">测试连接后，这里会显示四类模型权重的缓存占用，并判断两种模式是否都已就绪。</p>'}
      <div class="engine-inventory-actions"><button class="btn ghost small" type="button" data-action="view-engine-log">${icon('fileText')}查看最近转谱日志</button><span>仅显示当前账号最近一条有日志的转谱任务</span><a class="text-link" href="API_CONTRACT.md" target="_blank" rel="noopener">接口约定</a></div>
    </section>`;
  }

  function checkupContentHtml() {
    if (checkupError) {
      return `<section class="checkup-error panel" role="alert">
        <span class="checkup-error-glyph">${icon('info')}</span>
        <div><span class="eyebrow">CHECKUP UNAVAILABLE</span><h2>这次体检没有完成</h2><p>${esc(checkupError)}</p>
          <p class="checkup-error-hint">请确认本地 Sonora 服务仍在运行，再点“重新体检”；如果服务版本较旧，请关闭服务后重新运行 <code>安装Sonora.cmd</code>。</p></div>
      </section>`;
    }
    if (!checkupSnapshot) {
      return `<section class="checkup-loading panel" aria-live="polite">
        <span class="checkup-loading-glyph" aria-hidden="true">${icon('refresh')}</span>
        <div><span class="eyebrow">CHECKING LOCALLY</span><strong>正在体检…</strong>
          <p>只读检查 Python 版本、.venv、CPU 依赖、模型缓存与本地服务，不会启动推理。</p></div>
      </section>`;
    }
    const data = checkupSnapshot;
    const summary = data.summary && typeof data.summary === 'object' ? data.summary : {};
    const status = ['ready', 'attention', 'blocked'].includes(summary.status) ? summary.status : 'attention';
    const statusLabel = { ready: '检查通过', attention: '有提醒', blocked: '需要修复' }[status];
    const checks = Array.isArray(data.checks) ? data.checks : [];
    const modes = Array.isArray(data.modes) ? data.modes : [];
    const recommendations = Array.isArray(data.recommendations) ? data.recommendations.filter(Boolean) : [];
    const cache = data.cache && typeof data.cache === 'object' ? data.cache : {};
    const cacheItems = Array.isArray(cache.items) ? cache.items : [];
    const cachedCount = Number.isFinite(Number(cache.cachedCount)) ? Number(cache.cachedCount) : cacheItems.filter(item => item.present).length;
    const cacheCount = Number.isFinite(Number(cache.totalCount)) ? Number(cache.totalCount) : cacheItems.length;
    const env = data.environment && typeof data.environment === 'object' ? data.environment : {};
    const readyModes = Number.isFinite(Number(summary.readyModes)) ? Number(summary.readyModes) : modes.filter(mode => mode.ready).length;
    const totalModes = Number.isFinite(Number(summary.totalModes)) ? Number(summary.totalModes) : modes.length;
    const warnings = Number.isFinite(Number(summary.warnings)) ? Number(summary.warnings) : 0;
    const modeCards = modes.map(mode => {
      const ready = mode.ready === true;
      const requirements = Array.isArray(mode.requirements) ? mode.requirements : [];
      const passed = requirements.filter(req => req.ready === true).length;
      const missingCount = Math.max(0, requirements.length - passed);
      const rows = requirements.map(req => {
        const ok = req.ready === true;
        const fix = !ok && req.fix ? `<em><b>怎么修</b>${esc(req.fix)}</em>` : '';
        const size = ok && req.kind === 'weight' && Number.isFinite(Number(req.bytes))
          ? `<small>${esc(formatBytes(req.bytes))}</small>` : '';
        return `<li class="${ok ? 'is-ok' : 'is-missing'}">${icon(ok ? 'check' : 'close')}<span class="checkup-req-copy"><b>${esc(req.label || req.id || '组件')}</b>${size}${fix}</span><span class="checkup-req-state">${ok ? '就绪' : '缺失'}</span></li>`;
      }).join('');
      const details = requirements.length
        ? `<details class="checkup-requirements"${ready ? '' : ' open'}><summary><span>检查项</span><b>${passed}/${requirements.length}</b></summary><ul>${rows}</ul></details>`
        : '<p class="checkup-empty">服务没有返回这个模式的检查项。</p>';
      return `<article class="checkup-mode checkup-mode-${esc(mode.id || 'mode')} ${ready ? 'is-ok' : 'is-missing'}" data-checkup-mode="${esc(mode.id || '')}">
        <div class="checkup-mode-head"><div><span class="eyebrow">${mode.id === 'piano' ? 'PIANO SOLO' : mode.id === 'guitar' ? 'GUITAR TAB' : 'TRANSCRIPTION MODE'}</span><h3>${esc(mode.name || mode.id || '转谱模式')}</h3></div>
          <span class="checkup-mode-state">${ready ? '已就绪' : '缺 ' + missingCount + ' 项'}</span></div>
        <p class="checkup-mode-engine">${esc(mode.engine || '')}</p>
        ${details}
      </article>`;
    }).join('');
    const baseChecks = checks.map(check => {
      const st = check.status === 'ok' ? 'ok' : check.status === 'error' ? 'error' : 'warn';
      const stateWord = st === 'ok' ? '通过' : st === 'warn' ? '提醒' : '需修复';
      return `<article class="checkup-check is-${st}" data-check-id="${esc(check.id || '')}">
        <span class="checkup-check-glyph">${icon(st === 'ok' ? 'check' : st === 'warn' ? 'info' : 'close')}</span>
        <div class="checkup-check-body"><div class="checkup-check-top"><span class="checkup-check-label">${esc(check.label || '')}</span><span class="checkup-check-state">${stateWord}</span></div>
          <strong>${esc(check.summary || '')}</strong><p>${esc(check.detail || '')}</p>
          ${check.fix ? `<p class="checkup-fix"><b>怎么修</b>${esc(check.fix)}</p>` : ''}</div>
      </article>`;
    }).join('');
    const cacheRows = cacheItems.map(item => `<li class="${item.present ? 'ok' : 'missing'}"><span class="cache-dot" aria-hidden="true"></span><span class="cache-name">${esc(item.label || item.id || '权重')}<small>${esc(item.location || '')}</small></span><b>${item.present ? esc(formatBytes(item.bytes)) : '未缓存'}</b></li>`).join('');
    const envBits = [env.platform, env.machine, env.cpuCount ? env.cpuCount + ' 核 CPU' : '', env.pythonVersion ? 'Python ' + env.pythonVersion : ''].filter(Boolean).join(' · ');
    return `<div class="checkup-result" data-checkup-status="${esc(status)}">
      <section class="checkup-summary is-${status}" aria-labelledby="checkupSummaryTitle">
        <span class="checkup-summary-glyph">${icon(status === 'ready' ? 'check' : status === 'blocked' ? 'close' : 'info')}</span>
        <div class="checkup-summary-copy"><span class="eyebrow">HEALTH REPORT · ${esc(statusLabel)}</span><h2 id="checkupSummaryTitle">${esc(summary.title || '体检结果')}</h2><p>${esc(summary.detail || '')}</p></div>
        <div class="checkup-summary-metrics">
          <div><strong>${readyModes}<small>/${totalModes}</small></strong><span>模式就绪</span></div>
          <div><strong>${cachedCount}<small>/${cacheCount}</small></strong><span>权重缓存</span></div>
          <div><strong>${warnings}</strong><span>条提醒</span></div>
        </div>
      </section>
      ${recommendations.length ? `<section class="checkup-next panel" aria-labelledby="checkupNextTitle"><div class="checkup-next-head"><span class="eyebrow">WHAT TO DO NEXT</span><h2 id="checkupNextTitle">${status === 'ready' ? '现在可以开始' : '按下面做，再重新体检'}</h2></div><ol class="checkup-next-list">${recommendations.map(item => `<li>${esc(item)}</li>`).join('')}</ol></section>` : ''}
      <section class="checkup-section" aria-labelledby="checkupBaseTitle"><div class="section-bar"><h2 id="checkupBaseTitle">基础环境</h2><span>${esc(envBits || '仅显示检查结果')}</span></div><div class="checkup-check-grid">${baseChecks || '<p class="checkup-empty">没有返回基础检查项。</p>'}</div></section>
      <section class="checkup-section" aria-labelledby="checkupModesTitle"><div class="section-bar"><h2 id="checkupModesTitle">转谱模式与缺失项</h2><span>按模式列出全部要求 · 缺失项附“怎么修”</span></div><div class="checkup-mode-grid">${modeCards || '<p class="checkup-empty">没有返回转谱模式。</p>'}</div></section>
      <section class="checkup-cache panel" aria-labelledby="checkupCacheTitle"><div class="checkup-cache-head"><div><span class="eyebrow">MODEL CACHE</span><h2 id="checkupCacheTitle">模型缓存</h2><p>${esc(cache.label || '本地模型权重缓存')} · 只读清点，不下载权重。缺失的自动权重会在首次转谱时下载。</p></div><strong>${esc(formatBytes(cache.totalBytes))}</strong></div>${cacheRows ? `<ul class="engine-cache-list">${cacheRows}</ul>` : '<p class="checkup-empty">服务没有返回模型缓存清单。</p>'}</section>
      <div class="checkup-actions"><button class="btn primary" type="button" data-action="refresh-checkup">${icon('refresh')}重新体检</button><a class="btn" href="#/app">回工作台 ${icon('arrow')}</a><a class="btn ghost" href="#/connect">转谱引擎</a></div>
    </div>`;
  }

  function checkupHtml() {
    return `<div class="app-view route-in"><div class="app-main container">
      <header class="app-header checkup-header reveal"><div><span class="eyebrow">ENVIRONMENT CHECKUP · 环境体检</span><h1>先体检，<br>再开弹。</h1><p>用中文说明当前环境缺什么、应该怎么修。只读检查 Python、依赖、模型缓存和本地端口，不会启动推理，也不会自动下载模型。</p></div><div class="checkup-head-actions"><button class="btn primary" type="button" data-action="refresh-checkup">${icon('shield')}重新体检</button><a class="btn ghost" href="#/connect">转谱引擎 ${icon('arrow')}</a></div></header>
      <div id="checkupContent" aria-live="polite">${checkupContentHtml()}</div>
      <p class="checkup-footnote">一键修复：先关闭正在运行的 Sonora 服务窗口，再双击项目根目录的 <code>安装Sonora.cmd</code>。它会检查 Python 3.12、创建或修复 <code>.venv</code>、安装 CPU 依赖并检测模型缓存与端口，完成后自动启动并打开本页。</p>
    </div></div>`;
  }

  async function runCheckup() {
    if (checkupLoading) return;
    checkupLoading = true;
    checkupError = '';
    const button = $('[data-action="refresh-checkup"]');
    if (button) { button.disabled = true; button.setAttribute('aria-busy', 'true'); }
    const mount = $('#checkupContent');
    if (mount && !checkupSnapshot) mount.innerHTML = checkupContentHtml();
    try {
      const response = await fetch('/api/v1/checkup', { headers: { Accept: 'application/json' }, credentials: 'include', cache: 'no-store' });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data || data.ok !== true) {
        throw new Error(data?.error || (response.status === 404 ? '本地服务没有环境体检接口，可能是旧版本；请关闭后运行 安装Sonora.cmd。' : `服务返回 HTTP ${response.status}`));
      }
      checkupSnapshot = data;
    } catch (err) {
      checkupSnapshot = null;
      checkupError = err && err.message ? err.message : '无法读取体检结果。';
    }
    checkupLoading = false;
    if (button) { button.disabled = false; button.removeAttribute('aria-busy'); }
    if (document.body.dataset.route === '/checkup') {
      const currentMount = $('#checkupContent');
      if (currentMount) currentMount.innerHTML = checkupContentHtml();
      const again = $('[data-action="refresh-checkup"]');
      if (again) { again.disabled = false; again.removeAttribute('aria-busy'); }
    }
  }

  function connectHtml() {
    const c = state.connection || {};
    const provider = c.provider || 'local-bridge';
    const def = PROVIDERS[provider] || PROVIDERS['local-bridge'];
    const base = c.baseUrl ?? def.baseUrl;
    const model = c.model ?? def.model;
    const apiKey = sessionStorage.getItem(API_KEY) || '';
    const status = connectionSummary();
    const repairInner = engineRepairInnerHtml();
    const radios = Object.entries(PROVIDERS).map(([key, p]) => `<label class="provider-option ${key === provider ? 'selected' : ''}"><input type="radio" name="connProvider" value="${key}" ${key === provider ? 'checked' : ''}><span><strong>${esc(p.title)} <span class="tag ${key === 'local-bridge' ? 'good' : ''}">${esc(p.badge)}</span></strong><small>${esc(p.desc)}</small></span></label>`).join('');
    return `<div class="app-view route-in"><div class="app-main container">
      <header class="app-header reveal"><div><span class="eyebrow">ENGINE ROOM · 转谱引擎</span><h1>两位引擎，<br>各擅其长。</h1><p>这里只检查引擎就绪状态与本地连接。钢琴转谱、吉他转谱是两个独立工作区，回到工作台入口选择要进入的那一个；它们各自上传、各自保存草稿和任务。</p></div><span class="header-note"><span class="dot-live"></span>双引擎就绪状态</span></header>
      <section class="engine-section" aria-label="转谱引擎就绪状态">
        <div class="engine-grid-head"><div><span class="eyebrow">CHECK THE ENGINE</span><h2>引擎就绪状态</h2></div><span>点下方“测试连接”读取；检测不会启动推理</span></div>
        <div class="engine-grid">${engineCardHtml('piano')}${engineCardHtml('guitar')}</div>
      </section>
      <section id="engineRepair" class="engine-repair" aria-live="polite" ${repairInner ? '' : 'hidden'}>${repairInner}</section>
      <div class="connect-layout">
        <section class="panel connect-intro reveal d1"><span class="tag ${provider === 'local-bridge' ? 'good' : ''}">${def.badge}</span><h2 style="margin-top:16px">连接步骤</h2><p>先把模型服务跑起来，再让 Sonora 找到它。</p><div class="provider-stack" role="radiogroup" aria-label="转谱服务类型">${radios}</div>
          <ol class="guide-list"><li>首次使用请双击项目根目录的 <code>安装Sonora.cmd</code>：检查 Python 3.12、创建 <code>.venv</code>、安装 CPU 依赖、检测模型缓存和端口，并自动启动。之后用 <code>StartSonora.cmd</code> 启动即可。</li><li>在右侧填写服务地址（默认 <code>http://127.0.0.1:8765</code>）、访问密钥（如需要）和模型 ID。</li><li>点击“测试连接”。成功后，回到工作台导入音频并点击“开始转谱”，等待真实进度并保存进谱库。</li></ol>
          <div class="notice">本地服务默认地址：<code>http://127.0.0.1:8765</code><br>健康检查：<code>GET /api/v1/health</code> · 作业创建：<code>POST /api/v1/jobs</code><br><a class="text-link" href="#/checkup">不确定缺少什么？去做一次环境体检 →</a> · <a class="text-link" href="API_CONTRACT.md" target="_blank" rel="noopener">查看接口约定</a></div>
        </section>
        <section class="panel connect-form-panel reveal d2"><span class="eyebrow">CONNECTION</span><h2 style="margin-top:10px">连接配置</h2><p>填写服务信息并测试。密钥只放在当前标签页会话，不会写进账号或 localStorage。</p>
          <form id="connectForm" class="form-stack" novalidate>
            <div class="form-row"><div class="field"><label for="connBase">Base URL</label><div class="input-wrap">${icon('link', 'field-icon')}<input id="connBase" name="baseUrl" type="url" spincheck="false" placeholder="http://127.0.0.1:8765" value="${esc(base)}" required></div></div><div class="field"><label for="connKey">API 密钥 <span class="muted" style="font-weight:400">（可选）</span></label><div class="input-wrap">${icon('key', 'field-icon')}<input id="connKey" name="apiKey" type="password" autocomplete="off" placeholder="本地服务可留空" value="${esc(apiKey)}"></div></div></div>
            <div class="field" style="margin-top:15px"><label for="connModel">服务模型 ID</label><div class="input-wrap">${icon('spark', 'field-icon')}<input id="connModel" name="model" type="text" list="modelOptions" value="${esc(model)}" placeholder="transkun-2+beat-this"><datalist id="modelOptions"><option value="transkun-2+beat-this">Sonora 本地桥接（钢琴 + 吉他独立工作区）</option></datalist></div><span class="hint">这是连接 ID，不是转谱类型：钢琴与吉他在各自工作台独立提交，由服务按各自引擎处理。</span></div>
            <div class="form-actions"><button class="btn primary" type="submit">${state.connection?.status === 'connected' ? `重新检测 ${icon('refresh')}` : `测试连接 ${icon('link')}`}</button><button class="btn" type="button" data-action="save-connection">保存配置</button><span class="result" id="connResult" role="status"></span>${state.connection?.status === 'connected' ? `<button class="btn ghost danger" type="button" data-action="disconnect">断开</button>` : ''}</div>
          </form>
          <div class="connect-status ${status.connected ? '' : 'off'}"><span class="status-glyph">${icon(status.connected ? 'check' : 'link')}</span><div><strong>${esc(status.title)}${status.connected ? ' · ' + esc(state.connection.model || '') : ''}</strong><p>${esc(status.detail)}${state.connection?.lastTestedAt ? ' · ' + esc(formatDate(state.connection.lastTestedAt)) : ''}</p></div></div>
          <div class="notice">本地桥接只监听 127.0.0.1，使用本机 CPU、一次跑一个任务。测试连接会发真实的 <code>GET /api/v1/health</code>，读取两种模式各自的关键依赖与权重状态；未启动服务时会明确报错，不会伪造在线状态。</div>
        </section>
      </div>
      ${engineInventoryHtml()}
    </div></div>`;
  }

  function notFoundHtml() {
    return `<div class="app-main container"><span class="eyebrow">404 / LOST NOTE</span><h1 style="font-size:58px;margin:22px 0">这一页没有谱。</h1><p class="muted">链接可能写错了。回到首页，或者去工作台导入一段新的声音。</p><div style="display:flex;gap:10px;margin-top:24px"><a class="btn primary" href="#/">回到首页 ${icon('arrow')}</a><a class="btn ghost" href="#/app">打开工作台</a></div></div>`;
  }

  function renderRoute() {
    if (!appBooted) return;
    closeAccountMenu();
    if ($('#modalRoot').innerHTML) closeModal();
    const { path } = routeParts();
    const account = currentAccount();
    const isProtected = path === '/app' || path.startsWith('/app/') || ['/library', '/my-scores', '/connect'].includes(path);
    if (isProtected && !account) {
      pendingNext = path;
      sessionStorage.setItem(NEXT_KEY, path);
      location.hash = '#/login';
      return;
    }
    if (account && (path === '/login' || path === '/register')) {
      location.hash = '#/app';
      return;
    }
    const routeMode = workspaceModeForPath(path);
    if (routeMode) {
      switchDraftWorkspace(routeMode);
      state.activeJob = activeJobForMode(routeMode);
    } else {
      state.activeJob = null;
    }
    // Persist the per-route view alias too, so a job in the other workspace
    // is never left behind as the "activeJob" of this one after navigation.
    saveState();
    renderNav(path);
    const view = $('#view');
    const previousPreview = $('#recentAudio');
    if (previousPreview) previousPreview.pause();
    stopRecentNoteRain();
    let html;
    let title = 'Sonora 声谱 · 让练习有迹可循';
    if (path === '/') html = landingHtml();
    else if (path === '/login') { html = authHtml('login'); title = '登录 · Sonora 声谱'; }
    else if (path === '/register') { html = authHtml('register'); title = '创建账号 · Sonora 声谱'; }
    else if (path === '/app') { html = workspaceHubHtml(account); title = '工作台入口 · Sonora 声谱'; }
    else if (path === '/app/upcoming') { html = upcomingHtml(); title = '敬请期待 · Sonora 声谱'; }
    else if (path === '/app/guitar' && PORTABLE_PIANO_ONLY) { html = portableGuitarUnavailableHtml(); title = '吉他转谱不含在此便携包 · Sonora 声谱'; }
    else if (path === '/connect' && PORTABLE_PIANO_ONLY) { html = portableEnvironmentHtml('钢琴便携包已内置引擎。', '不需要体检、连接或下载模型；直接去钢琴工作区上传音频即可。'); title = '离线便携环境 · Sonora 声谱'; }
    else if (path === '/checkup' && PORTABLE_PIANO_ONLY) { html = portableEnvironmentHtml('离线环境已随包准备好。', '运行环境与钢琴模型均已包含，无需安装或一键补全。'); title = '离线便携环境 · Sonora 声谱'; }
    else if (routeMode) { html = dashboardHtml(account, routeMode); title = `${WORKSPACE_META[routeMode].label} · Sonora 声谱`; }
    else if (path === '/library') { html = libraryHtml(account); title = '谱库 · Sonora 声谱'; }
    else if (path === '/my-scores') { html = myScoresHtml(account); title = '我的谱子 · Sonora 声谱'; }
    else if (path === '/connect') { html = connectHtml(); title = '转谱引擎 · Sonora 声谱'; }
    else if (path === '/checkup') { checkupSnapshot = null; checkupError = ''; html = checkupHtml(); title = '环境体检 · Sonora 声谱'; }
    else html = notFoundHtml();
    view.innerHTML = html;
    document.title = title;
    document.body.dataset.route = path;
    document.body.dataset.workspace = routeMode || '';
    window.scrollTo(0, 0);
    if (routeMode) initDashboard();
    if (path === '/checkup' && !PORTABLE_PIANO_ONLY) runCheckup();
    if (path === '/connect' && !PORTABLE_PIANO_ONLY) loadEngineRepairState();
    if (account) for (const [jobMode, job] of allActiveJobs()) {
      if (job.jobId && ['queued', 'processing'].includes(job.status)) startJobPolling(job.jobId, jobMode);
    }
    if (path === '/login' || path === '/register') {
      const prefill = sessionStorage.getItem('sonora.prefillEmail') || '';
      if (prefill) {
        const email = $('#authEmail'); if (email) email.value = prefill;
        sessionStorage.removeItem('sonora.prefillEmail');
        setTimeout(() => { const pwd = $('#authPassword'); (pwd || email || $('#authName'))?.focus({ preventScroll: true }); }, 80);
      } else {
        setTimeout(() => { const first = $('#authName') || $('#authEmail'); if (first) first.focus({ preventScroll: true }); }, 80);
      }
    }
  }

  /* ---------- authentication ---------- */
  async function handleAuthSubmit(form) {
    if (form.dataset.busy === '1') return;
    const mode = form.dataset.mode;
    const data = new FormData(form);
    const email = String(data.get('email') || '').trim().toLowerCase();
    const password = String(data.get('password') || '');
    const name = String(data.get('name') || '').trim();
    const err = $('.form-error', form);
    if (err) err.classList.remove('show');
    const submit = form.querySelector('button[type=submit]');
    const oldText = submit.innerHTML;
    try {
      if (mode === 'login') {
        if (!email || !password) throw new Error('请填写邮箱和密码。');
        form.dataset.busy = '1'; submit.disabled = true; submit.textContent = '正在登录…';
        const result = await authRequest('/api/auth/login', { method: 'POST', body: { email, password } });
        setSessionUser(result.user); saveState();
        toast('欢迎回来，' + result.user.name);
        go(takeNext());
        syncScoresFromServer().catch(() => {});
      } else {
        if (name.length < 2) throw new Error('名字至少需要 2 个字符。');
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new Error('邮箱格式看起来不太对。');
        if (password.length < 8) throw new Error('密码至少需要 8 位。');
        if (password !== String(data.get('confirm') || '')) throw new Error('两次输入的密码不一致。');
        if (!data.get('agree')) throw new Error('请先勾选账号说明。');
        form.dataset.busy = '1'; submit.disabled = true; submit.textContent = '正在创建…';
        const result = await authRequest('/api/auth/register', { method: 'POST', body: { name, email, password } });
        setSessionUser(result.user); saveState();
        toast('账号已创建，欢迎你，' + name);
        go(takeNext());
        syncScoresFromServer().catch(() => {});
      }
    } catch (error) {
      showFormError(form, error.message || String(error));
    } finally {
      form.dataset.busy = '0'; submit.disabled = false; submit.innerHTML = oldText;
    }
  }

  function openProfileModal() {
    const a = currentAccount(); if (!a) return;
    closeAccountMenu();
    const conn = connectionSummary();
    openModal(`<div class="modal-head"><div><span class="eyebrow">PROFILE</span><h2>个人信息</h2></div></div>
      <div class="profile-hero">${avatar(a, 'large')}<div><h3>${esc(a.name)}</h3><p>${esc(a.email)}</p><span class="tag" style="margin-top:8px">本地服务账号</span></div></div>
      <div class="profile-fields"><div class="profile-field"><span>账号类型</span><b>Sonora 本地服务 · SQLite</b></div><div class="profile-field"><span>当前套餐</span><b>${esc(a.plan || '探索者')}</b></div><div class="profile-field"><span>加入时间</span><b>${esc(formatDate(a.createdAt))}</b></div><div class="profile-field"><span>已保存内容</span><b>${visibleProjects(a).length} 张谱 · ${state.drafts.filter(d => d.ownerEmail === a.email).length} 份草稿</b></div><div class="profile-field" style="grid-column:1/-1"><span>转谱引擎</span><b>${esc(conn.title)}${conn.connected ? ' · ' + esc(state.connection.model || '') : ''}</b></div></div>
      <p class="modal-copy" style="margin-top:17px">账号资料与已完成谱库由本机 Sonora 服务保存；密码只保存 PBKDF2-SHA256 摘要，浏览器保存 HttpOnly 会话 Cookie。头像由姓名自动生成。</p>
      <div class="modal-actions"><a class="btn ghost" href="#/connect">转谱引擎</a><button class="btn" type="button" data-action="open-switch">切换账号</button><button class="btn ghost danger" type="button" data-action="logout">退出登录</button></div>`);
  }

  function hasActiveJob() {
    return allActiveJobs().some(([, job]) => ['preparing', 'queued', 'processing'].includes(job.status));
  }

  function openSwitchModal() {
    if (!currentAccount()) return;
    closeAccountMenu();
    const list = state.accounts.map(a => {
      if (a.email === state.sessionEmail) {
        return `<div class="account-choice current">${avatar(a)}<span><strong>${esc(a.name)}</strong><small>${esc(a.email)} · ${esc(a.plan || '探索者')}</small></span><span class="tag good">当前账号</span></div>`;
      }
      return `<button class="account-choice" type="button" data-action="switch-account" data-email="${esc(a.email)}">${avatar(a)}<span><strong>${esc(a.name)}</strong><small>${esc(a.email)} · ${esc(a.plan || '探索者')}</small></span><span class="tag">切换 →</span></button>`;
    }).join('');
    openModal(`<div class="modal-head"><div><span class="eyebrow">SWITCH ACCOUNT</span><h2>切换账号</h2></div></div>
      <p class="modal-copy">切换账号会先安全退出当前会话，再到登录页输入另一个账号的密码；不会无密码直接登录。列表只显示曾在这台浏览器登录过的账号。</p>
      <div class="account-list">${list}</div>
      <div class="modal-actions"><button class="btn" type="button" data-action="logout-to-login">＋ 登录其他账号</button><button class="btn ghost" type="button" data-action="close-modal">先不切换</button></div>`, true);
  }

  async function endServerSession(destination = '/', message = '已退出登录', prefillEmail = '') {
    if (hasActiveJob()) {
      toast('转谱任务还在进行。请先等待完成或取消，再切换账号或退出。', 'error');
      return false;
    }
    const hadSession = !!state.sessionEmail;
    if (prefillEmail) sessionStorage.setItem('sonora.prefillEmail', prefillEmail);
    try {
      if (hadSession) await authRequest('/api/auth/logout', { method: 'POST' });
    } catch (err) {
      console.warn('logout request failed', err);
    }
    discardDraftMemory();
    clearSessionUser();
    saveState(); closeModal(); closeAccountMenu();
    if (message) toast(message);
    go(destination);
    return true;
  }

  async function switchAccount(email) {
    const a = state.accounts.find(x => x.email === email); if (!a) return;
    if (a.email === state.sessionEmail) { closeModal(); return; }
    await endServerSession('/login', '已退出当前账号，请输入 ' + a.email + ' 的密码继续', a.email);
  }

  function logout() { endServerSession('/', '已退出登录'); }

  function dedupeProjects(items) {
    const seen = new Set();
    const out = [];
    for (const item of items) {
      if (!item || !item.id || seen.has(item.id)) continue;
      seen.add(item.id); out.push(item);
    }
    return out;
  }
  async function syncScoresFromServer(options = {}) {
    const account = currentAccount();
    if (!account) return false;
    try {
      const data = await authRequest('/api/scores');
      let serverScores = Array.isArray(data.scores) ? data.scores : [];
      const serverIds = new Set(serverScores.map(s => s.id));
      const localOwned = state.projects.filter(p => p.ownerEmail === account.email && p.sourceType !== 'sample');
      for (const project of localOwned.filter(p => !serverIds.has(p.id))) {
        try {
          const saved = await authRequest('/api/scores', { method: 'POST', body: project });
          serverScores = dedupeProjects([saved.score, ...serverScores]);
        } catch (err) { console.warn('legacy project upload failed', err); }
      }
      const allServerIds = new Set(serverScores.map(s => s.id));
      const leftovers = localOwned.filter(p => !allServerIds.has(p.id));
      const others = state.projects.filter(p => p.ownerEmail && p.ownerEmail !== account.email && p.sourceType !== 'sample');
      state.projects = dedupeProjects([...BUILTIN_PROJECTS, ...serverScores, ...leftovers, ...others]);
      saveState();
      if (routeParts().path.startsWith('/app') || ['/library', '/my-scores'].includes(routeParts().path)) renderRoute();
      return true;
    } catch (err) {
      if (!options.silent) toast('谱库同步失败：' + apiErrorMessage(err), 'error');
      return false;
    }
  }
  async function syncProjectToServer(project) {
    try {
      const data = await authRequest('/api/scores', { method: 'POST', body: project });
      const index = state.projects.findIndex(p => p.id === project.id);
      if (index >= 0 && data.score) { state.projects[index] = data.score; saveState(); }
      return true;
    } catch (err) {
      const index = state.projects.findIndex(p => p.id === project.id);
      if (index >= 0) { state.projects[index].syncPending = true; saveState(); }
      return false;
    }
  }
  function openDeleteProjectModal(id) {
    const project = visibleProjects(currentAccount()).find(p => p.id === id);
    if (!project) return;
    openModal(`<div class="modal-head"><div><span class="eyebrow">REMOVE SCORE</span><h2>从谱库删除？</h2></div></div>
      <p class="modal-copy">「${esc(project.title)}」会从你的账号谱库移除；磁盘上的生成文件和草稿不会被删除。</p>
      <div class="modal-actions"><button class="btn ghost danger" type="button" data-action="confirm-delete-project" data-id="${esc(id)}">确认删除</button><button class="btn" type="button" data-action="close-modal">保留</button></div>`, true);
  }
  async function deleteProject(id) {
    const project = state.projects.find(p => p.id === id);
    if (!project) return;
    closeModal();
    try {
      try {
        await authRequest('/api/scores/' + encodeURIComponent(id), { method: 'DELETE' });
      } catch (err) {
        if (err.status !== 404) throw err;
      }
      state.projects = state.projects.filter(p => p.id !== id);
      saveState(); renderRoute();
      toast('已从谱库删除 · ' + project.title);
    } catch (err) {
      toast('删除失败：' + apiErrorMessage(err), 'error');
    }
  }

  /* ---------- audio draft + waveform ---------- */
  function computePeaks(buffer, bars = 144) {
    const out = [];
    const data = buffer.getChannelData(0);
    const step = Math.max(1, Math.floor(data.length / bars));
    for (let b = 0; b < bars; b++) {
      let peak = 0;
      const start = b * step, end = Math.min(data.length, start + step);
      for (let i = start; i < end; i += Math.max(1, Math.floor(step / 48))) peak = Math.max(peak, Math.abs(data[i]));
      out.push(peak);
    }
    return out;
  }
  function encodeWavBlob(buffer) {
    const channels = Math.min(2, buffer.numberOfChannels || 1);
    const frames = buffer.length;
    const sampleRate = buffer.sampleRate;
    const dataSize = frames * channels * 2;
    const bytes = new ArrayBuffer(44 + dataSize);
    const view = new DataView(bytes);
    const writeText = (offset, text) => { for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i)); };
    writeText(0, 'RIFF'); view.setUint32(4, 36 + dataSize, true); writeText(8, 'WAVE');
    writeText(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true);
    view.setUint16(22, channels, true); view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * channels * 2, true); view.setUint16(32, channels * 2, true);
    view.setUint16(34, 16, true); writeText(36, 'data'); view.setUint32(40, dataSize, true);
    const channelData = [];
    for (let c = 0; c < channels; c++) channelData.push(buffer.getChannelData(c));
    let offset = 44;
    for (let i = 0; i < frames; i++) {
      for (let c = 0; c < channels; c++) {
        let sample = channelData[c][i];
        sample = Math.max(-1, Math.min(1, Number.isFinite(sample) ? sample : 0));
        view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7FFF, true);
        offset += 2;
      }
    }
    return new Blob([bytes], { type: 'audio/wav' });
  }
  async function analyzeAudio(file) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return { durationSec: null, sampleRate: null, channels: null, peaks: null, wavBlob: null, decodeError: '浏览器不支持 AudioContext' };
    const ctx = new AC();
    try {
      const bytes = await file.arrayBuffer();
      const buffer = await ctx.decodeAudioData(bytes);
      return { durationSec: buffer.duration, sampleRate: buffer.sampleRate, channels: buffer.numberOfChannels, peaks: computePeaks(buffer), wavBlob: encodeWavBlob(buffer), decodeError: null };
    } catch (err) {
      return { durationSec: null, sampleRate: null, channels: null, peaks: null, wavBlob: null, decodeError: '浏览器无法解码预览' };
    } finally { try { await ctx.close(); } catch (err) { /* ignore */ } }
  }
  async function handleFile(file) {
    if (!file) return;
    const targetMode = currentWorkspaceMode() || 'piano';
    if (PORTABLE_PIANO_ONLY && targetMode === 'guitar') { toast('这个离线便携包只含钢琴转谱，不含吉他引擎。', 'error'); return; }
    const ext = (file.name.split('.').pop() || '').toLowerCase();
    const isAudio = (file.type || '').startsWith('audio/') || AUDIO_EXTENSIONS.includes(ext);
    if (!isAudio) { toast('请选择音频文件（MP3 / WAV / FLAC / M4A…）。', 'error'); return; }
    if (file.size > 250 * 1024 * 1024) { toast('文件超过 250 MB。请先截取一段更短的音频。', 'error'); return; }
    toast('正在读取音频与波形…');
    const info = await analyzeAudio(file);
    const previous = targetMode === 'guitar' ? draftCache.guitar : draftCache.piano;
    if (previous && previous.url) URL.revokeObjectURL(previous.url);
    const nextDraft = { file, name: file.name, title: titleFromName(file.name), size: file.size, ext: (ext || 'AUDIO').toUpperCase(), url: URL.createObjectURL(file), ownerEmail: currentAccount()?.email || null, mode: targetMode, ...info };
    nextDraft.clipStart = 0;
    nextDraft.clipEnd = Math.min(Math.max(0, Number(info.durationSec) || 0), MAX_CLIP_SECONDS);
    draftCache[targetMode] = nextDraft;
    if (currentWorkspaceMode() === targetMode) draft = nextDraft;
    sessionStorage.removeItem('sonora.draftCleared');
    renderRoute();
  }
  function drawWaveform(canvas, peaks, clip = null) {
    if (!canvas) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.max(280, canvas.clientWidth), h = Math.max(70, canvas.clientHeight || 104);
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    if (!peaks || !peaks.length) {
      ctx.strokeStyle = 'rgba(124,154,191,.22)'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(0, h / 2); ctx.lineTo(w, h / 2); ctx.stroke();
      return;
    }
    const gap = 2, barW = Math.max(1.2, (w - gap * (peaks.length - 1)) / peaks.length);
    const grad = ctx.createLinearGradient(0, 0, w, 0);
    grad.addColorStop(0, '#3b9f96'); grad.addColorStop(.52, '#63ead3'); grad.addColorStop(.85, '#ffd166'); grad.addColorStop(1, '#ffad70');
    ctx.fillStyle = grad;
    for (let i = 0; i < peaks.length; i++) {
      const v = Math.max(.025, Math.min(1, peaks[i]));
      const bh = Math.max(2, v * (h - 10));
      const x = i * (barW + gap);
      ctx.globalAlpha = .55 + .4 * v;
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, (h - bh) / 2, barW, bh, Math.min(barW / 2, 2));
      else ctx.rect(x, (h - bh) / 2, barW, bh);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    if (clip && clip.source > 0) {
      const x0 = Math.max(0, Math.min(w, w * clip.start / clip.source));
      const x1 = Math.max(x0, Math.min(w, w * clip.end / clip.source));
      ctx.fillStyle = 'rgba(5,11,22,.70)';
      ctx.fillRect(0, 0, x0, h); ctx.fillRect(x1, 0, w - x1, h);
      ctx.fillStyle = 'rgba(255,209,102,.08)';
      ctx.fillRect(x0, 0, Math.max(0, x1 - x0), h);
      ctx.strokeStyle = '#ffd166'; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(x0, 0); ctx.lineTo(x0, h); ctx.moveTo(x1, 0); ctx.lineTo(x1, h); ctx.stroke();
      ctx.fillStyle = '#ffd166';
      for (const x of [x0, x1]) {
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(Math.max(0, Math.min(w - 5, x - 2.5)), h / 2 - 17, 5, 34, 2.5);
        else ctx.rect(Math.max(0, Math.min(w - 5, x - 2.5)), h / 2 - 17, 5, 34);
        ctx.fill();
      }
    }
  }

  function updateClipUi(d) {
    if (!d) return;
    const b = clipBounds(d);
    const error = clipError(d);
    const start = $('#clipStart'), end = $('#clipEnd');
    if (start) { start.max = Math.max(0, b.source - MIN_CLIP_SECONDS).toFixed(2); start.value = b.start.toFixed(1); }
    if (end) { end.min = Math.min(b.source, MIN_CLIP_SECONDS).toFixed(2); end.value = b.end.toFixed(1); }
    const st = $('#clipStartText'), et = $('#clipEndText');
    if (st) st.textContent = formatSeconds(b.start, 1);
    if (et) et.textContent = formatSeconds(b.end, 1);
    const dur = $('#clipDuration');
    if (dur) { dur.textContent = error || `已选 ${formatDurationWords(b.duration)}`; dur.classList.toggle('is-invalid', !!error); }
    const hint = $('#clipHint');
    if (hint) {
      hint.textContent = error || (b.source > MAX_CLIP_SECONDS ? '原音频超过 10 分钟，已先选中前 10 分钟；请按需要移动起点/终点。' : '只会把这个区间送去转谱；区间最长 10 分钟（600 秒）。');
      hint.classList.toggle('is-invalid', !!error);
    }
    const btn = $('[data-action="start-transcribe"]');
    if (btn) { btn.disabled = !!error; btn.title = error || ''; }
    drawWaveform($('#waveCanvas'), d.peaks, b);
  }

  const RECENT_NOTE_GLYPHS = ['♪', '♫', '♩', '♬', '♭', '♯', '𝄞'];
  const RECENT_NOTE_TONES = ['#ffe2a0', '#7ff3df', '#b9a5ff', '#ffa9cb', '#8dcbff'];

  function stopRecentNoteRain() {
    if (recentNoteRainTimer) { clearInterval(recentNoteRainTimer); recentNoteRainTimer = null; }
  }

  function addRecentNotes(count = 1) {
    const layer = $('#recentNoteFountain');
    if (!layer || (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches)) return;
    for (let i = 0; i < count; i += 1) {
      const note = document.createElement('span');
      note.className = 'flying-note';
      note.setAttribute('aria-hidden', 'true');
      note.textContent = RECENT_NOTE_GLYPHS[Math.floor(Math.random() * RECENT_NOTE_GLYPHS.length)];
      // The notes drift upward in a wide, slow fountain from the play button.
      const theta = -Math.PI * (0.11 + Math.random() * 0.78);
      const radius = 132 + Math.random() * 210;
      const duration = 3.6 + Math.random() * 3.1;
      const delay = Math.random() * 0.8;
      note.style.setProperty('--dx', (Math.cos(theta) * radius * 1.18).toFixed(1) + 'px');
      note.style.setProperty('--dy', (Math.sin(theta) * radius).toFixed(1) + 'px');
      note.style.setProperty('--rot', (-35 + Math.random() * 70).toFixed(0) + 'deg');
      note.style.setProperty('--scale', (0.85 + Math.random() * 0.55).toFixed(2));
      note.style.setProperty('--size', (17 + Math.random() * 25).toFixed(0) + 'px');
      note.style.setProperty('--dur', duration.toFixed(2) + 's');
      note.style.setProperty('--delay', delay.toFixed(2) + 's');
      note.style.setProperty('--tone', RECENT_NOTE_TONES[Math.floor(Math.random() * RECENT_NOTE_TONES.length)]);
      note.addEventListener('animationend', () => note.remove(), { once: true });
      layer.appendChild(note);
    }
  }

  function startRecentNoteRain() {
    stopRecentNoteRain();
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    recentNoteRainTimer = setInterval(() => {
      const audio = $('#recentAudio');
      if (!audio || audio.paused || !$('#recentNoteFountain')) { stopRecentNoteRain(); return; }
      addRecentNotes(3);
    }, 1450);
  }

  function updateRecentPreviewProgress(audio) {
    if (!audio || audio !== $('#recentAudio')) return;
    const previewMode = audio.closest('#recentPlayer')?.dataset.sampleMode || currentWorkspaceMode() || 'piano';
    const previewSample = sampleProjectForMode(previewMode);
    const duration = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : (Number(previewSample.durationSec) || 11.8);
    const current = Math.min(duration, Number.isFinite(audio.currentTime) ? audio.currentTime : 0);
    const clock = $('#recentCurrentTime'), total = $('#recentDuration'), fill = $('#recentProgressFill');
    if (clock) clock.textContent = formatSeconds(current, 0);
    if (total) total.textContent = formatSeconds(duration, 0);
    if (fill) fill.style.width = (current / duration * 100).toFixed(2) + '%';
  }

  function setRecentPreviewUi(playing, audio = null) {
    const player = $('#recentPlayer'), button = $('#recentPlayBtn');
    if (!player || !button) return;
    const previewSample = sampleProjectForMode(player.dataset.sampleMode || currentWorkspaceMode() || 'piano');
    player.classList.toggle('is-playing', !!playing);
    button.innerHTML = icon(playing ? 'pause' : 'play');
    button.setAttribute('aria-pressed', playing ? 'true' : 'false');
    button.setAttribute('aria-label', playing ? '暂停 ' + previewSample.title + ' 试听' : '播放 ' + previewSample.title + ' 试听');
    const caption = $('#recentPlayCaption');
    if (caption) caption.textContent = playing ? '正在演奏 · 再点一下暂停'
      : (audio && audio.currentTime > 0.05 ? '从刚才停下的地方继续' : '轻点播放，让音符慢慢飞出来');
  }

  function initRecentPreview() {
    const audio = $('#recentAudio');
    if (!audio) return;
    audio.addEventListener('play', () => {
      setRecentPreviewUi(true, audio);
      addRecentNotes(22);
      startRecentNoteRain();
    });
    audio.addEventListener('pause', () => {
      setRecentPreviewUi(false, audio);
      stopRecentNoteRain();
    });
    audio.addEventListener('ended', () => {
      audio.currentTime = 0;
      setRecentPreviewUi(false, audio);
      stopRecentNoteRain();
      updateRecentPreviewProgress(audio);
    });
    audio.addEventListener('timeupdate', () => updateRecentPreviewProgress(audio));
    audio.addEventListener('loadedmetadata', () => updateRecentPreviewProgress(audio));
    audio.addEventListener('error', () => {
      if (!audio.isConnected) return;
      const player = $('#recentPlayer'), button = $('#recentPlayBtn'), caption = $('#recentPlayCaption');
      const previewSample = sampleProjectForMode(player?.dataset.sampleMode || currentWorkspaceMode() || 'piano');
      if (player) player.classList.add('is-audio-missing');
      if (button) {
        button.disabled = true;
        button.setAttribute('aria-disabled', 'true');
        button.setAttribute('aria-label', '示例音频未加载，可重新解压发布包的 ' + previewSample.audio);
      }
      if (caption) caption.textContent = '示例音频未加载 · 请确认 ' + previewSample.audio + ' 在发布包内';
    });
    updateRecentPreviewProgress(audio);
  }

  async function toggleRecentPreview() {
    const audio = $('#recentAudio');
    if (!audio) return;
    if (audio.error) return;
    if (audio.paused) {
      try { await audio.play(); }
      catch (err) { toast('试听音频暂时无法播放，请检查浏览器音频权限。', 'error'); }
    } else {
      audio.pause();
    }
  }

  function initDashboard() {
    initRecentPreview();
    if (draft) {
      const canvas = $('#waveCanvas');
      requestAnimationFrame(() => drawWaveform(canvas, draft.peaks, currentWorkspaceMode() === 'piano' ? clipBounds(draft) : null));
    }
    const zone = $('#dropzone');
    if (!zone) return;
    if (!draft) {
      zone.addEventListener('click', e => { if (!e.target.closest('button')) { const inp = $('#fileInput'); if (inp) inp.click(); } });
      zone.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target === zone) { e.preventDefault(); const inp = $('#fileInput'); if (inp) inp.click(); } });
    }
    let dragDepth = 0;
    zone.addEventListener('dragenter', e => { e.preventDefault(); dragDepth++; zone.classList.add('dragging'); });
    zone.addEventListener('dragover', e => { e.preventDefault(); if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'; });
    zone.addEventListener('dragleave', e => { if (--dragDepth <= 0) { dragDepth = 0; zone.classList.remove('dragging'); } });
    zone.addEventListener('drop', e => { e.preventDefault(); dragDepth = 0; zone.classList.remove('dragging'); const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]; if (file) handleFile(file); });
  }

  function openDb() {
    if (!('indexedDB' in window)) return Promise.reject(new Error('IndexedDB 不可用'));
    if (dbPromise) return dbPromise;
    dbPromise = new Promise((resolve, reject) => {
      const req = indexedDB.open('sonora-audio', 1);
      req.onupgradeneeded = () => { if (!req.result.objectStoreNames.contains('drafts')) req.result.createObjectStore('drafts', { keyPath: 'id' }); };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error || new Error('IndexedDB 打开失败'));
    });
    return dbPromise;
  }
  async function idbPut(record) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('drafts', 'readwrite');
      tx.objectStore('drafts').put(record);
      tx.oncomplete = () => resolve(); tx.onerror = () => reject(tx.error || new Error('草稿保存失败'));
    });
  }
  async function idbGet(id) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('drafts', 'readonly');
      const req = tx.objectStore('drafts').get(id);
      req.onsuccess = () => resolve(req.result || null); req.onerror = () => reject(req.error || new Error('草稿读取失败'));
    });
  }
  async function idbDelete(id) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('drafts', 'readwrite'); tx.objectStore('drafts').delete(id);
      tx.oncomplete = () => resolve(); tx.onerror = () => reject(tx.error || new Error('草稿删除失败'));
    });
  }
  async function saveCurrentDraft(silent = false) {
    if (!draft) return false;
    const account = currentAccount(); if (!account) return false;
    const draftMode = draft.mode || currentWorkspaceMode() || draftWorkspaceMode || 'piano';
    try {
      const id = draft.id || ('draft-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 6));
      const rec = {
        id, ownerEmail: account.email, mode: draftMode, name: draft.name, title: draft.title || titleFromName(draft.name), size: draft.size, ext: draft.ext,
        durationSec: draft.durationSec, sampleRate: draft.sampleRate, channels: draft.channels,
        clipStart: clipBounds(draft).start, clipEnd: clipBounds(draft).end,
        peaks: draft.peaks || null, decodeError: draft.decodeError || null,
        createdAt: new Date().toISOString(), blob: draft.file
      };
      await idbPut(rec);
      const meta = { id, ownerEmail: account.email, mode: draftMode, name: draft.name, title: rec.title, size: draft.size, ext: draft.ext,
        durationSec: draft.durationSec, sampleRate: draft.sampleRate, channels: draft.channels,
        clipStart: rec.clipStart, clipEnd: rec.clipEnd,
        createdAt: rec.createdAt };
      state.drafts = [meta, ...state.drafts.filter(d => d.id !== id)]; saveState();
      draft.id = id; draft.saved = true;
      if (!silent) { toast('已保存到草稿，可在谱库继续'); renderRoute(); }
      return true;
    } catch (err) { if (!silent) toast('保存草稿失败：' + err.message, 'error'); return false; }
  }
  async function resumeDraft(id) {
    try {
      const rec = await idbGet(id);
      if (!rec || !rec.blob) { toast('找不到这份草稿的音频文件，请重新导入。', 'error'); return; }
      if (rec.ownerEmail && rec.ownerEmail !== currentAccount()?.email) { toast('这不是当前账号的草稿。', 'error'); return; }
      const draftMode = rec.mode === 'guitar' ? 'guitar' : 'piano';
      const old = draftMode === 'guitar' ? draftCache.guitar : draftCache.piano;
      if (old && old.url) URL.revokeObjectURL(old.url);
      if (draftWorkspaceMode && draftWorkspaceMode !== draftMode) draftCache[draftWorkspaceMode] = draft;
      const restored = { id: rec.id, file: rec.blob, ownerEmail: rec.ownerEmail, mode: draftMode, name: rec.name, title: rec.title || titleFromName(rec.name), size: rec.size, ext: rec.ext,
        url: URL.createObjectURL(rec.blob), durationSec: rec.durationSec, sampleRate: rec.sampleRate,
        channels: rec.channels, peaks: rec.peaks || null, wavBlob: null, decodeError: rec.decodeError || null,
        clipStart: Number.isFinite(Number(rec.clipStart)) ? Number(rec.clipStart) : 0,
        clipEnd: Number.isFinite(Number(rec.clipEnd)) ? Number(rec.clipEnd) : Math.min(Number(rec.durationSec) || 0, MAX_CLIP_SECONDS) };
      draftCache[draftMode] = restored; draft = restored; draftWorkspaceMode = draftMode;
      toast('已载入草稿：' + rec.name);
      const target = workspaceRoute(draftMode);
      if (routeParts().path === target) renderRoute(); else go(target);
    } catch (err) { toast('读取草稿失败：' + err.message, 'error'); }
  }
  async function deleteDraft(id) {
    try {
      await idbDelete(id);
      state.drafts = state.drafts.filter(d => d.id !== id); saveState();
      if (draft && draft.id === id) { if (draft.url) URL.revokeObjectURL(draft.url); draft = null; }
      toast('草稿已删除'); renderRoute();
    } catch (err) { toast('删除草稿失败：' + err.message, 'error'); }
  }

  /* ---------- API connection ---------- */
  function normaliseServiceModes(body) {
    const raw = body && Array.isArray(body.transcriptionModes) ? body.transcriptionModes : [];
    const seen = new Set();
    return raw.filter(mode => mode && typeof mode.id === 'string' && !seen.has(mode.id) && seen.add(mode.id)).map(mode => {
      const meta = ENGINE_META[mode.id] || {};
      const requirements = Array.isArray(mode.requirements) ? mode.requirements.filter(r => r && typeof r === 'object').map(r => ({
        kind: String(r.kind || ''), id: String(r.id || ''), label: String(r.label || r.id || ''),
        ready: r.ready === true, bytes: Number.isFinite(Number(r.bytes)) ? Number(r.bytes) : 0
      })).filter(r => r.label).slice(0, 30) : [];
      return {
        id: mode.id, name: String(mode.name || meta.name || mode.id),
        engine: String(mode.engine || meta.engine || ''), badge: String(mode.badge || meta.badge || ''),
        bestFor: String(mode.bestFor || meta.bestFor || ''), description: String(mode.description || meta.description || ''),
        ready: typeof mode.ready === 'boolean' ? mode.ready : null,
        missing: Array.isArray(mode.missing) ? mode.missing.map(String).filter(Boolean).slice(0, 20) : [],
        requirements
      };
    }).slice(0, 12);
  }

  function normaliseEngineCache(cache) {
    if (!cache || typeof cache !== 'object') return null;
    const rawItems = Array.isArray(cache.items) ? cache.items : [];
    const items = rawItems.filter(item => item && typeof item === 'object').map(item => ({
      id: String(item.id || ''), label: String(item.label || item.id || ''),
      location: String(item.location || ''), present: item.present === true,
      bytes: Number.isFinite(Number(item.bytes)) ? Number(item.bytes) : 0
    })).filter(item => item.label).slice(0, 20);
    const totalBytes = Number.isFinite(Number(cache.totalBytes)) ? Number(cache.totalBytes) : items.reduce((sum, item) => sum + (item.present ? item.bytes : 0), 0);
    return { label: String(cache.label || '本地模型权重缓存'), totalBytes, items };
  }

  function readConnectForm(form) {
    const data = new FormData(form);
    return {
      provider: String(data.get('connProvider') || 'local-bridge'),
      baseUrl: String(data.get('baseUrl') || '').trim().replace(/\/+$/, ''),
      apiKey: String(data.get('apiKey') || ''),
      model: String(data.get('model') || '').trim()
    };
  }
  function validateConnectionInput(c) {
    let url;
    try { url = new URL(c.baseUrl); } catch (err) { throw new Error('Base URL 格式不正确，例如 http://127.0.0.1:8765。'); }
    if (!['http:', 'https:'].includes(url.protocol)) throw new Error('Base URL 只支持 http:// 或 https://。');
    if (!c.model) throw new Error('请填写模型 ID。');
    return url.toString().replace(/\/+$/, '');
  }
  async function testConnection(form) {
    if (connectionBusy) return;
    const result = $('#connResult');
    const c = readConnectForm(form);
    let base;
    try { base = validateConnectionInput(c); } catch (err) { result.className = 'result err'; result.textContent = err.message; return; }
    connectionBusy = true;
    result.className = 'result'; result.textContent = '正在握手…';
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 6500);
    try {
      const headers = { Accept: 'application/json' };
      if (c.apiKey) headers.Authorization = 'Bearer ' + c.apiKey;
      const res = await fetch(base + '/api/v1/health', { method: 'GET', headers, credentials: 'include', signal: ctrl.signal });
      let body = null;
      try { body = await res.json(); } catch (err) { /* non-json response */ }
      if (!res.ok) throw new Error(`服务返回 HTTP ${res.status}`);
      if (!body || body.ok !== true) throw new Error('健康检查未返回 ok=true');
      const serviceModels = Array.isArray(body.models) ? body.models : [];
      const ids = serviceModels.map(m => typeof m === 'string' ? m : m.id).filter(Boolean);
      if (ids.length && !ids.includes(c.model)) throw new Error('服务未提供这个模型：' + c.model);
      const serviceModes = normaliseServiceModes(body);
      const hasModeInfo = serviceModes.some(mode => typeof mode.ready === 'boolean');
      const readyCount = serviceModes.filter(mode => mode.ready === true).length;
      const modeMessage = !serviceModes.length
        ? '连接成功 · 服务未报告分模式就绪状态'
        : !hasModeInfo ? '已连接 · 服务未报告分模式就绪状态'
          : `${readyCount}/${serviceModes.length} 个模式已就绪${readyCount === serviceModes.length ? ' · 可以开始转谱' : readyCount ? ' · 其余模式缺少组件' : ' · 请查看缺少的组件'}`;
      const probeAt = body.engineProbe && typeof body.engineProbe.checkedAt === 'string' ? body.engineProbe.checkedAt : null;
      const hasProbe = Boolean(probeAt || (body.engineProbe && typeof body.engineProbe.method === 'string'));
      state.connection = { provider: c.provider, baseUrl: base, model: c.model, status: 'connected',
        lastTestedAt: new Date().toISOString(), serviceName: body.serviceName || body.name || '', availableModels: ids,
        version: body.version || '', modes: serviceModes, engineReady: body.engineReady === true,
        engineCache: normaliseEngineCache(body.engineCache),
        engineProbe: hasProbe ? { checkedAt: probeAt, method: body.engineProbe?.method || '' } : null };
      sessionStorage.setItem(API_KEY, c.apiKey); saveState();
      toast(modeMessage.startsWith('连接成功') ? modeMessage : '连接成功 · ' + modeMessage);
      renderRoute();
      const afterSuccess = $('#connResult');
      if (afterSuccess) {
        afterSuccess.className = 'result ' + (hasModeInfo && readyCount < serviceModes.length ? 'err' : 'ok');
        afterSuccess.textContent = modeMessage;
      }
    } catch (err) {
      const msg = err.name === 'AbortError' ? '连接超时（6.5 秒）。本地服务启动了吗？' : (err.message || '连接失败');
      state.connection = { provider: c.provider, baseUrl: base, model: c.model, status: 'error', error: msg,
        lastTestedAt: new Date().toISOString(), modes: [], engineCache: null, engineProbe: null };
      sessionStorage.setItem(API_KEY, c.apiKey); saveState(); renderRoute();
      const after = $('#connResult'); if (after) { after.className = 'result err'; after.textContent = msg; }
    } finally { clearTimeout(timer); connectionBusy = false; }
  }

  async function connectPortableRuntime() {
    // The offline piano package ships its own runtime/weights and has no
    // engine page to visit.  Establish the same-origin local connection
    // automatically so "import -> start transcription" is the entire flow.
    const base = location.origin;
    const model = 'transkun-2+beat-this';
    try {
      const res = await fetch(base + '/api/v1/health', {
        method: 'GET', headers: { Accept: 'application/json' }, credentials: 'include'
      });
      const body = await res.json();
      if (!res.ok || !body || body.ok !== true) throw new Error('离线服务未就绪');
      state.connection = {
        provider: 'local-bridge', baseUrl: base, model, status: 'connected',
        lastTestedAt: new Date().toISOString(), serviceName: body.serviceName || '',
        availableModels: [model], version: body.version || '',
        modes: normaliseServiceModes(body), engineReady: body.engineReady === true,
        engineCache: normaliseEngineCache(body.engineCache),
        engineProbe: null
      };
      saveState();
    } catch (err) {
      state.connection = {
        provider: 'local-bridge', baseUrl: base, model, status: 'error',
        error: '离线钢琴服务未响应，请关闭启动窗口后重新双击启动。',
        lastTestedAt: new Date().toISOString(), modes: [], engineCache: null
      };
      saveState();
    }
  }
  function saveConnectionDraft(form) {
    const c = readConnectForm(form);
    let base;
    try { base = validateConnectionInput(c); } catch (err) { const r = $('#connResult'); r.className = 'result err'; r.textContent = err.message; return; }
    state.connection = { provider: c.provider, baseUrl: base, model: c.model, status: 'saved', lastTestedAt: null,
      modes: [], engineCache: null, engineProbe: null };
    sessionStorage.setItem(API_KEY, c.apiKey); saveState(); renderRoute(); toast('配置已保存，尚未测试连接');
  }
  function disconnectApi() {
    if (hasActiveJob()) {
      toast('转谱任务还在进行，完成后再断开连接。', 'error'); return;
    }
    state.connection = null; sessionStorage.removeItem(API_KEY); saveState(); renderRoute(); toast('已断开转谱引擎');
  }
  async function viewLatestTranscriptionLog() {
    try {
      const res = await fetch('/api/v1/engine/log', { headers: jobRequestHeaders(), credentials: 'include' });
      const payload = await res.json().catch(() => null);
      if (!res.ok || !payload || !payload.ok) throw new Error(payload?.error || `读取日志失败（HTTP ${res.status}）`);
      const meta = [payload.title, payload.status, payload.jobId].filter(Boolean).map(esc).join(' · ');
      const truncatedNote = payload.truncated
        ? `仅显示最后 16 KB（文件共 ${formatBytes(payload.sizeBytes)}）。`
        : `共 ${formatBytes(payload.sizeBytes)}。`;
      openModal(`<div class="modal-head"><div><span class="eyebrow">ENGINE DIAGNOSTICS</span><h2>最近转谱日志</h2></div></div><p class="modal-copy">${meta || '最近任务'}</p><pre class="engine-log-pre" tabindex="0" aria-label="最近转谱日志">${esc(payload.tail || '')}</pre><p class="engine-log-note">${esc(truncatedNote)} 仅显示当前账号的最近一条有日志任务，不会读取其他账号的记录。</p><div class="modal-actions"><button class="btn primary" type="button" data-action="close-modal">关闭</button></div>`);
    } catch (err) {
      toast(err.message || '无法读取转谱日志。', 'error');
    }
  }
  function switchDraftWorkspace(mode) {
    const nextMode = mode === 'guitar' ? 'guitar' : 'piano';
    if (draftWorkspaceMode === nextMode) return;
    if (draftWorkspaceMode) draftCache[draftWorkspaceMode] = draft;
    draft = draftCache[nextMode] || null;
    draftWorkspaceMode = nextMode;
  }
  function discardDraftMemory(mode = null) {
    if (!mode) {
      if (draft && draft.url) URL.revokeObjectURL(draft.url);
      for (const key of ['piano', 'guitar']) {
        const cached = draftCache[key];
        if (cached && cached !== draft && cached.url) URL.revokeObjectURL(cached.url);
        draftCache[key] = null;
      }
      draft = null;
      draftWorkspaceMode = null;
      return;
    }
    const key = mode === 'guitar' ? 'guitar' : 'piano';
    const cached = draftCache[key];
    if (cached && cached.url) URL.revokeObjectURL(cached.url);
    draftCache[key] = null;
    if (draftWorkspaceMode === key) draft = null;
  }
  function jobBaseUrl(job = activeJob()) {
    return String(job?.baseUrl || state.connection?.baseUrl || '').replace(/\/+$/, '');
  }
  function jobRequestHeaders() {
    const headers = { Accept: 'application/json' };
    const key = sessionStorage.getItem(API_KEY) || '';
    if (key) headers.Authorization = 'Bearer ' + key;
    return headers;
  }
  function apiErrorMessage(error) {
    if (!error) return '未知错误';
    const message = String(error.message || error);
    if (/Failed to fetch|NetworkError|Load failed/i.test(message)) {
      return '无法连接转谱服务。请确认本地桥接已启动（默认 http://127.0.0.1:8765）。';
    }
    return message;
  }
  function stopJobPolling(mode = workspaceModeForPath(routeParts().path) || draftWorkspaceMode || 'piano') {
    const poll = jobPoll[mode === 'guitar' ? 'guitar' : 'piano'];
    if (poll.timer) clearTimeout(poll.timer);
    poll.timer = null;
    poll.id = null;
    poll.failures = 0;
  }
  function stopAllJobPolling() { stopJobPolling('piano'); stopJobPolling('guitar'); }
  function jobStepIndex(percent) {
    return percent >= 100 ? 4 : percent >= 86 ? 3 : percent >= 62 ? 2 : percent >= 8 ? 1 : 0;
  }
  function paintActiveJob() {
    const job = activeJob();
    const view = $('#jobView');
    if (!job || !view) return;
    if (job.ownerEmail && job.ownerEmail !== currentAccount()?.email) return;
    const percent = Math.max(0, Math.min(100, Math.round(Number(job.progress) || 0)));
    const bar = $('#jobBar');
    if (bar) bar.style.width = percent + '%';
    const percentEl = $('#jobPercent');
    if (percentEl) percentEl.textContent = percent + '%';
    const stageEl = $('#jobStageLabel');
    if (stageEl) stageEl.textContent = job.stageLabel || '正在处理…';
    const codeEl = $('#jobStageCode');
    if (codeEl) codeEl.textContent = job.stage || 'processing';
    const track = $('.job-progress-track', view);
    if (track) track.setAttribute('aria-valuenow', String(percent));
    const doneIndex = jobStepIndex(percent);
    $$('#jobSteps li', view).forEach((li, i) => { li.className = i < doneIndex ? 'done' : i === doneIndex ? 'active' : ''; });
    const tag = $('.job-top > .tag', view);
    if (tag) tag.textContent = job.status === 'queued' ? '排队中' : job.status === 'preparing' ? '准备中' : '转谱中';
    const headerNote = $('#headerNoteText');
    if (headerNote) headerNote.textContent = `转谱${job.status === 'queued' ? '排队中' : '进行中'} · ${percent}%`;
  }
  async function finishJob(data, mode = 'piano') {
    const jobMode = mode === 'guitar' ? 'guitar' : 'piano';
    const job = activeJobForMode(jobMode);
    const res = data && data.result;
    if (!job || !res || !job.ownerEmail) return;
    const account = state.accounts.find(a => a.email === job.ownerEmail);
    if (!account) return;
    const project = {
      id: res.scoreId, title: res.title, artist: res.artist || '我的录音',
      durationSec: res.durationSec, noteCount: res.noteCount, measureCount: res.measureCount,
      bpm: res.bpm, key: res.key, badge: job.transcriptionMode === 'guitar' ? '吉他六线谱' : job.transcriptionMode === 'general' ? '通用转谱' : '钢琴转谱', status: 'ready',
      createdAt: new Date().toISOString().slice(0, 10), sourceType: 'upload',
      ownerEmail: job.ownerEmail, link: res.playerUrl, midi: res.midiUrl, buildId: res.buildId,
      transcriptionMode: job.transcriptionMode || jobMode,
      ...(res.clip && typeof res.clip === 'object' ? { clip: res.clip } : {}),
      sourceJobId: job.jobId || null, rerunOf: job.rerunOf || null,
      report: res.report && typeof res.report === 'object'
        ? { ...res.report, sourceFilename: res.report.sourceFilename || job.filename || '' } : null,
    };
    state.projects = [project, ...state.projects.filter(p => p.id !== project.id)];
    if (job.draftId) {
      state.drafts = state.drafts.filter(d => d.id !== job.draftId);
      if (draft && draft.id === job.draftId && currentAccount()?.email === job.ownerEmail) discardDraftMemory(jobMode);
      try { await idbDelete(job.draftId); } catch (err) { /* draft may already be gone */ }
    }
    stopJobPolling(jobMode);
    setActiveJob(null, jobMode);
    saveState();
    const synced = await syncProjectToServer(project);
    toast(synced ? '转谱完成 · ' + project.title : '转谱完成并已存本机 · 云端同步待重试', synced ? '' : 'error');
    if (currentAccount()?.email === job.ownerEmail) {
      if (workspaceModeForPath(routeParts().path) === jobMode) go('/library?mode=' + jobMode);
      else renderRoute();
    } else renderRoute();
  }
  function startJobPolling(jobId, mode = workspaceModeForPath(routeParts().path) || draftWorkspaceMode || 'piano') {
    const jobMode = mode === 'guitar' ? 'guitar' : 'piano';
    const poll = jobPoll[jobMode];
    if (!jobId || poll.id === jobId) return;
    if (poll.timer) clearTimeout(poll.timer);
    poll.timer = null;
    poll.id = jobId;
    poll.failures = 0;
    const tick = async () => {
      poll.timer = null;
      const current = activeJobForMode(jobMode);
      if (!current || current.jobId !== jobId || !['queued', 'processing'].includes(current.status)) {
        if (poll.id === jobId) poll.id = null;
        return;
      }
      try {
        const res = await fetch(jobBaseUrl(current) + '/api/v1/jobs/' + encodeURIComponent(jobId), { headers: jobRequestHeaders(), credentials: 'include' });
        const data = await res.json().catch(() => null);
        if (!res.ok || !data) {
          const error = new Error(data?.error || `转谱服务返回 HTTP ${res.status}`);
          error.status = res.status; throw error;
        }
        if (!activeJobForMode(jobMode) || activeJobForMode(jobMode).jobId !== jobId) return;
        poll.failures = 0;
        Object.assign(activeJobForMode(jobMode), {
          status: data.status || activeJobForMode(jobMode).status, progress: Number(data.progress) || 0,
          stage: data.stage || activeJobForMode(jobMode).stage, stageLabel: data.stageLabel || activeJobForMode(jobMode).stageLabel,
          scoreId: data.scoreId || activeJobForMode(jobMode).scoreId, title: data.title || activeJobForMode(jobMode).title,
        });
        saveState();
        if (data.status === 'ready') { poll.id = null; await finishJob(data, jobMode); return; }
        if (data.status === 'cancelled') {
          poll.id = null;
          if (workspaceModeForPath(routeParts().path) === jobMode) renderRoute();
          toast('转谱已取消，草稿仍然保留。');
          return;
        }
        if (data.status === 'error') {
          activeJobForMode(jobMode).status = 'error'; activeJobForMode(jobMode).error = data.error || '转谱服务报告失败。';
          activeJobForMode(jobMode).failure = data.failure && typeof data.failure === 'object' ? data.failure : null;
          activeJobForMode(jobMode).stage = 'error'; activeJobForMode(jobMode).stageLabel = '转谱失败';
          saveState(); poll.id = null;
          if (workspaceModeForPath(routeParts().path) === jobMode) renderRoute();
          toast('转谱没有完成：' + (activeJobForMode(jobMode).error || '未知错误'), 'error');
          return;
        }
        if (workspaceModeForPath(routeParts().path) === jobMode) paintActiveJob();
        poll.timer = setTimeout(tick, 1200);
      } catch (err) {
        poll.failures += 1;
        const current = activeJobForMode(jobMode);
        if (err.status === 401 || err.status === 404) {
          if (current && current.jobId === jobId) {
            current.status = 'error'; current.stage = 'error';
            current.stageLabel = err.status === 401 ? '登录已过期' : '任务记录不存在';
            current.error = err.status === 401 ? '登录会话已过期，请重新登录后再试。' : '服务重启或记录已被清除，找不到这次作业。草稿仍可再试一次。';
            current.failure = err.status === 401
              ? { code: 'login_expired', title: '登录已过期', hint: '请重新登录后再从草稿继续；音频草稿仍然保留。', stage: 'status', suggestedMode: null }
              : { code: 'job_not_found', title: '找不到这次任务记录', hint: '服务可能重启过。草稿仍然保留，可以点“再试一次”重新提交。', stage: 'status', suggestedMode: null };
            saveState();
            if (workspaceModeForPath(routeParts().path) === jobMode) renderRoute();
            toast(current.error, 'error');
          }
          poll.id = null;
          return;
        }
        if (poll.failures >= 6) {
          if (current && current.jobId === jobId) {
            current.status = 'error'; current.stage = 'error';
            current.stageLabel = '无法取得任务状态';
            current.error = '与转谱服务的连接中断：' + apiErrorMessage(err);
            current.failure = { code: 'poll_network', title: '与转谱服务的连接中断',
              hint: '先确认本地服务仍在运行，再点“再试一次”或到转谱引擎页重新检测。音频草稿仍然保留。', stage: 'status', suggestedMode: null };
            saveState();
            if (workspaceModeForPath(routeParts().path) === jobMode) renderRoute();
          }
          poll.id = null;
          return;
        }
        poll.timer = setTimeout(tick, 1800);
      }
    };
    tick();
  }
  async function startTranscription() {
    const mode = currentWorkspaceMode();
    if (!mode) { toast('请先从工作台入口进入对应的转谱工作区。', 'error'); return; }
    if (!draft) { toast('先导入一段音频。', 'error'); return; }
    const running = activeJobForMode(mode);
    if (running && ['preparing', 'queued', 'processing'].includes(running.status)) {
      toast(`这个${WORKSPACE_META[mode].label}工作区已有任务正在进行，等它完成后再开始下一个。`, 'error');
      return;
    }
    const conn = state.connection;
    const account = currentAccount();
    if (!conn || conn.status !== 'connected' || !account) {
      if (account && !draft.id) await saveCurrentDraft(true);
      toast('还没有连接转谱引擎。先前往转谱引擎，音频已保存为草稿。', 'error');
      go('/connect?mode=' + mode); return;
    }
    const modeIssue = selectedModeIssue(mode);
    if (modeIssue) {
      if (!draft.id) await saveCurrentDraft(true);
      toast(modeIssue + '。请到转谱引擎查看需要补上的组件。', 'error');
      go('/connect?mode=' + mode); return;
    }
    if (!draft.id) await saveCurrentDraft(true);
    if (!draft) { toast('草稿已失效，请重新导入音频。', 'error'); return; }
    if (currentWorkspaceMode() !== mode) return;
    const sourceDraft = draft;
    const clip = clipBounds(sourceDraft);
    if (mode === 'piano' && clipError(sourceDraft)) { toast(clipError(sourceDraft), 'error'); updateClipUi(sourceDraft); return; }
    const title = ((sourceDraft.title || '').trim() || titleFromName(sourceDraft.name)).slice(0, 80);
    const newJob = {
      jobId: null, scoreId: null, ownerEmail: account.email, draftId: sourceDraft.id || null,
      title, filename: sourceDraft.name, model: conn.model, baseUrl: conn.baseUrl,
      transcriptionMode: mode,
      clipStartSec: mode === 'piano' ? clip.start : null, clipEndSec: mode === 'piano' ? clip.end : null,
      status: 'preparing', progress: 0, stage: 'preparing',
      stageLabel: '正在准备音频并上传…', startedAt: new Date().toISOString(), error: null,
    };
    setActiveJob(newJob, mode);
    saveState(); renderRoute();
    try {
      let blob = sourceDraft.wavBlob || null;
      if (!blob) {
        toast('正在把音频整理成上传格式…');
        const info = await analyzeAudio(sourceDraft.file);
        if (info.wavBlob) { sourceDraft.wavBlob = info.wavBlob; blob = info.wavBlob; }
      }
      const live = activeJobForMode(mode);
      if (!live || live.ownerEmail !== account.email) return;
      live.stage = 'upload'; live.progress = 4;
      live.stageLabel = '正在上传音频并交给转谱服务';
      saveState(); if (currentWorkspaceMode() === mode) paintActiveJob();
      const form = new FormData();
      if (blob) form.append('audio', blob, (title || 'upload') + '.wav');
      else form.append('audio', sourceDraft.file, sourceDraft.name);
      form.append('originalFilename', sourceDraft.name);
      form.append('title', title);
      form.append('model', conn.model);
      form.append('transcriptionMode', mode);
      if (mode === 'piano') {
        form.append('startSeconds', clip.start.toFixed(3));
        form.append('endSeconds', clip.end.toFixed(3));
      }
      const res = await fetch(jobBaseUrl(live) + '/api/v1/jobs', { method: 'POST', headers: jobRequestHeaders(), credentials: 'include', body: form });
      const body = await res.json().catch(() => null);
      if (!res.ok || !body || !body.ok) {
        const error = new Error(body?.error || `转谱服务返回 HTTP ${res.status}`);
        error.status = res.status; throw error;
      }
      const accepted = activeJobForMode(mode);
      if (!accepted || accepted.ownerEmail !== account.email) return;
      Object.assign(accepted, {
        jobId: body.jobId, scoreId: body.scoreId, status: body.status || 'queued',
        progress: Number(body.progress) || 0, stage: body.stage || 'queued',
        stageLabel: body.stageLabel || '已排队，等待转谱槽位',
        transcriptionMode: mode,
      });
      saveState(); renderRoute(); startJobPolling(body.jobId, mode);
    } catch (err) {
      const failed = activeJobForMode(mode);
      if (failed && failed.ownerEmail === account.email) {
        failed.status = 'error'; failed.stage = 'error';
        failed.stageLabel = err.status === 401 ? '登录已过期' : '上传或提交失败';
        failed.error = err.status === 401 ? '登录会话已过期，请重新登录后再试。' : apiErrorMessage(err);
        failed.failure = err.status === 401
          ? { code: 'login_expired', title: '登录已过期', hint: '请重新登录后再提交；音频草稿仍然保留。', stage: 'upload', suggestedMode: null }
          : { code: 'submit_failed', title: '音频没有成功交给转谱服务',
              hint: '先到转谱引擎页重新检测服务，再保留草稿重试；如果仍失败，请查看最近转谱日志。', stage: 'upload', suggestedMode: null };
        saveState(); if (currentWorkspaceMode() === mode) renderRoute();
      }
      toast('提交转谱失败：' + apiErrorMessage(err), 'error');
    }
  }
  async function retryTranscription() {
    const mode = currentWorkspaceMode() || 'piano';
    const old = activeJobForMode(mode);
    const draftId = old && old.draftId;
    stopJobPolling(mode);
    setActiveJob(null, mode);
    saveState();
    if (!draft && draftId) await resumeDraft(draftId);
    else if (currentWorkspaceMode() === mode) renderRoute();
    if (currentWorkspaceMode() !== mode || !draft) { toast('找不到这份草稿，请重新导入音频。', 'error'); return; }
    await startTranscription();
  }
  function openCancelJobModal() {
    const job = activeJob();
    if (!job || !job.jobId || !['queued', 'processing'].includes(job.status)) {
      toast('当前没有可取消的转谱任务。'); return;
    }
    openModal(`<div class="modal-head"><div><span class="eyebrow">CANCEL JOB</span><h2>取消这次转谱？</h2></div></div>
      <p class="modal-copy">任务「${esc(job.title || '未命名')}」会停止。正在运行的模型进程会被中止；音频草稿不会删除，之后可以重新“开始转谱”。</p>
      <div class="modal-actions"><button class="btn ghost danger" type="button" data-action="confirm-cancel-job">确认取消</button><button class="btn" type="button" data-action="close-modal">继续等待</button></div>`, true);
  }
  async function cancelActiveJob() {
    const jobMode = currentWorkspaceMode() || 'piano';
    const job = activeJobForMode(jobMode);
    if (!job || !job.jobId) return;
    closeModal();
    try {
      const response = await fetch(jobBaseUrl(job) + '/api/v1/jobs/' + encodeURIComponent(job.jobId) + '/cancel', {
        method: 'POST', headers: jobRequestHeaders(), credentials: 'include'
      });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data || !data.ok) throw new Error(data?.error || `转谱服务返回 HTTP ${response.status}`);
      const current = activeJobForMode(jobMode);
      if (!current || current.jobId !== job.jobId) return;
      Object.assign(current, {
        status: data.status || current.status,
        stage: data.stage || current.stage,
        stageLabel: data.stageLabel || current.stageLabel
      });
      saveState();
      if (current.status === 'cancelled') {
        stopJobPolling(jobMode); if (currentWorkspaceMode() === jobMode) renderRoute(); toast('转谱已取消');
      } else {
        if (current.ownerEmail === currentAccount()?.email && currentWorkspaceMode() === jobMode) paintActiveJob();
        toast('正在取消转谱…');
      }
    } catch (err) {
      toast('取消失败：' + apiErrorMessage(err), 'error');
    }
  }

  /* ---------- global interactions ---------- */
  document.addEventListener('click', event => {
    const actionEl = event.target.closest('[data-action]');
    if (actionEl) {
      const action = actionEl.dataset.action;
      if (action === 'toggle-nav') {
        const inner = $('#navInner'); if (!inner) return;
        const open = inner.classList.toggle('open'); actionEl.setAttribute('aria-expanded', String(open)); return;
      }
      if (action === 'toggle-account-menu') {
        event.preventDefault(); event.stopPropagation();
        const menu = $('#accountMenu'); if (!menu) return;
        const willOpen = menu.hidden;
        if (willOpen) { closeAccountMenu(); menu.hidden = false; $('#navAccount')?.classList.add('open'); actionEl.setAttribute('aria-expanded', 'true'); }
        else closeAccountMenu();
        return;
      }
      if (action === 'toggle-preview') { toggleRecentPreview(); return; }
      if (action === 'open-profile') { openProfileModal(); return; }
      if (action === 'open-switch') { openSwitchModal(); return; }
      if (action === 'switch-account') { switchAccount(actionEl.dataset.email || ''); return; }
      if (action === 'add-account') { endServerSession('/register', ''); return; }
      if (action === 'logout') { logout(); return; }
      if (action === 'logout-to-login') { endServerSession('/login', '请输入要切换的账号与密码'); return; }
      if (action === 'close-modal') { closeModal(); return; }
      if (action === 'fill-demo') {
        const email = $('#authEmail'), pass = $('#authPassword');
        if (email) email.value = 'demo@sonora.app'; if (pass) pass.value = 'demo1234';
        const btn = $('#authForm button[type=submit]'); if (btn) btn.focus();
        toast('演示账号已填入');
        return;
      }
      if (action === 'toggle-password') {
        const input = document.getElementById(actionEl.dataset.target || '');
        if (!input) return; const show = input.type === 'password'; input.type = show ? 'text' : 'password';
        actionEl.textContent = show ? '隐藏' : '显示'; actionEl.setAttribute('aria-label', show ? '隐藏密码' : '显示密码');
        return;
      }
      if (action === 'choose-file') { const inp = $('#fileInput'); if (inp) inp.click(); return; }
      if (action === 'clear-draft') {
        discardDraftMemory(currentWorkspaceMode() || 'piano'); renderRoute(); toast('已移除音频'); return;
      }
      if (action === 'save-draft') { saveCurrentDraft(); return; }
      if (action === 'start-transcribe') { startTranscription(); return; }
      if (action === 'clip-reset') {
        if (draft) { draft.clipStart = 0; draft.clipEnd = Math.min(clipBounds(draft).source, MAX_CLIP_SECONDS); updateClipUi(draft); }
        return;
      }
      if (action === 'retry-transcribe') { retryTranscription(); return; }
      if (action === 'open-report') { openTranscriptionReport(actionEl.dataset.id || ''); return; }
      if (action === 'refresh-checkup') { runCheckup(); return; }
      if (action === 'cancel-job') { openCancelJobModal(); return; }
      if (action === 'confirm-cancel-job') { cancelActiveJob(); return; }
      if (action === 'dismiss-job') {
        const mode = currentWorkspaceMode() || 'piano';
        stopJobPolling(mode); setActiveJob(null, mode); saveState(); renderRoute(); toast('已收起任务，草稿仍然保留'); return;
      }
      if (action === 'resume-draft') { resumeDraft(actionEl.dataset.id || ''); return; }
      if (action === 'delete-draft') { deleteDraft(actionEl.dataset.id || ''); return; }
      if (action === 'delete-project') { openDeleteProjectModal(actionEl.dataset.id || ''); return; }
      if (action === 'confirm-delete-project') { deleteProject(actionEl.dataset.id || ''); return; }
      if (action === 'save-connection') { const f = $('#connectForm'); if (f) saveConnectionDraft(f); return; }
      if (action === 'disconnect') { disconnectApi(); return; }
      if (action === 'view-engine-log') { viewLatestTranscriptionLog(); return; }
      if (action === 'engine-repair') { startEngineRepair(); return; }
    }
    if (event.target.classList && event.target.classList.contains('modal-backdrop')) { closeModal(); return; }
    if (!event.target.closest('#navAccount')) closeAccountMenu();
    if (!event.target.closest('.site-nav')) { const inner = $('#navInner'); if (inner) { inner.classList.remove('open'); const t = $('.nav-toggle'); if (t) t.setAttribute('aria-expanded', 'false'); } }
  });

  document.addEventListener('submit', event => {
    if (event.target.id === 'authForm') { event.preventDefault(); handleAuthSubmit(event.target); }
    else if (event.target.id === 'connectForm') { event.preventDefault(); testConnection(event.target); }
  });
  document.addEventListener('input', event => {
    if (event.target.id === 'jobTitleInput' && draft) draft.title = event.target.value.slice(0, 80);
    if (draft && (event.target.id === 'clipStart' || event.target.id === 'clipEnd')) {
      const b = clipBounds(draft), value = Number(event.target.value);
      const minimum = Math.min(MIN_CLIP_SECONDS, b.source);
      if (event.target.id === 'clipStart') draft.clipStart = Math.max(0, Math.min(value, b.end - minimum));
      else draft.clipEnd = Math.max(b.start + minimum, Math.min(value, b.source));
      updateClipUi(draft);
    }
  });
  document.addEventListener('change', event => {
    if (event.target.id === 'fileInput') { const f = event.target.files && event.target.files[0]; if (f) handleFile(f); event.target.value = ''; }
    if (event.target.name === 'connProvider') {
      const p = PROVIDERS[event.target.value]; if (!p) return;
      const base = $('#connBase'), model = $('#connModel');
      if (base && p.baseUrl) base.value = p.baseUrl;
      if (model && p.model) model.value = p.model;
      $$('.provider-option').forEach(o => o.classList.toggle('selected', o.querySelector('input')?.checked));
    }
  });
  function resetHeroWheelAccum() {
    heroWheelAccum = 0;
    heroWheelDirection = 0;
    if (heroWheelResetTimer) { clearTimeout(heroWheelResetTimer); heroWheelResetTimer = null; }
  }
  // The hero card is now a wheel-driven flip.  Only a wheel whose direction
  // points to the other face is consumed; once that face is showing, further
  // wheel input in the same direction scrolls the page normally.
  document.addEventListener('wheel', event => {
    if (event.ctrlKey || event.metaKey) return;
    const deck = event.target.closest && event.target.closest('.hero-deck');
    if (!deck) return;
    let rawDelta = Number(event.deltaY) || 0;
    if (!rawDelta) return;
    if (event.deltaMode === 1) rawDelta *= 16;
    const direction = rawDelta > 0 ? 1 : -1;
    const targetFlipped = direction > 0;
    const isFlipped = deck.classList.contains('is-flipped');
    if (targetFlipped === isFlipped) { resetHeroWheelAccum(); return; }
    if (heroWheelLocked) { event.preventDefault(); return; }
    if (heroWheelDirection !== direction) heroWheelAccum = 0;
    heroWheelDirection = direction;
    heroWheelAccum += Math.abs(rawDelta);
    if (heroWheelResetTimer) clearTimeout(heroWheelResetTimer);
    heroWheelResetTimer = setTimeout(resetHeroWheelAccum, HERO_WHEEL_RESET_MS);
    event.preventDefault();
    if (heroWheelAccum < HERO_WHEEL_FLIP_THRESHOLD) return;
    deck.classList.toggle('is-flipped', targetFlipped);
    heroWheelAccum = 0;
    heroWheelDirection = 0;
    if (heroWheelResetTimer) { clearTimeout(heroWheelResetTimer); heroWheelResetTimer = null; }
    heroWheelLocked = true;
    setTimeout(() => { heroWheelLocked = false; }, HERO_WHEEL_LOCK_MS);
  }, { passive: false });
  document.addEventListener('pointerout', event => {
    const deck = event.target.closest && event.target.closest('.hero-deck');
    if (!deck) return;
    if (event.relatedTarget && deck.contains(event.relatedTarget)) return;
    resetHeroWheelAccum();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') { if ($('#modalRoot').innerHTML) closeModal(); else closeAccountMenu(); return; }
    if (event.key === 'Tab') {
      const dialog = $('#modalRoot .modal'); if (!dialog) return;
      const items = Array.from(dialog.querySelectorAll('a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'));
      if (!items.length) { event.preventDefault(); return; }
      const first = items[0], last = items[items.length - 1];
      if (event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) {
        event.preventDefault(); last.focus();
      } else if (!event.shiftKey && (document.activeElement === last || !dialog.contains(document.activeElement))) {
        event.preventDefault(); first.focus();
      }
    }
    if ((event.key === 'Enter' || event.key === ' ') && event.target.classList && event.target.classList.contains('dropzone') && !draft) { event.preventDefault(); const inp = $('#fileInput'); if (inp) inp.click(); }
  });
  window.addEventListener('hashchange', renderRoute);

  /* ---------- small ambient dust canvas ---------- */
  function initAmbient() {
    const canvas = $('#fxCanvas'); if (!canvas) return;
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) { canvas.hidden = true; return; }
    const ctx = canvas.getContext('2d');
    let w = 0, h = 0, dpr = 1, particles = [];
    const colors = ['99,234,211', '255,209,102', '154,140,255', '124,187,255'];
    function resize() {
      dpr = Math.min(2, window.devicePixelRatio || 1);
      w = window.innerWidth; h = window.innerHeight;
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      particles = Array.from({ length: Math.min(54, Math.max(22, Math.round(w / 26))) }, () => ({
        x: Math.random() * w, y: Math.random() * h, r: Math.random() * 1.4 + .35,
        vx: (Math.random() - .5) * .09, vy: -Math.random() * .12 - .02,
        a: Math.random() * .45 + .12, c: colors[Math.floor(Math.random() * colors.length)]
      }));
    }
    window.addEventListener('resize', resize); resize();
    let last = 0;
    function tick(ts) {
      if (ts - last > 40) {
        last = ts; ctx.clearRect(0, 0, w, h);
        for (const p of particles) {
          p.x += p.vx; p.y += p.vy;
          if (p.y < -8) { p.y = h + 5; p.x = Math.random() * w; }
          if (p.x < -8) p.x = w + 5; else if (p.x > w + 8) p.x = -5;
          ctx.fillStyle = `rgba(${p.c},${p.a})`; ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2); ctx.fill();
        }
      }
      requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }

  initAmbient();
  bootApp();
})();
