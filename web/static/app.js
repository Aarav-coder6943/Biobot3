/* biobot's screen. One file, no build step, no framework.

   What the screen is allowed to do, and what it is not:

   - the subject picker sends the retrieval filter; it is not a hint in the prompt
   - the answer arrives token by token over SSE and is rendered through a sanitizer;
     nothing the model writes becomes markup that can execute
   - the grade is shown, always, including when it is "no match", and the scale plots
     the measured similarity against the thresholds that produced it
   - a citation opens the exact paper text behind it; a grade the server did not send
     is never invented here, and an answer the server withheld is never rendered here
   - a partial answer is kept when the stream breaks; it is never thrown away
   - earlier chats are read back from the server, which is where they live

   The fetch-based SSE reader exists because EventSource cannot POST, and the question
   has to go in a body rather than a query string. */

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const CORPUS = { biology: '9700', chemistry: '9701', physics: '9702' };
const SUBJECT_WORD = { biology: 'Biology', chemistry: 'Chemistry', physics: 'Physics' };
const COVERAGE_WORD = { strong: 'close match', weak: 'loose match', none: 'no match' };
const GRADE_TITLES = {
  strong: 'The papers cover this closely. The answer follows the mark scheme.',
  weak: 'The papers only partly match. The answer stops at what they support.',
  none: 'The papers do not cover this. biobot refuses rather than inventing a mark scheme.',
};
const KIND_WORDS = {
  qp: 'question paper', ms: 'mark scheme', notes: 'your notes',
  correction: 'approved correction', exemplar: 'exemplar',
};
const THEME_WORDS = { auto: 'follow the system', light: 'light', dark: 'dark' };
const GROUPS = ['Today', 'Yesterday', 'This week', 'Earlier'];

/* One example set per subject, because the corpus changed when the subject did.
   A chemistry student should not be offered a biology question to try. */
const EXAMPLES = {
  biology: [
    'Explain how water moves through the xylem. [3]',
    'Describe how a peptide bond is formed.',
    'What is meant by semi-conservative replication?',
  ],
  chemistry: [
    'Explain how a covalent bond is formed. [3]',
    'Explain why boiling points rise from hydrogen chloride to hydrogen iodide. [3]',
    'Calculate the amount, in moles, of 0.250 g of sodium hydroxide. [2]',
  ],
  physics: [
    'Explain how the motion of an alpha particle differs from that of a beta particle. [3]',
    'State the principle of conservation of momentum. [2]',
    'What is meant by specific latent heat of vaporisation. [3]',
  ],
};

const state = {
  subject: localStorage.getItem('biobot.subject') || 'biology',
  chatId: null,
  busy: false,
  status: null,
  chats: [],
  /* evidence rail: one entry per citation of the answer currently on show */
  evidence: [],
  evOwner: null,
  evFocus: 0,
  evOpen: false,
  evUserClosed: sessionStorage.getItem('biobot.evClosed') === '1',
  cards: new Map(),          // chunk id -> SourceCard, so a citation loads once
  controller: null,
  abortReason: null,
  lastVerdict: null,         // re-rendered when status lands after the answer
};

/* ------------------------------------------------------------------ helpers */

function api(path, options) {
  return fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  }).then(async (response) => {
    if (!response.ok) throw new Error(await detailOf(response));
    return response.json();
  });
}

/* FastAPI puts the message in `detail`, but a 422's detail is a list of field
   errors. Both have to become one sentence a student can read. */
async function detailOf(response) {
  const body = await response.json().catch(() => null);
  const detail = body && body.detail;
  if (typeof detail === 'string' && detail) return detail;
  if (Array.isArray(detail)) {
    const joined = detail.map((d) => d.msg || '').filter(Boolean).join('; ');
    if (joined) return joined;
  }
  return `${response.status} ${response.statusText || 'error'}`;
}

function save(key, value) {
  try { localStorage.setItem(key, value); } catch { /* private window: no memory, no error */ }
}

function keep(key, value) {
  try { sessionStorage.setItem(key, value); } catch { /* ditto */ }
}

function announce(message) {
  const el = $('#announcer');
  el.textContent = '';
  requestAnimationFrame(() => { el.textContent = message; });
}

function when(iso) {
  const date = new Date(iso);
  const days = Math.round((Date.now() - date) / 86400000);
  if (days < 1) return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  if (days < 7) return `${days}d ago`;
  return date.toLocaleDateString();
}

function groupFor(iso) {
  const date = new Date(iso);
  const midnight = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((midnight(new Date()) - midnight(date)) / 86400000);
  if (days <= 0) return 'Today';
  if (days === 1) return 'Yesterday';
  if (days < 7) return 'This week';
  return 'Earlier';
}

/* ------------------------------------------------ render pipeline

   marked draws the markdown, DOMPurify strips anything it should not carry, and
   only then does the HTML touch the page. KaTeX, the code bars and the citation
   buttons are built afterwards from real DOM nodes, so they never pass through
   the sanitizer as markup. */

function markdown(text) {
  return DOMPurify.sanitize(marked.parse(text || '', { breaks: true, gfm: true }));
}

function highlightCode(root) {
  $$('pre code', root).forEach((code) => {
    try { hljs.highlightElement(code); } catch { /* no language class: plain is fine */ }
    const pre = code.parentElement;
    if (!pre || $('.code-bar', pre)) return;
    const match = (code.className || '').match(/language-(\S+)/);
    const bar = document.createElement('div');
    bar.className = 'code-bar';
    const lang = document.createElement('span');
    lang.textContent = match ? match[1] : 'text';
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'copy-code';
    copy.textContent = 'Copy';
    copy.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(code.textContent);
        copy.textContent = 'Copied';
        setTimeout(() => { copy.textContent = 'Copy'; }, 1500);
      } catch { copy.textContent = 'Could not copy'; }
    });
    bar.append(lang, copy);
    pre.prepend(bar);
  });
}

/* Every [n] in the answer's own text becomes a button into the evidence, but
   only when n is within the set the server actually sent. Numbers outside it
   stay text: a citation the store cannot back must not look clickable. */
function linkCitations(root, chunkIds) {
  if (!chunkIds || !chunkIds.length) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (node.parentElement && node.parentElement.closest('pre, code, button, .katex')) continue;
    if (/\[\d{1,2}\]/.test(node.nodeValue)) nodes.push(node);
  }
  nodes.forEach((node) => {
    const parts = node.nodeValue.split(/(\[\d{1,2}\])/);
    const fragment = document.createDocumentFragment();
    parts.forEach((part) => {
      const match = part.match(/^\[(\d{1,2})\]$/);
      const n = match && Number(match[1]);
      if (n && n >= 1 && n <= chunkIds.length) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'cite-link';
        button.dataset.n = String(n);
        button.textContent = part;
        button.setAttribute('aria-label', `Show the paper behind citation ${n}`);
        fragment.append(button);
      } else {
        fragment.append(document.createTextNode(part));
      }
    });
    node.replaceWith(fragment);
  });
}

