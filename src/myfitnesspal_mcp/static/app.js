const el = id => document.getElementById(id);
let browserOpen = false;
let archiveData = null;
let actionPending = false;
let statusWorking = true;

function updateMutatingState() {
  for (const button of document.querySelectorAll('.mutating,.utility-mutating')) {
    button.disabled = statusWorking || actionPending;
  }
}

let today = '';
let earliest = '';
let selected = '';
let account;
let coverage = null;
let monthRequest = 0;
let dayRequest = 0;
let statusRequest = 0;
let lastChange = '';
let canSync = false;
let page = 'overview';

function dayDate(day) {
  return new Date(day + 'T12:00:00Z');
}

function formatDate(day, options) {
  return dayDate(day).toLocaleDateString('en-US', {timeZone: 'UTC', ...options});
}

function shiftMonth(amount) {
  const date = dayDate(selected);
  date.setUTCDate(1);
  date.setUTCMonth(date.getUTCMonth() + amount);
  return date.toISOString().slice(0, 10);
}

function renderSelection() {
  if (!selected) return;
  el('selection').textContent = formatDate(selected, {dateStyle: 'long'});
  const saved = coverage?.has(selected);
  el('availability').textContent = !coverage ? 'Coverage unavailable'
    : saved ? '✓ Nutrition saved' : 'No saved nutrition for this date.';
  el('fill').hidden = saved !== false || !canSync;
  el('view').hidden = page === 'archive' || !saved;
  for (const button of el('days').querySelectorAll('button')) {
    button.setAttribute('aria-pressed', String(button.dataset.day === selected));
  }
}

async function loadMonth() {
  const request = ++monthRequest;
  const month = selected.slice(0, 7);
  const first = dayDate(month + '-01');
  const count = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth()+1, 0)).getUTCDate();

  el('month').textContent = formatDate(selected, {year:'numeric', month:'long'});
  el('previous').disabled = month <= earliest.slice(0,7);
  el('next').disabled = month >= today.slice(0,7);
  el('retry').hidden = true;
  if (!coverage) {
    el('days').replaceChildren();
    el('coverage').textContent = 'Loading calendar…';
  }
  try {
    const response = await fetch('/api/archive/month?month=' + month, {cache:'no-store'});
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (request !== monthRequest) return;
    if (data.month !== month || !Array.isArray(data.days)) throw new Error();
    coverage = new Set(data.days);
    const grid = document.createDocumentFragment();
    let available = 0;
    for (let i = 0; i < first.getUTCDay(); i++) grid.append(document.createElement('span'));
    for (let i = 1; i <= count; i++) {
      const day = month + '-' + String(i).padStart(2,'0');
      const saved = coverage.has(day);
      const button = textElement('button', i, saved ? 'saved' : '');
      button.dataset.day = day;
      button.disabled = day > today || day < earliest;
      if (!button.disabled) available++;
      const label = button.disabled ? 'unavailable' : saved ? 'nutrition saved' : 'missing nutrition';
      button.setAttribute('aria-label', day + ', ' + label);
      if (day === today) button.setAttribute('aria-current','date');
      grid.append(button);
    }
    const focusDay = document.activeElement.dataset.day;
    el('days').replaceChildren(grid);
    if (focusDay) el('days').querySelector('[data-day="' + focusDay + '"]')?.focus({preventScroll:true});
    el('coverage').textContent = coverage.size + ' of ' + available + ' days saved';
  } catch {
    if (request !== monthRequest) return;
    coverage = null;
    el('days').replaceChildren();
    el('coverage').textContent = 'Could not read archive coverage.';
    el('retry').hidden = false;
  }
  renderSelection();
}

function selectDay(day) {
  if (!today) return;
  if (day < earliest) day = earliest;
  const changed = selected.slice(0,7) !== day.slice(0,7);
  selected = day;
  el('archive-date').value = day;
  el('track').hidden = true;
  if (changed) coverage = null;
  if (!coverage) loadMonth();
  renderSelection();
  if (page === 'archive') loadArchive(day);
}

