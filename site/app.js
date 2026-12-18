const $ = (id) => document.getElementById(id);
const today = (value = new Date()) => new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit'
}).format(new Date(value));
const pretty = (value) => new Intl.DateTimeFormat('en-GB', {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Europe/London'
}).format(new Date(value));
const storage = {
  get(key, fallback) { try { return JSON.parse(localStorage.getItem('signal-desk:' + key)) ?? fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem('signal-desk:' + key, JSON.stringify(value)); } catch {} }
};
const safeURL = (value) => {
  try { const u = new URL(value); return u.protocol === 'https:' && !u.username && !u.password ? u.href : ''; } catch { return ''; }
};
function el(tag, copy, cls) {
  const node = document.createElement(tag);
  if (copy) node.textContent = copy;
  if (cls) node.className = cls;
  return node;
}
function external(label, url, cls) {
  const link = el('a', label, cls);
  link.href = safeURL(url);
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}
const defaults = {theme:'system',font:'serif',size:'17',spacing:'1.7',width:'64'};
const fonts = {serif:'Georgia, "Times New Roman", serif',sans:'var(--sans)',mono:'ui-monospace, SFMono-Regular, monospace'};
let prefs = {...defaults,...storage.get('prefs', {})};
function applyPrefs() {
  const root = document.documentElement;
  if (prefs.theme === 'system') delete root.dataset.theme;
  else root.dataset.theme = prefs.theme;
  root.style.setProperty('--reader-font', fonts[prefs.font] || fonts.serif);
  root.style.setProperty('--fs', prefs.size + 'px');
  root.style.setProperty('--leading', prefs.spacing);
  root.style.setProperty('--measure', prefs.width + 'ch');
  for (const key of Object.keys(defaults)) $(key).value = prefs[key];
  $('size-value').textContent = prefs.size + ' px';
}
for (const key of Object.keys(defaults)) $(key).addEventListener('input', (e) => {
  prefs[key] = e.target.value; applyPrefs(); storage.set('prefs', prefs);
});
$('reset-prefs').onclick = () => { prefs = {...defaults}; applyPrefs(); storage.set('prefs', prefs); };
applyPrefs();
const saved = new Set(storage.get('saved', []));
const snapshots = storage.get('saved-stories', {});
const read = new Set(storage.get('read', []));
const tabNames = {brief:'The briefing',all:'All stories',saved:'Saved stories'};
let view = 'brief', visible = 15, payload = {}, items = [], active;
const fields = ['query','topic','kind','source','period','order','coverage','unread'];
const original = {query:'',topic:'',kind:'',source:'',period:'0',order:'signal',coverage:''};
$('today').textContent = pretty(Date.now()).toUpperCase();
function makeMeta(story) {
  const meta = el('div', '', 'meta');
  meta.append(el('span', story.kind, 'pill'),el('span',story.topic),el('span',story.source),
    el('time',pretty(story.published)));
  meta.lastChild.dateTime = story.published;
  return meta;
}
function toggle(story) {
  if (saved.has(story.id)) { saved.delete(story.id); delete snapshots[story.id]; }
  else { saved.add(story.id); snapshots[story.id] = story; }
  storage.set('saved-stories',snapshots);
  storage.set('saved', [...saved]);
  if (active?.id === story.id) updateReaderSave();
  $('saved-count').textContent = saved.size;
}
function updateReaderSave() {
  const on = saved.has(active.id);
  $('reader-save').textContent = on ? 'Saved ✓' : 'Save';
  $('reader-save').setAttribute('aria-pressed', String(on));
}
function withSection(parent,title,content) {
  if (!content) return;
  parent.append(el('h3',title));
  for (const paragraph of content.trim().split(/\n{2,}/)) parent.append(el('p',paragraph));
}
function openStory(story) {
  active = story;
  read.add(story.id); storage.set('read',[...read]);
  const pane = $('reading');
  pane.replaceChildren(makeMeta(story),el('h2',story.title));
  if (story.origin === 'editorial') withSection(pane,'What you need to know',story.summary);
  else withSection(pane,'Source listing',story.origin === 'source-only' ? 'The original could not be verified. No summary has been written.' : 'This article has not been reviewed yet. The original is linked below.');
  withSection(pane,'Why it matters',story.why);
  withSection(pane,'What to do next',story.action);
  if (story.origin !== 'editorial' && story.excerpt) withSection(pane,'Brief publisher excerpt',story.excerpt);
  const links = el('div','','source-tools');
  links.append(external(story.kind === 'Discussion' ? 'Read the original ↗' : 'Read the full original ↗',story.url,'orig'));
  if (safeURL(story.discussion)) links.append(external('Community discussion ↗',story.discussion,'orig'));
  if (safeURL(story.related)) links.append(external('Technical reference ↗',story.related,'orig'));
  pane.append(links);
  if (story.fullText && safeURL(story.licenseUrl) && story.license) {
    const block = el('details');
    block.append(el('summary','Read the licensed full text'),external(story.license,story.licenseUrl,'orig'),el('p',story.fullText,'pasted'));
    pane.append(block);
  }
  const own = el('details');
  const input = el('textarea'); input.rows = 5; input.setAttribute('aria-label','Paste text you have access to');
  const preview = el('p','','pasted'); preview.hidden = true;
  const renderText = el('button','Read pasted text','button'); renderText.type = 'button';
  const reset = el('button','Clear text','linklike'); reset.type = 'button';
  renderText.onclick = () => { preview.textContent = input.value; preview.hidden = !input.value; input.hidden = !!input.value; renderText.hidden = !!input.value; };
  reset.onclick = () => { input.value = ''; input.hidden = false; renderText.hidden = false; preview.textContent = ''; preview.hidden = true; input.focus(); };
  own.append(el('summary','Read your own copy'),el('p','Paste text you have access to. It is not uploaded or saved.'),input,renderText,reset,preview);
  pane.append(own);
  updateReaderSave();
  $('reader').showModal();
  $('reader').scrollTop = 0;
}
function hasFilter() {
  return $('unread').checked || Object.entries(original).some(([id,value]) => $(id).value !== value);
}
function makeCard(story) {
  const card = el('article','','story');
  const main = el('div');
  const h3 = el('h3'); const btn = el('button',story.title,'headline');
  btn.type='button'; btn.dataset.open = story.id; btn.onclick=() => openStory(story); h3.append(btn);
  main.append(makeMeta(story),h3);
  if (story.origin === 'editorial') {
    const words = story.summary.split(/\s+/);
    const lede = story.lede || (words.length > 34 ? words.slice(0,34).join(' ').replace(/[,;:]$/, '') + '…' : story.summary);
    main.append(el('p',lede));
  }
  else {
    const p=el('p');
    const note = story.origin === 'source-only' ? 'Source not verified' : 'Not yet reviewed';
    p.append(el('span',note,'excerpt-label'));
    if (story.excerpt) p.append(document.createTextNode(' · ' + story.excerpt));
    main.append(p);
  }
  const side = el('div','','story-actions');
  const save = el('button',saved.has(story.id) ? '★' : '☆','button');
  save.type='button'; save.dataset.save = story.id;
  const sync = () => {
    const on = saved.has(story.id);
    save.textContent = on ? '★' : '☆';
    save.setAttribute('aria-label',(on ? 'Unsave ' : 'Save ') + story.title);
    save.setAttribute('aria-pressed',String(on));
  };
  sync(); save.onclick = () => { toggle(story); sync(); if(view === 'saved') render(); };
  side.append(save);
  if(read.has(story.id)) side.append(el('span','Read','read-label'));
  card.append(main,side);
  return card;
}
function render() {
  $('saved-count').textContent = saved.size;
  $('view-heading').textContent = tabNames[view];
  $('clear').hidden = !hasFilter();
  for (const button of document.querySelectorAll('[data-view]')) button.setAttribute('aria-pressed',String(button.dataset.view===view));
  const tokens = $('query').value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const cutoff = Number($('period').value);
  const catalogue = view === 'saved' ? [...new Map([...Object.values(snapshots),...items].map(s=>[s.id,s])).values()] : items;
  let filtered = catalogue.filter((s) =>
    (view !== 'brief' || s.brief) && (view !== 'saved' || saved.has(s.id)) &&
    (!$('coverage').value || (s.origin === 'editorial') === ($('coverage').value === 'reviewed')) &&
    (!$('topic').value || s.topic === $('topic').value) && (!$('kind').value || s.kind === $('kind').value) &&
    (!$('source').value || s.source === $('source').value) && (!$('unread').checked || !read.has(s.id)) &&
    (!cutoff || (cutoff === 1 ? today(s.published) === today() : Date.now()-new Date(s.published).valueOf() < cutoff*86400000)) &&
    tokens.every((t) => [s.title,s.summary,s.source,s.topic,s.kind,s.why,s.excerpt].join(' ').toLowerCase().includes(t))
  );
  filtered.sort((a,b) => ($('order').value === 'signal' ? b.score-a.score : 0) || b.published.localeCompare(a.published));
  $('result').textContent = filtered.length + (filtered.length === 1 ? ' story' : ' stories') + (view === 'brief' ? ' · source-checked reads from the past week' : ' · ' + filtered.filter(s=>s.origin==='editorial').length + ' reviewed');
  $('stories').replaceChildren(...filtered.slice(0,visible).map(makeCard));
  $('more').hidden = filtered.length <= visible;
  if (!filtered.length) $('stories').append(el('p', view === 'saved' && !saved.size ? 'Save a story with the star to read it later.' : 'No stories match. Try a different view or reset your filters.', 'empty'));
}
for (const field of fields) $(field).addEventListener('input',()=>{visible=15;render();});
for (const button of document.querySelectorAll('[data-view]')) button.onclick=()=>{view=button.dataset.view;visible=15;render();};
$('clear').onclick=()=>{
  for(const [id,v] of Object.entries(original)) $(id).value=v;
  $('unread').checked=false;visible=15;render();
};
$('more').onclick=()=>{visible+=15;render();};
$('settings').onclick=()=>$('prefs').showModal();
$('sources').onclick=()=>$('method').showModal();
$('reader-save').onclick=()=>toggle(active);
for (const button of document.querySelectorAll('[data-close]')) button.onclick=()=>$(button.dataset.close).close();
$('reader').addEventListener('close',()=>{
  const previous = active?.id; active=undefined; $('reading').replaceChildren();
  render();
  const originalButton = [...document.querySelectorAll('[data-open]')].find((button)=>button.dataset.open===previous);
  (originalButton || document.querySelector('[data-view][aria-pressed=true]'))?.focus({preventScroll:true});
});
async function load() {
  const response = await fetch('./data/feed.json',{cache:'no-cache'});
  if (!response.ok) throw new Error('feed unavailable');
  payload = await response.json();
  items = payload.stories.filter((story) => safeURL(story.url));
  for(const [field,key] of [['source','source'],['topic','topic']]) {
    for (const name of [...new Set([...items,...Object.values(snapshots)].map((s)=>s[key]))].sort()) $(field).append(new Option(name,name));
  }
  const when = payload.checkedAt;
  const degraded = payload.sources.filter((s)=>s.status==='unavailable').length;
  $('freshness').textContent = when ? 'Last checked ' + pretty(when) + (Date.now()-new Date(when).valueOf()>48*3600000 ? ' · update overdue' : '') + (degraded ? ' · ' + degraded + ' sources unavailable' : '')
    : 'Editor’s first edition · daily collection not yet confirmed';
  const m = $('method-content');
  m.append(el('h2','How stories earn a place'),
    el('p','The Brief favours first-party releases, changes that may require action, and useful engineering reads. All stories includes lower-ranked coverage. “Discussion” measures community attention, not correctness or adoption. Models, Shopify, developer tools and infrastructure receive extra weight. No requirement to fill a daily quota.'),
    el('p','The Brief only shows articles that have been read and written up with original context. All stories is the wider index, and labels what has not been reviewed or could not be verified. Short source excerpts are not summaries. Your saves and settings stay in this browser.'),
    external('Reading layout guidance: W3C WCAG ↗','https://www.w3.org/WAI/WCAG22/Understanding/visual-presentation','orig'),
    el('h3','Monitored sources'));
  const ul = el('ul');
  for(const s of payload.sources) {
    const li=el('li');
    li.append(external(s.name,s.home),document.createTextNode(' · ' + (s.status==='ok' ? 'checked' : s.status==='unavailable' ? 'unavailable on last run' : 'not yet checked')));
    ul.append(li);
  }
  m.append(ul);
  render();
}
load().catch(()=>{
  $('freshness').textContent='Could not load the feed. Reload to try again.';
  $('stories').replaceChildren(el('p','The story feed is temporarily unavailable.', 'empty'));
});