function renderMath(root) {
  if (typeof renderMathInElement !== 'function') return;
  try {
    renderMathInElement(root, {
      delimiters: [
        { left: '$$', right: '$$', display: true },
        { left: '\\[', right: '\\]', display: true },
        { left: '\\(', right: '\\)', display: false },
        { left: '$', right: '$', display: false },
      ],
      throwOnError: false,     // bad TeX shows as its source, never as a crash
      ignoredTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code', 'option'],
    });
  } catch { /* a page with no math must not care */ }
}

function decorate(body, text, chunkIds) {
  body.innerHTML = markdown(text);
  highlightCode(body);
  linkCitations(body, chunkIds);
  renderMath(body);
}

/* ---------------------------------------------------------------- the thread */

const thread = $('#thread');

function ensureInner() {
  let inner = $('#thread-inner');
  if (!inner) {
    thread.innerHTML = '<div class="thread-inner" id="thread-inner"></div>';
    inner = $('#thread-inner');
  }
  return inner;
}

function scrollToBottom(smooth) {
  if (smooth) thread.scrollTo({ top: thread.scrollHeight, behavior: 'smooth' });
  else thread.scrollTop = thread.scrollHeight;
}

function renderNotices() {
  const box = $('[data-notices]');
  if (!box) return;
  box.innerHTML = '';
  const status = state.status;
  if (!status) return;
  if (!status.ollama_ready) {
    const notice = document.createElement('div');
    notice.className = 'notice stop';
    const strong = document.createElement('strong');
    strong.textContent = 'The model is not answering';
    const p = document.createElement('p');
    p.textContent = status.ollama_error
      || 'Ollama is not reachable, so no answer can be generated until it runs.';
    notice.append(strong, p);
    box.append(notice);
  }
  if (status.chunks === 0) {
    const notice = document.createElement('div');
    notice.className = 'notice warn';
    const strong = document.createElement('strong');
    strong.textContent = 'No papers are indexed';
    const p = document.createElement('p');
    p.textContent = 'Every question will grade "no match" until you run '
      + '`biobot ingest` in this folder.';
    notice.append(strong, p);
    box.append(notice);
  }
}

function clearThread() {
  const inner = ensureInner();
  inner.innerHTML = '';
  const welcome = $('#tpl-welcome').content.cloneNode(true);
  const name = $('[data-corpus]', welcome);
  if (name) name.textContent = state.subject;
  const list = $('[data-examples]', welcome);
  if (list) {
    (EXAMPLES[state.subject] || []).forEach((text) => {
      const li = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = text;
      li.append(button);
      list.append(li);
    });
  }
  inner.append(welcome);
  renderNotices();
  thread.scrollTop = 0;
}

function addUser(text) {
  const node = $('#tpl-user').content.cloneNode(true);
  const article = $('.msg', node);
  $('.body', article).textContent = text;
  ensureInner().append(article);
  return article;
}

function addAnswer() {
  const node = $('#tpl-answer').content.cloneNode(true);
  const article = $('.msg', node);
  const badge = $('.badge', article);
  badge.textContent = 'writing';
  ensureInner().append(article);
  const handle = {
    article,
    badge,
    verdict: $('.verdict', article),
    scale: $('.scale', article),
    vnote: $('.vnote', article),
    body: $('.body', article),
    computed: $('.computed', article),
    note: $('.stream-note', article),
    cites: $('.cites', article),
    fixer: $('.fixer', article),
    raw: '',
    raf: 0,
  };
  /* Copy always copies what the server said, never the rendered decoration. */
  $('.copy', article).addEventListener('click', async (event) => {
    const button = event.currentTarget;
    try {
      await navigator.clipboard.writeText(handle.raw || handle.body.textContent);
      button.setAttribute('aria-label', 'Copied');
      button.title = 'Copied';
      setTimeout(() => {
        button.setAttribute('aria-label', 'Copy this answer');
        button.title = 'Copy this answer';
      }, 1600);
    } catch { announce('That could not be copied.'); }
  });
  return handle;
}

/* The scale is the grade made measurable: the dot is the similarity the
   retriever measured, the ticks are the thresholds that turned it into a grade.
   Without the thresholds there is no honest thing to draw, so the scale stays
   hidden and the sentence carries the number instead. */
function renderVerdict(handle, info) {
  const status = state.status;
  const weakAt = status ? status.sim_weak : null;
  const strongAt = status ? status.sim_strong : null;
  const weak = weakAt == null ? 0.30 : weakAt;
  const strong = strongAt == null ? 0.50 : strongAt;
  const coverage = info.coverage;
  const top = Math.max(0, Math.min(1, Number(info.top) || 0));

  handle.verdict.hidden = false;
  handle.scale.className = `scale s-${coverage}`;
  $('.z-none', handle.scale).style.flexGrow = String(weak * 100);
  $('.z-weak', handle.scale).style.flexGrow = String((strong - weak) * 100);
  $('.z-strong', handle.scale).style.flexGrow = String((1 - strong) * 100);
  $('.dot', handle.scale).style.left = `${top * 100}%`;

  const tWeak = $('.t-weak', handle.scale);
  const tStrong = $('.t-strong', handle.scale);
  if (weakAt != null) {
    handle.scale.hidden = false;
    tWeak.hidden = false;
    tWeak.style.left = `${weakAt * 100}%`;
    tWeak.dataset.at = weakAt.toFixed(2);
    tStrong.hidden = false;
    tStrong.style.left = `${strongAt * 100}%`;
    tStrong.dataset.at = strongAt.toFixed(2);
  } else {
    handle.scale.hidden = true;
    tWeak.hidden = true;
    tStrong.hidden = true;
  }

  const sentence = {
    strong: 'answered in the mark scheme\'s words, and cited',
    weak: 'answered only the part the papers cover, and says the match is partial',
    none: 'refused: the papers do not cover it, so no sources were sent',
  }[coverage] || '';
  let note = `Best match <b>${top.toFixed(2)}</b>`;
  if (weakAt != null) {
    note += ` against thresholds of <span class="mono">${weakAt.toFixed(2)}</span> loose `
      + `and <span class="mono">${strongAt.toFixed(2)}</span> close`;
  }
  note += ` &mdash; ${sentence}.`;
  if (info.measured && info.measured !== state.subject) {
    note += ` Thresholds were measured on ${info.measured} only.`;
  }
  handle.vnote.innerHTML = note;
  state.lastVerdict = { handle, info };
}

