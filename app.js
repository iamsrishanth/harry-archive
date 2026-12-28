/* Renders the private archive from messages.js. No network requests. */
(function () {
  'use strict';
  const DATA = window.ARCHIVE;
  if (!DATA) return;

  const thread = document.getElementById('thread');
  const empty = document.getElementById('empty-state');
  const search = document.getElementById('search');
  const mediaOnly = document.getElementById('media-only');
  const visibleCount = document.getElementById('visible-count');
  const galleryGrid = document.getElementById('gallery-grid');
  const galleryCount = document.getElementById('gallery-count');
  const galleryHeadingCount = document.getElementById('gallery-heading-count');
  const dayLinks = document.getElementById('day-links');
  let sender = 'all';
  let query = '';

  const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const nameOf = (s) => (s === 'left' ? 'Harry' : s === 'right' ? 'Tanvi' : '');
  const isNotice = (m) => m.speaker === 'time' || m.speaker === 'day';
  const isMedia = (m) => !isNotice(m) && m.kind && m.kind !== 'text' && m.kind !== 'sticker';
  const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many);

  function bubbleBody(m) {
    if (m.kind === 'text' || m.kind === 'sticker') {
      const emoji = m.kind === 'sticker' || /^[\p{Extended_Pictographic}\s]+$/u.test(m.text);
      return '<div class="bubble__text' + (emoji ? ' bubble__text--emoji' : '') + '">' + esc(m.text) + '</div>';
    }
    const mark = m.kind === 'reel' ? '▶' : m.kind === 'photo' ? '◫' : m.kind === 'audio' ? '♪' : m.kind === 'system' ? '⌁' : '◌';
    const label = m.kind === 'reel' ? 'Shared reel' : m.kind === 'photo' ? 'Shared photo' : m.kind === 'audio' ? 'Voice / audio' : m.kind === 'system' ? 'System note' : 'Shared item';
    if (m.thumb) {
      const ratio = m.thumbW && m.thumbH ? (m.thumbH / m.thumbW) : 1.2;
      const h = Math.round(Math.min(300, Math.max(110, 200 * Math.min(ratio, 1.6))));
      return '<figure class="shot shot--' + esc(m.kind) + '">' +
        '<img src="' + esc(m.thumb) + '" alt="' + esc(label + ': ' + m.text) + '" loading="lazy" width="200" height="' + h + '">' +
        '<figcaption><span class="shot__badge" aria-hidden="true">' + mark + '</span>' + esc(m.text) + '</figcaption></figure>';
    }
    return '<div class="media"><span class="media__mark" aria-hidden="true">' + mark + '</span><div class="media__body"><strong>' + label + '</strong><span>' + esc(m.text) + '</span></div></div>';
  }

  function messageHTML(m, lastSpeaker) {
    if (isNotice(m)) {
      return '<div class="notice"' + (m.anchor ? ' id="' + m.anchor + '"' : '') + '>' + esc(m.text) + '</div>';
    }
    const out = m.speaker === 'right';
    const grouped = lastSpeaker === m.speaker;
    const media = isMedia(m);
    const system = m.kind === 'system';
    const cls = ['msg', out ? 'msg--out' : 'msg--in', grouped ? 'msg--group' : 'msg--first'];
    return '<div class="' + cls.join(' ') + '" data-sender="' + m.speaker + '" data-media="' + (media ? '1' : '0') + '" data-text="' + esc((m.text + ' ' + (m.timeLabel || '')).toLowerCase()) + '">' +
      '<div class="msg__stack">' +
      '<div class="bubble' + (media ? ' bubble--media' : '') + (system ? ' bubble--system' : '') + '">' +
      bubbleBody(m) +
      (m.timeLabel ? '<div class="bubble__meta"><span>' + esc(m.timeLabel) + '</span></div>' : '') +
      '</div></div></div>';
  }

  function render() {
    const q = query.trim().toLowerCase();
    let shown = 0;
    let lastSpeaker = null;
    const parts = [];
    DATA.messages.forEach((m) => {
      if (isNotice(m)) {
        if (sender === 'all' && !mediaOnly.checked && (!q || m.text.toLowerCase().includes(q))) {
          parts.push(messageHTML(m, lastSpeaker));
          shown += 1;
        }
        return;
      }
      if (sender !== 'all' && m.speaker !== sender) return;
      if (mediaOnly.checked && !isMedia(m)) return;
      if (q && !(m.text + ' ' + (m.timeLabel || '')).toLowerCase().includes(q)) return;
      shown += 1;
      parts.push(messageHTML(m, lastSpeaker));
      lastSpeaker = m.speaker;
    });
    thread.innerHTML = parts.join('');
    empty.hidden = shown > 0;
    visibleCount.textContent = shown === DATA.total ? plural(DATA.total, 'message', 'messages') + ' in this archive' : 'Showing ' + shown + ' of ' + DATA.total;
  }

  function renderGallery() {
    const groups = DATA.gallery || [];
    const shots = [];
    groups.forEach((g) => (g.thumbs || []).forEach((t) => shots.push(t)));
    galleryCount.textContent = shots.length;
    galleryHeadingCount.textContent = shots.length ? String(shots.length).padStart(2, '0') : '';
    const bubbles = (DATA.gallery || []).reduce((n, g) => n + g.count, 0);
    galleryGrid.innerHTML =
      shots.map((t, i) =>
        '<button type="button" class="shot-tile" data-index="' + i + '" aria-label="Open image ' + (i + 1) + ' of ' + shots.length + ': ' + esc(t.caption) + '">' +
        '<img src="' + esc(t.src) + '" alt="" loading="lazy">' +
        '<span class="shot-tile__cap">' + esc(t.caption) + '</span></button>'
      ).join('') +
      (shots.length < bubbles
        ? '<p class="gallery__note">' + (bubbles - shots.length) + ' shared items had no visible preview (view-once photos, calls, or text-only cards).</p>'
        : '');
    const lightbox = document.getElementById('lightbox');
    const image = document.getElementById('lightbox-img');
    const caption = document.getElementById('lightbox-caption');
    let current = 0;
    const show = (i) => {
      current = (i + shots.length) % shots.length;
      const t = shots[current];
      image.src = t.src;
      image.alt = t.caption;
      caption.textContent = t.caption;
      document.getElementById('lightbox-count').textContent = (current + 1) + ' / ' + shots.length;
      lightbox.hidden = false;
      document.body.classList.add('has-overlay');
    };
    const hide = () => { lightbox.hidden = true; document.body.classList.remove('has-overlay'); };
    galleryGrid.querySelectorAll('.shot-tile').forEach((b) =>
      b.addEventListener('click', () => show(Number(b.dataset.index))));
    document.getElementById('lightbox-prev').addEventListener('click', () => show(current - 1));
    document.getElementById('lightbox-next').addEventListener('click', () => show(current + 1));
    document.getElementById('lightbox-close').addEventListener('click', hide);
    lightbox.addEventListener('click', (e) => { if (e.target === lightbox) hide(); });
    document.addEventListener('keydown', (e) => {
      if (lightbox.hidden) return;
      if (e.key === 'Escape') hide();
      if (e.key === 'ArrowLeft') show(current - 1);
      if (e.key === 'ArrowRight') show(current + 1);
    });
  }

  function setSender(value) {
    sender = value;
    document.querySelectorAll('.segmented [data-sender]').forEach((b) => {
      const on = b.dataset.sender === value;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', String(on));
    });
    render();
  }

  document.querySelectorAll('.segmented [data-sender]').forEach((b) => b.addEventListener('click', () => setSender(b.dataset.sender)));
  search.addEventListener('input', () => { query = search.value; render(); });
  mediaOnly.addEventListener('change', render);
  const reset = () => { search.value = ''; query = ''; mediaOnly.checked = false; setSender('all'); };
  document.getElementById('clear-filters').addEventListener('click', reset);
  document.getElementById('reset-empty').addEventListener('click', reset);
  document.addEventListener('keydown', (e) => { if (e.key === '/' && document.activeElement !== search) { e.preventDefault(); search.focus(); } });

  const marks = DATA.messages.filter(isNotice);
  dayLinks.innerHTML = marks.length
    ? marks.map((m) => '<a href="#' + m.anchor + '">' + esc(m.text) + '</a>').join('')
    : '<span class="day-links__none">No time marks were captured.</span>';

  document.getElementById('stat-messages').textContent = DATA.total.toLocaleString('en-GB');
  document.getElementById('stat-media').textContent = DATA.mediaTotal;
  document.getElementById('share-total').textContent = plural(DATA.total, 'message', 'messages');
  const h = Math.round((DATA.speakers.left / DATA.total) * 100);
  document.getElementById('harry-share').textContent = h + '%';
  document.getElementById('tanvi-share').textContent = (100 - h) + '%';
  document.getElementById('share-harry').style.width = h + '%';
  document.getElementById('share-tanvi').style.width = (100 - h) + '%';
  renderGallery();
  render();
})();