function navigate() {
  const hash = location.hash || '#overview';
  const links = [...document.querySelectorAll('nav a')];
  page = hash === '#desktop-session' ? 'settings'
    : links.some(link => link.hash === hash) ? hash.slice(1) : 'overview';
  for (const link of links) {
    if (link.hash === '#' + page) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  el('dashboard').hidden = !['archive','overview'].includes(page);
  el('summary').hidden = page !== 'overview';
  el('viewer').hidden = page !== 'archive';
  el('job-panel').hidden = page !== 'jobs';
  el('log-panel').hidden = page !== 'activity';
  el('account').hidden = page !== 'settings';
  if (page !== 'settings') el('cookie').value = '';
  if (page !== 'archive') dayRequest++;
  el('message').textContent = '';
  if (selected && !el('dashboard').hidden) selectDay(selected);
  if (hash === '#desktop-session') el('desktop-username').focus();
  else if (page === 'settings' && browserOpen) el('finish').focus();
  else window.scrollTo(0, 0);
}

window.addEventListener('hashchange', navigate);
el('previous').onclick = () => selectDay(shiftMonth(-1));
el('next').onclick = () => selectDay(shiftMonth(1));
el('today').onclick = () => selectDay(today);
el('retry').onclick = loadMonth;
el('days').onclick = event => {
  if (event.target.dataset.day) selectDay(event.target.dataset.day);
};
el('view').onclick = () => { location.hash = 'archive'; };
el('connect').onclick = () => {
  location.hash = browserOpen ? 'settings' : 'desktop-session';
  navigate();
  if (browserOpen) el('finish').focus();
};
el('fill').onclick = async () => {
  const day = selected;
  if (await action('sync-range', {start: day, end: day, force:false}) && day === selected) {
    el('track').hidden = false;
  }
};

function renderStatus(s) {
  const changedAccount = account !== s.username;
  if (changedAccount) {
    account = s.username;
    dayRequest++;
    monthRequest++;
    archiveData = null;
    coverage = null;
    el('archive-result').hidden = true;
    el('archive-rich').replaceChildren();
    el('archive-raw').textContent = '';
  }
  canSync = s.connected && !s.reconnect_required && !s.browser_open;
  el('state').className = canSync ? '' : 'warning';
  el('state').textContent = s.reconnect_required ? 'Reconnect required' : s.connected ? '✓ Connected' : 'Disconnected';
  el('identity').textContent = s.username || 'No account selected';
  el('sync').hidden = !canSync;
  el('connect').hidden = canSync;
  el('connect').textContent = s.browser_open ? 'Resume sign-in' : s.reconnect_required ? 'Reconnect' : 'Connect account';
  const stamp = s.today?.retrieved_at;
  el('headline').textContent = s.browser_open ? 'Browser sign-in in progress'
    : !canSync ? 'Connect to sync your diary'
    : !stamp ? 'Today’s diary has yet to sync'
    : s.today.stale ? 'Today’s diary needs a refresh' : 'Today’s diary is up to date';
  el('freshness').textContent = stamp
    ? 'Last successful fetch · ' + new Date(stamp).toLocaleString(undefined, {dateStyle:'medium', timeStyle:'short'})
    : '';
  el('detail').textContent = s.busy ? 'Working · ' + s.busy : s.queued ? 'Request queued' : s.message || '';
  const activity = [...(s.activity || [])].reverse();
  const log = activity.map(item => new Date(item.time).toLocaleTimeString() + ' ' + item.message).join('\n') || 'No recent activity.';
  if (el('activity-log').textContent !== log) {
    el('activity-log').textContent = log;
    el('recent').replaceChildren();
    for (const item of activity.slice(0,3)) {
      const row = textElement('div',item.message);
      row.append(textElement('time',new Date(item.time).toLocaleTimeString()));
      el('recent').append(row);
    }
    if (!activity.length) el('recent').textContent = log;
  }
  const change = JSON.stringify([stamp, s.job?.processed, s.job?.state, s.job?.finished_at, s.server_date]);
  if (today !== s.server_date || changedAccount) {
    const followToday = !selected || selected === today || changedAccount;
    if (!today || el('range-end').value === today) el('range-end').value = s.server_date;
    today = s.server_date;
    earliest = new Date(dayDate(today).getTime() - 36500 * 86400000).toISOString().slice(0, 10);
    for (const input of document.querySelectorAll('input[type=date]')) {
      input.min = earliest;
      input.max = today;
    }
    coverage = null;
    selectDay(followToday ? today : selected);
    updateRangeCount();
  } else if (change !== lastChange) {
    loadMonth();
    if (page === 'archive') loadArchive(selected);
  }
  lastChange = change;
  renderSelection();
}

function inclusiveCount(start, end) {
  if (!start || !end) return null;
  const first = Date.parse(start + 'T00:00:00Z');
  const last = Date.parse(end + 'T00:00:00Z');
  return Number.isFinite(first) && Number.isFinite(last) && last >= first
    ? Math.round((last - first) / 86400000) + 1 : null;
}

function renderJob(job) {
  const panel = el('job');
  panel.hidden = !job;
  if (!job) return;
  el('job-progress').max = Math.max(job.total || 1, 1);
  el('job-progress').value = job.processed || 0;
  const current = job.current_day ? ` Current date: ${job.current_day}.` : '';
  el('job-detail').textContent =
    `${job.state}: ${job.processed}/${job.total} processed; ` +
    `${job.refreshed} refreshed, ${job.skipped} skipped, ${job.failed} failed.${current}`;
  el('cancel-utility').disabled = !['queued', 'running'].includes(job.state) || job.cancel_requested;
}

async function refresh() {
  const request = ++statusRequest;
  try {
    const response = await fetch('/api/status', {cache: 'no-store'});
    if (!response.ok) throw new Error('Cannot read server status.');
    const s = await response.json();
    if (request !== statusRequest) return;
    renderStatus(s);
    const renewal = s.session_renewal;
    const renewalMessage = {
      renewed: 'Session renewed',
      unconfirmed: 'Session renewal could not be confirmed',
      not_saved: 'Renewed session could not be saved'
    }[renewal?.status];
    el('session-renewal').hidden = !renewalMessage;
    if (renewalMessage) {
      el('session-renewal').textContent = `${renewalMessage} · ${new Date(renewal.checked_at).toLocaleString()}`;
    }
    renderJob(s.job);
    el('login').hidden = !s.browser_open;
    el('start').hidden = s.browser_open;
    if (s.browser_open !== browserOpen) {
      el('browser').src = s.browser_open
        ? '/browser/vnc.html?autoconnect=1&resize=scale&path=browser/websockify'
        : 'about:blank';
      browserOpen = s.browser_open;
    }
    statusWorking = Boolean(s.busy || s.queued);
    updateMutatingState();
  } catch (error) {
    if (request !== statusRequest) return;
    el('state').textContent = 'Status unavailable';
    el('headline').textContent = 'Cannot reach Local Sync';
    el('freshness').textContent = '';
    el('detail').textContent = 'Retrying…';
    statusWorking = true;
    updateMutatingState();
  }
}

async function action(name, data = {}) {
  if (actionPending) return false;
  actionPending = true;
  updateMutatingState();
  el('message').textContent = 'Sending request...';
  try {
    const response = await fetch(`/api/${name}`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-MFP-Request': '1'},
      body: JSON.stringify(data)
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || 'Request failed.');
    el('message').textContent = '';
    await refresh();
    return true;
  } catch (error) {
    el('message').textContent = error.message;
    return false;
  } finally {
    actionPending = false;
    updateMutatingState();
  }
}

function confirmRange(kind, start, end, force) {
  const days = inclusiveCount(start, end);
  if (days === null) {
    el('message').textContent = 'Choose a valid date range.';
    return false;
  }
  if (force || days > 365) {
    return confirm(
      `${kind} ${days} inclusive dates from ${start} through ${end}` +
      (force ? ', forcing every date' : '') + '?'
    );
  }
  return true;
}

function textElement(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function displayValue(value, unit = '') {
  return typeof value === 'number' ? `${value.toLocaleString()} ${unit}`.trim() : 'Missing';
}

function renderRich(payload) {
  const root = el('archive-rich');
  root.replaceChildren();
  if (!payload.found) {
    root.append(textElement('p', `No archived database record exists for ${payload.day}.`, 'empty'));
    return;
  }
  root.append(textElement('h3', payload.day));
  const sync = payload.sync || {};
  root.append(textElement(
    'p',
    `Archive status: ${sync.complete ? 'complete' : 'incomplete'}` +
      (sync.last_success_at ? ` · last successful retrieval ${new Date(sync.last_success_at).toLocaleString()}` : '')
  ));
  const data = payload.data || {};
  const nutrition = data.nutrition || {};
  const totals = nutrition.nutrients || {};
  const goals = nutrition.goals || {};
  root.append(textElement('h4', 'Nutrition'));
  const nutritionList = document.createElement('ul');
  for (const [label, key, unit] of [
    ['Calories', 'calories', 'kcal'], ['Protein', 'protein', 'g'],
    ['Carbohydrates', 'carbohydrates', 'g'], ['Fat', 'fat', 'g']
  ]) {
    // Older archives store daily totals only in the individual SQLite columns.
    const column = key === 'carbohydrates' ? 'carbs' : key;
    const total = totals[key] ?? totals[column] ?? nutrition[column];
    const target = goals[key] ?? goals[column] ?? (key === 'calories' ? nutrition.goal_calories : null);
    nutritionList.append(textElement('li',
      `${label}: ${displayValue(total, unit)} · target ${displayValue(target, unit)}`));
  }
  root.append(nutritionList);

  root.append(textElement('h4', 'Diary'));
  const diary = Array.isArray(data.diary) ? data.diary : [];
  if (!diary.length) {
    root.append(textElement('p', 'No food entries archived.', 'empty'));
  } else {
    const meals = new Map();
    for (const entry of diary) {
      const meal = entry.meal || 'Other';
      if (!meals.has(meal)) meals.set(meal, []);
      meals.get(meal).push(entry);
    }
    for (const [meal, entries] of meals) {
      root.append(textElement('h5', meal));
      const list = document.createElement('ul');
      for (const entry of entries) {
        const details = [
          entry.quantity == null ? null : `quantity ${entry.quantity}`,
          entry.serving_description || null,
          typeof entry.calories === 'number' ? `${entry.calories} kcal` : null,
          typeof entry.protein === 'number' ? `${entry.protein} g protein` : null,
          typeof entry.carbs === 'number' ? `${entry.carbs} g carbs` : null,
          typeof entry.fat === 'number' ? `${entry.fat} g fat` : null
        ].filter(Boolean);
        list.append(textElement('li', `${entry.name || 'Unnamed entry'}${details.length ? ' — ' + details.join(', ') : ''}`));
      }
      root.append(list);
    }
  }

  root.append(textElement('h4', 'Notes'));
  root.append(textElement('p', data.note || 'No diary note archived.', data.note ? '' : 'empty'));
  root.append(textElement('h4', 'Local feel'));
  root.append(textElement('p', data.feel || 'No local feel entry archived.', data.feel ? '' : 'empty'));
}

function setArchiveView(raw) {
  el('archive-raw').hidden = !raw;
  el('archive-rich').hidden = raw;
  el('show-raw').setAttribute('aria-pressed', String(raw));
  el('show-rich').setAttribute('aria-pressed', String(!raw));
}

async function loadArchive(day) {
  const request = ++dayRequest;
  el('archive-result').hidden = true;
  archiveData = null;
  try {
    const response = await fetch(`/api/archive/day?day=${encodeURIComponent(day)}`, {cache: 'no-store'});
    const body = await response.json();
    if (request !== dayRequest) return;
    if (!response.ok) throw new Error(body.error || 'Archive read failed.');
    archiveData = body;
    el('archive-result').hidden = false;
    el('archive-raw').textContent = JSON.stringify(body, null, 2);
    renderRich(body);
    setArchiveView(false);
  } catch (error) {
    if (request === dayRequest) el('message').textContent = error.message;
  }
}

for (const name of ['start', 'cancel', 'sync']) el(name).onclick = () => action(name);
el('finish').onclick = () => action('finish', {username: el('username').value.trim()});
el('desktop-session-form').onsubmit = async event => {
  event.preventDefault();
  if (actionPending || statusWorking) return;
  const tokenField = el('cookie');
  const feedback = el('desktop-feedback');
  const cookie = tokenField.value.trim();
  if (!cookie) {
    feedback.textContent = 'Enter your MyFitnessPal session token.';
    tokenField.focus();
    return;
  }
  tokenField.value = '';
  feedback.textContent = 'Submitting session…';
  const submitted = await action('paste', {cookie, username: el('desktop-username').value.trim()});
  feedback.textContent = submitted
    ? 'Session submitted. Check connection status for the result.'
    : 'Session could not be submitted. Check connection status and try again.';
};
el('disconnect').onclick = () => {
  if (confirm('Disconnect MyFitnessPal? Your archived data will be retained.')) {
    action('disconnect', {confirm: true});
  }
};
el('diary-repair-form').onsubmit = event => {
  event.preventDefault();
  const username = el('diary-username').value;
  if (!username || /[@/?#\\\s\x00-\x1f\x7f]/.test(username)) {
    el('message').textContent = 'Enter a MyFitnessPal username, not an email or URL.';
    return;
  }
  if (confirm(`Save ${username} as the diary username for this connected account?`)) {
    action('repair-diary-username', {username});
  }
};
el('cancel-utility').onclick = () => action('cancel-utility');

el('backfill-form').onsubmit = event => {
  event.preventDefault();
  const start = el('backfill-start').value;
  const force = el('backfill-force').checked;
  if (confirmRange('Backfill', start, today, force)) action('backfill', {start, force});
};
el('range-form').onsubmit = event => {
  event.preventDefault();
  const start = el('range-start').value;
  const end = el('range-end').value;
  const force = el('range-force').checked;
  if (confirmRange('Synchronize', start, end, force)) action('sync-range', {start, end, force});
};
function updateRangeCount() {
  const count = inclusiveCount(el('range-start').value, el('range-end').value);
  el('range-count').textContent = count === null ? '' : `${count} inclusive date${count === 1 ? '' : 's'}`;
}
el('range-start').onchange = updateRangeCount;
el('range-end').onchange = updateRangeCount;
el('archive-form').onsubmit = event => {
  event.preventDefault();
  selectDay(el('archive-date').value);
};
el('show-rich').onclick = () => setArchiveView(false);
el('show-raw').onclick = () => setArchiveView(true);
el('copy-json').onclick = async () => {
  if (!archiveData) return;
  try {
    await navigator.clipboard.writeText(JSON.stringify(archiveData, null, 2));
    el('message').textContent = 'Archive JSON copied.';
  } catch (_error) {
    el('message').textContent = 'Copy failed; select the Raw JSON text manually.';
  }
};

updateMutatingState();
navigate();
refresh();
setInterval(refresh, 2500);