function setBadge(handle, coverage, label) {
  handle.badge.hidden = false;
  handle.badge.className = `badge ${coverage}`;
  handle.badge.textContent = label || COVERAGE_WORD[coverage] || '';
  handle.badge.title = GRADE_TITLES[coverage] || '';
}

function setCitations(handle, chunkIds, labels) {
  const row = handle.cites;
  row.innerHTML = '';
  chunkIds.forEach((id, i) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'cite-chip';
    button.dataset.chunk = id;
    const n = document.createElement('span');
    n.className = 'n';
    n.textContent = `[${i + 1}]`;
    const label = document.createElement('span');
    label.className = 'lbl';
    label.textContent = (labels && labels[i]) || id;
    button.title = id;
    button.append(n, label);
    button.addEventListener('click', () => showEvidence(handle.article, i));
    row.append(button);
  });
}

/* ---------------------------------------------------------------- feedback */

function wireFeedback(article, messageId) {
  const fixer = $('.fixer', article);
  const note = $('.note', fixer);

  $$('.thumb', article).forEach((button) => {
    button.addEventListener('click', async () => {
      const rating = button.classList.contains('up') ? 'up' : 'down';
      button.disabled = true;
      try {
        await api('/feedback', {
          method: 'POST',
          body: JSON.stringify({ message_id: messageId, rating }),
        });
        $$('.thumb', article).forEach((b) => b.setAttribute('aria-pressed', 'false'));
        button.setAttribute('aria-pressed', 'true');
        announce('Rating saved.');
      } catch (error) {
        const alert = document.createElement('span');
        alert.className = 'rate-error';
        alert.textContent = 'Could not save that rating.';
        alert.title = error.message;
        button.after(alert);
        setTimeout(() => alert.remove(), 4000);
        announce(`That rating could not be saved: ${error.message}`);
      } finally {
        button.disabled = false;
      }
    });
  });

  $('.fix', article).addEventListener('click', () => {
    fixer.hidden = !fixer.hidden;
    if (!fixer.hidden) $('textarea', fixer).focus();
  });
  $('.cancel', fixer).addEventListener('click', () => { fixer.hidden = true; });

  fixer.addEventListener('submit', async (submit) => {
    submit.preventDefault();
    const text = $('textarea', fixer).value.trim();
    if (!text) return;
    const send = $('button[type="submit"]', fixer);
    send.disabled = true;
    note.className = 'note';
    note.textContent = 'Saving…';
    try {
      const result = await api('/feedback', {
        method: 'POST',
        body: JSON.stringify({ message_id: messageId, correction: text }),
      });
      note.textContent = result.message;
      note.className = `note ${result.status === 'approved' ? 'ok' : ''}`.trim();
      $('textarea', fixer).value = '';
      announce(result.message);
      loadStatus();
    } catch (error) {
      note.textContent = `That could not be saved: ${error.message}`;
      note.className = 'note bad';
    } finally {
      send.disabled = false;
    }
  });
}

/* ------------------------------------------------------------ evidence rail */

const app = $('#app');
const evidence = $('#evidence');
const evidenceBody = $('#evidence-body');
const scrim = $('#scrim');
const wideDock = window.matchMedia('(min-width: 1440px)');
const wideEnough = window.matchMedia('(min-width: 1280px)');

function syncScrim() {
  const mobileSidebar = app.classList.contains('side-mobile-open');
  const drawer = state.evOpen && !wideDock.matches;
  scrim.hidden = !(mobileSidebar || drawer);
  if (!scrim.hidden) requestAnimationFrame(() => scrim.classList.add('on'));
  else scrim.classList.remove('on');
}

function updateEvidenceToggle() {
  const n = state.evidence.length;
  $('#ev-count').textContent = String(n);
  $('#toggle-evidence').hidden = n === 0;
  if (!n && state.evOpen) closeEvidence(false);
}

function openEvidence() {
  if (state.evOpen) return;
  state.evOpen = true;
  evidence.hidden = false;
  app.classList.add('ev-open');
  $('#toggle-evidence').setAttribute('aria-expanded', 'true');
  syncScrim();
  if (!wideDock.matches) closeMobileSidebar();
  $('#close-evidence').focus();
}

function closeEvidence(byUser) {
  if (!state.evOpen) return;
  state.evOpen = false;
  evidence.hidden = true;
  app.classList.remove('ev-open');
  $('#toggle-evidence').setAttribute('aria-expanded', 'false');
  if (byUser) {
    state.evUserClosed = true;
    keep('biobot.evClosed', '1');
  }
  syncScrim();
  const opener = $('#toggle-evidence');
  if (document.activeElement && evidence.contains(document.activeElement)) opener.focus();
}

function clearEvidence() {
  state.evidence = [];
  state.evOwner = null;
  evidenceBody.innerHTML = '';
  updateEvidenceToggle();
}

/* The rail belongs to one answer: the citations it was given, in order, each
   loading its own card once and staying loaded for the session. */
function setEvidence(article, chunkIds, labels) {
  article._ev = { ids: chunkIds.slice(), labels: (labels || []).slice() };
  state.evOwner = article;
  state.evidence = chunkIds.map((id, i) => {
    const cached = state.cards.get(id);
    return {
      chunkId: id,
      label: (labels && labels[i]) || (cached && cached.citation) || id,
      card: cached || null,
      status: cached ? 'ready' : 'idle',
      error: null,
    };
  });
  state.evFocus = 0;
  renderEvidence();
  updateEvidenceToggle();
}

function showEvidence(article, focusIndex) {
  if (!article || !article._ev) return;
  if (state.evOwner !== article) setEvidence(article, article._ev.ids, article._ev.labels);
  state.evFocus = Math.max(0, Math.min(focusIndex, state.evidence.length - 1));
  renderEvidence();
  openEvidence();
  const entry = state.evidence[state.evFocus];
  if (entry && entry.el) entry.el.scrollIntoView({ block: 'nearest' });
}

async function loadCard(entry) {
  if (entry.status !== 'idle') return;
  entry.status = 'loading';
  renderEvidence();
  try {
    const card = await api(`/sources/${encodeURIComponent(entry.chunkId)}`);
    entry.card = card;
    entry.label = card.citation;
    entry.status = 'ready';
    state.cards.set(entry.chunkId, card);
    syncChipLabels(entry.chunkId, card.citation);
  } catch (error) {
    entry.status = 'error';
    entry.error = error.message;
  }
  if (state.evidence.includes(entry)) renderEvidence();
}

function syncChipLabels(chunkId, label) {
  $$('.cite-chip').forEach((chip) => {
    if (chip.dataset.chunk !== chunkId) return;
    $('.lbl', chip).textContent = label;
    chip.title = label;
    chip.classList.remove('miss');
  });
  state.evidence.forEach((entry) => {
    if (entry.chunkId === chunkId) entry.label = label;
  });
}

function buildEvidenceBody(entry) {
  const card = entry.card;
  const fragment = document.createDocumentFragment();

  const meta = document.createElement('div');
  meta.className = 'meta';
  const kind = document.createElement('span');
  kind.className = `kind ${card.kind}`;
  kind.textContent = KIND_WORDS[card.kind] || card.kind;
  meta.append(kind);
  if (card.marks != null) {
    const span = document.createElement('span');
    span.textContent = `${card.marks} mark${card.marks === 1 ? '' : 's'}`;
    meta.append(span);
  }
  if (card.command_word) {
    const span = document.createElement('span');
    span.textContent = card.command_word;
    meta.append(span);
  }
  if (card.pages) {
    const span = document.createElement('span');
    span.textContent = card.pages;
    meta.append(span);
  }
  const linked = document.createElement('span');
  linked.textContent = card.has_mark_scheme ? 'mark scheme linked' : 'no mark scheme';
  meta.append(linked);
  fragment.append(meta);

  const text = document.createElement('p');
  text.className = 'text';
  text.textContent = card.text;
  fragment.append(text);

  if (card.figure) {
    const figure = document.createElement('figure');
    const image = document.createElement('img');
    image.src = `/figures/${card.figure}`;
    image.alt = `The figure printed with ${card.citation}`;
    image.loading = 'lazy';
    figure.append(image);
    const caption = document.createElement('figcaption');
    caption.textContent = card.figure_is_image
      ? 'This figure is a picture. No words inside it were read, so the answer '
        + 'cannot rely on them.'
      : `Cropped from the paper: ${card.figure}`;
    figure.append(caption);
    fragment.append(figure);
  }
  return fragment;
}

function renderEvidence() {
  const keepScroll = evidenceBody.scrollTop;
  evidenceBody.innerHTML = '';

  if (!state.evidence.length) {
    const empty = document.createElement('p');
    empty.className = 'ev-empty';
    const strong = document.createElement('strong');
    strong.textContent = 'No sources attached.';
    empty.append(strong, document.createTextNode(
      'A "no match" answer sends no extracts — that is the grade working.'));
    evidenceBody.append(empty);
    return;
  }

  state.evidence.forEach((entry, i) => {
    const article = document.createElement('article');
    article.className = 'ev';
    if (i === state.evFocus) article.classList.add('focus');

    const head = document.createElement('header');
    const num = document.createElement('span');
    num.className = 'num';
    num.textContent = String(i + 1);
    const cite = document.createElement('span');
    cite.className = 'cite';
    cite.textContent = entry.label;
    cite.title = entry.chunkId;
    const drop = document.createElement('button');
    drop.type = 'button';
    drop.className = 'drop';
    drop.setAttribute('aria-label', `Hide source ${i + 1} from the evidence`);
    drop.innerHTML = '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" '
      + 'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" '
      + 'aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg>';
    drop.addEventListener('click', () => {
      state.evidence.splice(i, 1);
      if (state.evFocus >= state.evidence.length) {
        state.evFocus = Math.max(0, state.evidence.length - 1);
      }
      renderEvidence();
      updateEvidenceToggle();
    });
    head.append(num, cite, drop);
    article.append(head);

    if (entry.status === 'ready' && entry.card) {
      article.append(buildEvidenceBody(entry));
    } else if (entry.status === 'error') {
      const box = document.createElement('div');
      box.className = 'ev-error';
      const p = document.createElement('p');
      p.textContent = entry.error === 'no such source'
        ? 'This source is no longer in the store. A re-ingest may have replaced it.'
        : `The paper text could not be loaded: ${entry.error}`;
      const retry = document.createElement('button');
      retry.type = 'button';
      retry.className = 'link';
      retry.textContent = 'Try again';
      retry.addEventListener('click', () => {
        entry.status = 'idle';
        entry.error = null;
        loadCard(entry);
      });
      box.append(p, retry);
      article.append(box);
    } else {
      const loading = document.createElement('p');
      loading.className = 'ev-empty';
      loading.textContent = entry.status === 'loading'
        ? 'Reading the paper text…'
        : 'Loading…';
      article.append(loading);
    }

    evidenceBody.append(article);
    entry.el = article;
    if (entry.status === 'idle') loadCard(entry);
  });

  evidenceBody.scrollTop = keepScroll;
}

/* ------------------------------------------------------------------- asking */

/* Two idle limits. Before the first token the server is embedding and grading,
   which is slow but finite; after it, a 14B model can pause, but not for a
   minute. Whichever fires, the partial answer stays on screen. */
const IDLE_FIRST = 120000;
const IDLE_NEXT = 60000;

function setBusy(busy) {
  state.busy = busy;
  thread.setAttribute('aria-busy', String(busy));
  $('#send').hidden = busy;
  $('#stop').hidden = !busy;
}

function scheduleBody(handle, text) {
  handle.raw = text;
  if (handle.raf) return;
  handle.raf = requestAnimationFrame(() => {
    handle.raf = 0;
    const stick = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 140;
    handle.body.innerHTML = markdown(text);
    if (stick) scrollToBottom(false);
  });
}

/* Tokens arriving faster than a frame coalesce into one paint, and that pending
   frame must not outlive the answer: without this the settled, decorated body is
   overwritten a moment later by the partial text the frame was built from. */
function cancelRender(handle) {
  if (!handle || !handle.raf) return;
  cancelAnimationFrame(handle.raf);
  handle.raf = 0;
}

/* No `done` means no message_id on the server, so there is nothing to rate or
   correct. Copy stays: the partial text is still the student's to keep. */
function disableFeedback(handle) {
  $$('.thumb', handle.article).forEach((b) => { b.hidden = true; });
  $('.fix', handle.article).hidden = true;
}

function finishPartial(handle, text) {
  /* The tokens that did arrive are the server's words. They are kept, decorated
     and readable; what never arrived is not guessed at. No grade arrives with a
     broken stream either, so the badge goes -- a half answer has no verdict. */
  handle.raw = text;
  handle.note.hidden = true;
  handle.badge.hidden = true;
  $('.who', handle.article).hidden = true;
  if (text) decorate(handle.body, text, null);
}

function showError(article, failure, question) {
  const box = document.createElement('div');
  box.className = 'error';
  box.setAttribute('role', 'alert');
  const title = document.createElement('strong');
  title.textContent = failure.title;
  box.append(title);
  if (failure.detail) {
    const p = document.createElement('p');
    p.textContent = failure.detail;
    box.append(p);
  }
  if (failure.action && question) {
    const acts = document.createElement('div');
    acts.className = 'acts';
    const retry = document.createElement('button');
    retry.type = 'button';
    retry.className = 'link';
    retry.textContent = failure.action === 'fresh'
      ? 'Start a new conversation and ask again'
      : 'Ask again';
    retry.addEventListener('click', () => {
      /* The failed answer goes; the question stays, because it is either already
         on the server or about to be sent with it. ask() reuses it rather than
         posting it twice. */
      article.remove();
      if (failure.action === 'fresh') {
        state.chatId = null;
        $('#chat-title').textContent = 'New question';
        loadChats();
      }
      ask(question, { keepTurn: true });
    });
    acts.append(retry);
    box.append(acts);
  }
  article.append(box);
  announce(`${failure.title}. ${failure.detail || ''}`.trim());
}

async function ask(question, options = {}) {
  if (state.busy || !question.trim()) return;
  setBusy(true);
  const inner = ensureInner();
  $('.welcome', inner)?.remove();
  if (!options.keepTurn) addUser(question);   // a retry reuses the question already shown
  scrollToBottom(true);
  const handle = addAnswer();
  handle.note.hidden = false;
  handle.note.classList.remove('still');
  handle.note.textContent = 'Retrieving the papers…';

  const controller = new AbortController();
  state.controller = controller;
  state.abortReason = null;
  let idleTimer = 0;
  const armIdle = (ms) => {
    clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      state.abortReason = 'stall';
      controller.abort();
    }, ms);
  };
  armIdle(IDLE_FIRST);

  let text = '';
  let sawToken = false;
  let sawStart = false;
  let done = null;
  let failure = null;
  let stopped = false;
  let title = question.length > 56 ? `${question.slice(0, 56)}…` : question;

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question, subject: state.subject, chat_id: state.chatId,
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      const message = await detailOf(response);
      const map = {
        503: { title: 'The model is not available', action: 'retry' },
        404: { title: 'That conversation is gone', action: 'fresh' },
        409: { title: 'That conversation is a different subject', action: 'fresh' },
        422: { title: 'That question could not be sent', action: null },
      };
      const kind = map[response.status]
        || { title: 'The server refused the question', action: 'retry' };
      throw { title: kind.title, detail: message, action: kind.action };
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    for (;;) {
      const { done: eof, value } = await reader.read();
      if (eof) break;
      buffer += decoder.decode(value, { stream: true });
      // SSE frames are separated by a blank line; a frame can arrive in pieces.
      let split;
      while ((split = buffer.indexOf('\n\n')) !== -1) {
        const frame = buffer.slice(0, split);
        buffer = buffer.slice(split + 2);
        const name = (frame.match(/^event:\s*(.+)$/m) || [])[1];
        const data = frame.split('\n').filter((l) => l.startsWith('data:'))
          .map((l) => l.slice(5).replace(/^ /, '')).join('\n');
        if (!name || !data) continue;
        let payload;
        try {
          payload = JSON.parse(data);
        } catch {
          throw {
            title: 'The reply could not be read',
            detail: 'The server sent something this screen does not understand.',
            action: null,
          };
        }

        if (name === 'start') {
          sawStart = true;
          state.chatId = payload.chat_id;
          title = question.length > 56 ? `${question.slice(0, 56)}…` : question;
          armIdle(IDLE_FIRST);
        } else if (name === 'token') {
          sawToken = true;
          text += payload;
          handle.note.textContent = 'Writing…';
          armIdle(IDLE_NEXT);
          scheduleBody(handle, text);
        } else if (name === 'error') {
          failure = {
            title: 'The answer could not be generated',
            detail: payload.message || '',
            action: null,
          };
        } else if (name === 'done') {
          done = payload;
        }
      }
      if (done || failure) break;
    }
  } catch (error) {
    if (error && error.name === 'AbortError') {
      if (state.abortReason === 'stall') {
        failure = {
          title: 'The model went quiet',
          detail: `Nothing arrived for ${Math.round((sawToken ? IDLE_NEXT : IDLE_FIRST) / 1000)} `
            + 'seconds, so the answer was stopped. Everything that arrived is kept above.',
          action: null,
        };
      } else {
        stopped = true;
      }
    } else if (error && error.title) {
      failure = error;
    } else {
      failure = {
        title: 'The server did not answer',
        detail: 'The connection to biobot failed before any of the answer arrived.',
        action: 'retry',
      };
    }
  } finally {
    clearTimeout(idleTimer);
    state.controller = null;
  }

  /* ---- whatever happened, the screen settles into one honest state */

  cancelRender(handle);

  if (done) {
    const answerText = done.text || text;
    handle.raw = answerText;
    handle.note.hidden = true;
    decorate(handle.body, answerText, done.chunk_ids);
    setBadge(handle, done.coverage, done.coverage_label);
    renderVerdict(handle, {
      coverage: done.coverage,
      top: done.top_similarity,
      measured: done.thresholds_measured_on,
    });
    if (done.used_correction) $('.tag.correction', handle.article).hidden = false;
    if (done.computed && done.computed.length) {
      handle.computed.textContent = `Arithmetic done in Python: ${done.computed.join('; ')}`;
      handle.computed.hidden = false;
    }
    setCitations(handle, done.chunk_ids, done.citations);
    wireFeedback(handle.article, done.message_id);
    setEvidence(handle.article, done.chunk_ids, done.citations);
    $('#chat-title').textContent = title;
    announce(`Answer finished. ${done.coverage_label}.`);
    if (done.chunk_ids.length && wideEnough.matches && !state.evUserClosed) openEvidence();
  } else if (stopped) {
    disableFeedback(handle);
    if (text) {
      finishPartial(handle, text);
      handle.note.hidden = false;
      handle.note.classList.add('still');
      handle.note.textContent = 'Stopped. This is everything that arrived.';
    } else {
      handle.note.hidden = false;
      handle.note.classList.add('still');
      handle.note.textContent = 'Stopped before any of the answer arrived.';
      handle.badge.hidden = true;
      $('.who', handle.article).hidden = true;
    }
    announce('Stopped.');
  } else {
    const actual = failure || {
      title: 'The connection dropped',
      detail: 'The answer stopped part-way. Everything that arrived is kept above.',
      action: null,
    };
    disableFeedback(handle);
    if (text) finishPartial(handle, text);
    else {
      handle.note.hidden = true;
      handle.badge.hidden = true;
      $('.who', handle.article).hidden = true;
    }
    showError(handle.article, actual, question);
  }

  setBusy(false);
  if (sawStart || done) {
    $('#chat-title').textContent = title;
    loadChats();
  }
  if (!state.busy && window.matchMedia('(pointer: fine)').matches) {
    $('#question').focus({ preventScroll: true });
  }
}

/* ------------------------------------------------------------------- chrome */

function setCorpus() {
  $('#corpus').textContent = `${state.subject} · ${CORPUS[state.subject]}`;
}

function syncSubjectButtons() {
  $$('#subjects button').forEach((b) => {
    const on = b.dataset.subject === state.subject;
    b.classList.toggle('on', on);
    b.setAttribute('aria-checked', String(on));
  });
}

function newConversation() {
  state.chatId = null;
  $('#chat-title').textContent = 'New question';
  clearThread();
  clearEvidence();
  renderChatList();
}

$('#new-chat').addEventListener('click', () => {
  newConversation();
  $('#question').focus();
});

/* The subject is the retrieval filter, so a new subject is a new conversation:
   answering from the wrong corpus is not a near miss. */
$('#subjects').addEventListener('click', (click) => {
  const button = click.target.closest('button[data-subject]');
  if (!button || button.dataset.subject === state.subject) return;
  state.subject = button.dataset.subject;
  state.chatId = null;
  save('biobot.subject', state.subject);
  syncSubjectButtons();
  setCorpus();
  $('#chat-title').textContent = 'New question';
  clearThread();
  clearEvidence();
  renderChatList();
  announce(`${SUBJECT_WORD[state.subject]} selected. New conversation.`);
});

/* --------------------------------------------------------------- composer */

const box = $('#question');

function syncCount() {
  const count = $('#count');
  const length = box.value.length;
  if (length < 3600) {
    count.hidden = true;
  } else {
    count.hidden = false;
    count.textContent = `${length} / 4000`;
    count.className = `char-count${length >= 4000 ? ' full' : ' near'}`;
  }
}

function autosize() {
  box.style.height = 'auto';
  box.style.height = `${Math.min(box.scrollHeight, 190)}px`;
}

$('#composer').addEventListener('submit', (submit) => {
  submit.preventDefault();
  if (state.busy) return;
  const question = box.value.trim();
  if (!question) return;
  box.value = '';
  box.style.height = 'auto';
  syncCount();
  ask(question);
});

box.addEventListener('input', () => { autosize(); syncCount(); });

box.addEventListener('keydown', (key) => {
  if (key.key === 'Enter' && !key.shiftKey) {
    key.preventDefault();
    $('#composer').requestSubmit();
  }
});

/* Stop keeps whatever arrived: the abort reason tells ask() a student pressed
   it rather than the stream dying. */
$('#stop').addEventListener('click', () => {
  if (!state.controller) return;
  state.abortReason = 'user';
  state.controller.abort();
});

/* ------------------------------------------------------- thread delegation */

$('#thread').addEventListener('click', (click) => {
  const example = click.target.closest('.examples button');
  if (example) {
    box.value = example.textContent;
    autosize();
    syncCount();
    $('#composer').requestSubmit();
    return;
  }
  const cite = click.target.closest('.cite-link');
  if (cite) {
    const article = cite.closest('.msg.assistant');
    if (article) showEvidence(article, Number(cite.dataset.n) - 1);
  }
});

/* ---------------------------------------------------------------- sidebar */

const desktopSide = () => window.innerWidth >= 880;

function closeMobileSidebar() {
  if (!app.classList.contains('side-mobile-open')) return;
  app.classList.remove('side-mobile-open');
  $('#menu').setAttribute('aria-expanded', 'false');
  syncScrim();
}

$('#menu').addEventListener('click', () => {
  if (desktopSide()) {
    const hidden = app.classList.toggle('side-hidden');
    save('biobot.side', hidden ? 'hidden' : 'shown');
    $('#menu').setAttribute('aria-expanded', String(!hidden));
    $('#menu').setAttribute('aria-label', hidden ? 'Show the sidebar' : 'Hide the sidebar');
  } else {
    const open = app.classList.toggle('side-mobile-open');
    $('#menu').setAttribute('aria-expanded', String(open));
    $('#menu').setAttribute('aria-label', open ? 'Close the sidebar' : 'Open the sidebar');
    syncScrim();
    if (open) $('#new-chat').focus();
  }
});

window.addEventListener('resize', () => {
  if (desktopSide()) closeMobileSidebar();
  syncScrim();
});

scrim.addEventListener('click', () => {
  if (app.classList.contains('side-mobile-open')) closeMobileSidebar();
  else if (state.evOpen) closeEvidence(true);
});

document.addEventListener('keydown', (key) => {
  if (key.key !== 'Escape') return;
  if ($('#settings').open) return;                 // the dialog closes itself
  if (app.classList.contains('side-mobile-open')) { closeMobileSidebar(); return; }
  if (state.evOpen) closeEvidence(true);
});

wideDock.addEventListener('change', syncScrim);

$('#toggle-evidence').addEventListener('click', () => {
  if (state.evOpen) closeEvidence(true);
  else if (state.evOwner) showEvidence(state.evOwner, state.evFocus);
});

$('#close-evidence').addEventListener('click', () => closeEvidence(true));

/* ----------------------------------------------------------------- theme */

function setTheme(next) {
  document.documentElement.dataset.theme = next;
  $$('#theme-group button').forEach((b) => {
    b.setAttribute('aria-checked', String(b.dataset.value === next));
  });
  const label = `Colour scheme: ${THEME_WORDS[next]}`;
  const button = $('#theme');
  button.setAttribute('aria-label', label);
  button.title = label;
}

$('#theme').addEventListener('click', () => {
  const now = document.documentElement.dataset.theme;
  const next = now === 'dark' ? 'light' : now === 'light' ? 'auto' : 'dark';
  setTheme(next);
  save('biobot.theme', next);
});

$('#theme-group').addEventListener('click', (click) => {
  const button = click.target.closest('button[data-value]');
  if (!button) return;
  setTheme(button.dataset.value);
  save('biobot.theme', button.dataset.value);
});

/* ------------------------------------------------------------- history */

async function loadChats() {
  try {
    state.chats = await api('/chats');
  } catch {
    state.chats = null;      // the list is a convenience; asking still works
  }
  renderChatList();
}

function renderChatList() {
  const list = $('#chat-list');
  list.innerHTML = '';
  if (!state.chats) {
    list.innerHTML = '<p class="empty">The conversations could not be loaded.</p>';
    return;
  }
  const query = $('#chat-search').value.trim().toLowerCase();
  const chats = state.chats.filter((c) => !query || c.title.toLowerCase().includes(query));
  if (!chats.length) {
    list.innerHTML = `<p class="empty">${query
      ? 'No conversation matches that search.'
      : 'No conversations yet. Ask a question to start one.'}</p>`;
    return;
  }
  GROUPS.forEach((group) => {
    const rows = chats.filter((c) => groupFor(c.updated_at) === group);
    if (!rows.length) return;
    const section = document.createElement('div');
    section.className = 'group';
    const heading = document.createElement('h3');
    heading.textContent = group;
    section.append(heading);
    rows.forEach((chat) => section.append(chatRow(chat)));
    list.append(section);
  });
}

function chatRow(chat) {
  const row = document.createElement('div');
  row.className = 'chat-row';
  row.dataset.id = String(chat.id);
  if (chat.id === state.chatId) row.classList.add('on');

  const open = document.createElement('button');
  open.type = 'button';
  open.className = 'chat-open';
  open.title = `${chat.title} · ${chat.messages} message${chat.messages === 1 ? '' : 's'}`;
  const title = document.createElement('span');
  title.className = 't';
  title.textContent = chat.title;
  const meta = document.createElement('span');
  meta.className = 'm';
  meta.textContent = `${CORPUS[chat.subject] || chat.subject} · ${when(chat.updated_at)}`;
  open.append(title, meta);
  open.addEventListener('click', () => openChat(chat.id));

  const remove = document.createElement('button');
  remove.type = 'button';
  remove.className = 'chat-del';
  remove.setAttribute('aria-label', `Delete conversation: ${chat.title}`);
  remove.innerHTML = '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" '
    + 'stroke="currentColor" stroke-width="1.4" stroke-linecap="round" '
    + 'stroke-linejoin="round" aria-hidden="true"><path d="M3 4.5h10M6.5 4.5V3.3h3v1.2"/>'
    + '<path d="M4.6 4.5l.6 8.2h5.6l.6-8.2M6.9 6.8v3.8M9.1 6.8v3.8"/></svg>';
  remove.addEventListener('click', () => confirmDelete(row, chat));

  row.append(open, remove);
  return row;
}

/* Two steps, because a conversation is the only copy of what was asked. */
function confirmDelete(row, chat) {
  row.innerHTML = '';
  row.classList.add('confirming');
  const box = document.createElement('div');
  box.className = 'chat-confirm';
  const question = document.createElement('span');
  question.className = 'q';
  question.textContent = 'Delete?';
  const yes = document.createElement('button');
  yes.type = 'button';
  yes.className = 'yes';
  yes.textContent = 'Delete';
  const no = document.createElement('button');
  no.type = 'button';
  no.className = 'no';
  no.textContent = 'Cancel';
  no.addEventListener('click', renderChatList);

  yes.addEventListener('click', async () => {
    yes.disabled = true;
    yes.textContent = 'Deleting…';
    try {
      await api(`/chats/${chat.id}`, { method: 'DELETE' });
      if (state.chatId === chat.id) newConversation();
      announce('Conversation deleted.');
      await loadChats();
    } catch (error) {
      yes.disabled = false;
      yes.textContent = 'Delete';
      question.textContent = `Could not delete: ${error.message}`;
      announce(`Could not delete that conversation: ${error.message}`);
    }
  });

  box.append(question, yes, no);
  row.append(box);
  yes.focus();
}

$('#chat-search').addEventListener('input', renderChatList);

async function openChat(chatId) {
  const inner = ensureInner();
  inner.innerHTML = '';
  for (let i = 0; i < 2; i += 1) {
    const sk = document.createElement('div');
    sk.className = 'sk-msg';
    sk.innerHTML = '<span class="skeleton"></span><span class="skeleton"></span>'
      + '<span class="skeleton"></span><span class="skeleton"></span>';
    inner.append(sk);
  }
  thread.scrollTop = 0;
  try {
    const chat = await api(`/chats/${chatId}`);
    state.chatId = chat.id;
    /* The chat's subject is the corpus its history was graded against, so the
       picker follows it -- otherwise the next question would be a 409. */
    if (chat.subject !== state.subject && CORPUS[chat.subject]) {
      state.subject = chat.subject;
      save('biobot.subject', state.subject);
      syncSubjectButtons();
      setCorpus();
    }
    $('#chat-title').textContent = chat.title;
    clearEvidence();
    renderChatList();
    closeMobileSidebar();
    if (!chat.messages.length) {
      newConversation();
      state.chatId = chat.id;
      return;
    }
    inner.innerHTML = '';
    chat.messages.forEach((message) => {
      if (message.role === 'user') {
        addUser(message.content);
        return;
      }
      const handle = addAnswer();
      handle.raw = message.content;
      handle.note.hidden = true;
      decorate(handle.body, message.content, message.chunk_ids);
      if (message.coverage) {
        setBadge(handle, message.coverage, COVERAGE_WORD[message.coverage]);
        renderVerdict(handle, {
          coverage: message.coverage,
          top: Number(message.top_similarity) || 0,
          /* From the server, not from here: the screen must not decide which
             subject the thresholds were measured on. */
          measured: state.status ? state.status.thresholds_measured_on : null,
        });
      } else {
        handle.badge.hidden = true;
      }
      if (message.chunk_ids.length) {
        setCitations(handle, message.chunk_ids, message.chunk_ids);
        setEvidence(handle.article, message.chunk_ids, message.chunk_ids);
        prefetchSources(message.chunk_ids);
      }
      if (message.rating) {
        const thumb = $(`.thumb.${message.rating}`, handle.article);
        if (thumb) thumb.setAttribute('aria-pressed', 'true');
      }
      wireFeedback(handle.article, message.id);
    });
    thread.scrollTop = 0;
    announce(`Opened ${chat.title}.`);
  } catch (error) {
    inner.innerHTML = '';
    const box = document.createElement('div');
    box.className = 'error';
    box.setAttribute('role', 'alert');
    const title = document.createElement('strong');
    title.textContent = 'That conversation could not be opened';
    const detail = document.createElement('p');
    detail.textContent = error.message;
    box.append(title, detail);
    inner.append(box);
  }
}

/* History messages carry chunk ids, not citation labels; the labels come from
   the source cards, fetched in the background and cached for the rail. */
async function prefetchSources(chunkIds) {
  const missing = chunkIds.filter((id) => !state.cards.has(id));
  for (const id of missing) {
    try {
      const card = await api(`/sources/${encodeURIComponent(id)}`);
      state.cards.set(id, card);
    } catch { /* the chip keeps its id; the rail will say why on open */ }
  }
  $$('.cite-chip[data-chunk]').forEach((chip) => {
    const card = state.cards.get(chip.dataset.chunk);
    if (card) {
      $('.lbl', chip).textContent = card.citation;
      chip.title = card.citation;
      chip.classList.remove('miss');
    }
  });
}

/* ---------------------------------------------------------------- status */

function factList(dl, rows) {
  dl.innerHTML = '';
  rows.forEach(([term, value, tone]) => {
    const wrap = document.createElement('div');
    const dt = document.createElement('dt');
    dt.textContent = term;
    const dd = document.createElement('dd');
    dd.textContent = value;
    if (tone) dd.className = tone;
    wrap.append(dt, dd);
    dl.append(wrap);
  });
}

function renderStatus() {
  const panel = $('#status');
  const status = state.status;
  if (!status) {
    panel.innerHTML = '<p class="status-loading">The store could not be reached.</p>';
    return;
  }
  const rows = [];
  if (!status.ollama_ready) rows.push(['Model', 'not answering', 'bad']);
  else rows.push(['Model', status.ollama_model, 'ok']);
  rows.push(['Chunks', status.chunks.toLocaleString(), status.chunks ? '' : 'warn']);
  rows.push(['Thresholds', `${status.sim_strong.toFixed(2)} / ${status.sim_weak.toFixed(2)}`, '']);
  rows.push(['Saved fixes', status.auto_approve ? 'used at once' : 'need approval', '']);
  panel.innerHTML = '<dl class="stat"></dl>';
  factList($('dl', panel), rows);

  const notes = [];
  if (!status.ollama_ready) {
    notes.push(status.ollama_error || 'Ollama is not reachable, so answers are unavailable.');
  }
  if (status.chunks === 0) {
    notes.push('No papers are indexed. Every question grades "no match" until you run '
      + '`biobot ingest`.');
  }
  notes.forEach((text) => {
    const p = document.createElement('p');
    p.className = 'note alert';
    p.textContent = text;
    panel.append(p);
  });

  /* A verdict drawn before the thresholds arrived gets its ticks now. */
  if (state.lastVerdict) renderVerdict(state.lastVerdict.handle, state.lastVerdict.info);
}

async function loadStatus() {
  try {
    state.status = await api('/status');
  } catch {
    state.status = null;
  }
  renderStatus();
  renderNotices();
}

/* -------------------------------------------------------------- settings */

const settings = $('#settings');

function renderQueue(list, items, pending) {
  list.innerHTML = '';
  if (!items.length) {
    const empty = document.createElement('li');
    empty.className = 'empty';
    empty.textContent = pending ? 'Nothing is waiting for approval.'
      : 'No saved fix has been approved yet.';
    list.append(empty);
    return;
  }
  items.forEach((item) => {
    const row = document.createElement('li');
    const text = document.createElement('span');
    text.className = 'qtext';
    text.textContent = item.text.length > 220 ? `${item.text.slice(0, 220)}…` : item.text;
    const meta = document.createElement('span');
    meta.className = 'qmeta';
    meta.textContent = `${item.subject} · ${item.question.slice(0, 70)}`
      + `${item.question.length > 70 ? '…' : ''} · ${new Date(item.created_at).toLocaleDateString()}`;
    text.append(meta);
    row.append(text);

    if (pending) {
      const approve = document.createElement('button');
      approve.type = 'button';
      approve.className = 'approve';
      approve.textContent = 'Approve';
      approve.addEventListener('click', async () => {
        approve.disabled = true;
        approve.textContent = 'Approving…';
        try {
          await api(`/admin/corrections/${item.id}/approve`, { method: 'POST' });
          announce('Fix approved and indexed.');
          await fillCorrections();
          loadStatus();
        } catch (error) {
          approve.disabled = false;
          approve.textContent = 'Try again';
          approve.title = error.message;
          const failed = document.createElement('span');
          failed.className = 'failed';
          failed.textContent = `Not approved: ${error.message}`;
          row.append(failed);
          announce(`The fix could not be approved: ${error.message}`);
        }
      });
      row.append(approve);
    } else {
      const done = document.createElement('span');
      done.className = 'done';
      done.textContent = 'in the store';
      row.append(done);
    }
    list.append(row);
  });
}

async function fillCorrections() {
  const [pending, approved] = await Promise.all([
    api('/admin/corrections?status=pending').catch(() => null),
    api('/admin/corrections?status=approved').catch(() => null),
  ]);
  renderQueue($('#pending-list'), pending || [], true);
  renderQueue($('#approved-list'), approved || [], false);
  if (!pending) $('#pending-list').innerHTML = '<li class="empty">The queue could not be loaded.</li>';
}

async function fillSettings() {
  const status = await api('/status').catch(() => null);
  if (status) {
    state.status = status;
    renderStatus();
    renderNotices();
  }
  const s = state.status;
  if (!s) {
    factList($('#set-store'), [['Status', 'the server could not be reached', 'bad']]);
    factList($('#set-model'), []);
    factList($('#set-retrieval'), []);
    $('#set-store-note').textContent = '';
    $('#set-model-note').hidden = true;
    return;
  }
  factList($('#set-store'), [
    ['Collection', s.collection],
    ['Chunks', s.chunks.toLocaleString(), s.chunks ? '' : 'warn'],
    ['Embedding model', s.embed_model],
    ['Saved fixes', s.auto_approve ? 'approved on save' : 'need approval'],
  ]);
  $('#set-store-note').textContent = s.chunks === 0
    ? 'The store is empty. Put papers in data/raw/<subject>/ and run `biobot ingest`.'
    : '';
  factList($('#set-model'), [
    ['Ollama model', s.ollama_model],
    ['Ollama', s.ollama_ready ? 'answering' : 'not answering', s.ollama_ready ? 'ok' : 'bad'],
  ]);
  const modelNote = $('#set-model-note');
  modelNote.hidden = s.ollama_ready;
  modelNote.textContent = s.ollama_error || '';
  factList($('#set-retrieval'), [
    ['Close match at', s.sim_strong.toFixed(2)],
    ['Loose match at', s.sim_weak.toFixed(2)],
    ['Sources per answer', String(s.top_k)],
  ]);
  $('#set-fixes-note').textContent = s.auto_approve
    ? 'Auto-approve is on: a fix you save is indexed at once and the next question on '
      + 'that topic uses it first.'
    : 'A fix you write is saved as pending and joins the store only once it is approved.';
}

$('#open-settings').addEventListener('click', async () => {
  if (!settings.open) settings.showModal();
  fillSettings();
  fillCorrections();
});

$('#close-settings').addEventListener('click', () => settings.close());

settings.addEventListener('click', (click) => {
  if (click.target === settings) settings.close();   // the backdrop
});

/* -------------------------------------------------------------------- boot */

(function start() {
  const theme = localStorage.getItem('biobot.theme');
  setTheme(theme && THEME_WORDS[theme] ? theme : 'auto');
  if (!CORPUS[state.subject]) state.subject = 'biology';
  syncSubjectButtons();
  setCorpus();
  if (desktopSide() && localStorage.getItem('biobot.side') === 'hidden') {
    app.classList.add('side-hidden');
    $('#menu').setAttribute('aria-expanded', 'false');
    $('#menu').setAttribute('aria-label', 'Show the sidebar');
  }
  clearThread();
  loadChats();
  loadStatus();
  syncScrim();
  /* A phone that opens with the keyboard already up cannot read the welcome
     screen, so the question box only takes focus where there is a pointer. */
  if (window.matchMedia('(pointer: fine)').matches) box.focus();
}());

