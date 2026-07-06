'use strict';

const socket = io();
let currentFolder = '';

document.querySelectorAll('.nav-item').forEach(item => {
  item.addEventListener('click', e => {
    e.preventDefault();
    const tab = item.dataset.tab;
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    item.classList.add('active');
    document.getElementById('tab-' + tab).classList.add('active');
    if (tab === 'files') browseFiles('');
    if (tab === 'tracked') loadTracked();
    if (tab === 'dashboard') loadStatus();
  });
});

socket.on('connect', () => loadStatus());

socket.on('log', data => {
  const container = document.getElementById('logContainer');
  const line = document.createElement('div');
  line.className = `log-line ${data.level || 'info'}`;
  line.innerHTML = `<span class="log-time">${data.time}</span><span class="log-msg">${escHtml(data.msg)}</span>`;
  container.appendChild(line);
  container.scrollTop = container.scrollHeight;
});

socket.on('job_update', data => {
  updateJobsList(data);
  if (data.status === 'done' || data.status === 'error') {
    toast(data.status === 'done' ? `✓ ${data.label} finished` : `✗ ${data.label} error`, data.status === 'done' ? 'success' : 'error');
    loadStatus();
  }
});

async function loadStatus() {
  const r = await fetch('/api/status');
  const d = await r.json();

  const badge = document.getElementById('cookieBadge');
  if (badge) {
    badge.textContent = d.has_cookies ? '✓ Cookies set – Logged in' : '✗ No cookies set';
    badge.className = 'status-badge ' + (d.has_cookies ? 'ok' : 'missing');
  }

  document.getElementById('statFiles').textContent   = d.downloads.files.toLocaleString();
  document.getElementById('statSize').textContent    = d.downloads.size_human;
  document.getElementById('statFolders').textContent = d.downloads.folders;
  document.getElementById('statTracked').textContent = (d.tracked?.accounts?.length || 0);

  updateLoopUI(d.loop_running);

  if (d.jobs && d.jobs.length) {
    d.jobs.slice(-10).reverse().forEach(j => updateJobsList(j));
  }
}

const jobMap = {};
function updateJobsList(job) {
  jobMap[job.id] = job;
  const container = document.getElementById('jobsList');
  const existing = document.getElementById('job-' + job.id);
  const el = existing || document.createElement('div');
  el.id = 'job-' + job.id;
  el.className = 'job-item';
  el.innerHTML = `
    <div class="job-dot ${job.status}"></div>
    <div class="job-label">${escHtml(job.label)}</div>
    <div class="job-status">${job.status}</div>
  `;
  if (!existing) {
    if (container.querySelector('.empty-state')) container.innerHTML = '';
    container.prepend(el);
  }
}

async function saveCookies() {
  const text = document.getElementById('cookieInput').value.trim();
  if (!text) return toast('Please paste cookies', 'error');
  const r = await fetch('/api/cookies', {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({cookies: text})
  });
  const d = await r.json();
  if (d.ok) { toast('Cookies saved ✓', 'success'); loadStatus(); }
  else toast('Error: ' + d.error, 'error');
}

async function clearCookies() {
  await fetch('/api/cookies/clear', {method:'POST'});
  toast('Cookies cleared', 'info');
  loadStatus();
}

async function downloadBookmarks() {
  const r = await fetch('/api/download/bookmarks', {method:'POST'});
  const d = await r.json();
  if (d.ok) toast('Bookmarks download started ▶', 'success');
  else toast('Error: ' + d.error, 'error');
}

async function downloadAccount() {
  const account = document.getElementById('accountInput').value.trim().replace('@','');
  const mode    = document.getElementById('accountMode').value;
  if (!account) return toast('Enter account', 'error');
  const r = await fetch('/api/download/account', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({account, mode})
  });
  const d = await r.json();
  if (d.ok) toast(`@${account} download started ▶`, 'success');
  else toast('Error: ' + d.error, 'error');
}

async function downloadUrl() {
  const url = document.getElementById('urlInput').value.trim();
  if (!url) return toast('Enter URL', 'error');
  const r = await fetch('/api/download/url', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({url})
  });
  const d = await r.json();
  if (d.ok) toast('URL download started ▶', 'success');
  else toast('Error: ' + d.error, 'error');
}

async function startLoop() {
  const interval = parseInt(document.getElementById('loopInterval').value) || 30;
  const bookmarks = document.getElementById('loopBookmarks').checked;

  const tracked = await (await fetch('/api/tracked')).json();
  tracked.bookmarks = bookmarks;
  await fetch('/api/tracked', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(tracked)
  });

  const r = await fetch('/api/loop/start', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({interval})
  });
  const d = await r.json();
  if (d.ok) { updateLoopUI(true); toast(`Loop started (every ${interval} min) ▶`, 'success'); }
  else toast('Error: ' + d.error, 'error');
}

async function stopLoop() {
  await fetch('/api/loop/stop', {method:'POST'});
  updateLoopUI(false);
  toast('Loop stopped ⏹', 'info');
}

function updateLoopUI(running) {
  const circle    = document.getElementById('loopCircle');
  const statusTxt = document.getElementById('loopStatusText');
  const startBtn  = document.getElementById('loopStartBtn');
  const stopBtn   = document.getElementById('loopStopBtn');
  const dot       = document.getElementById('loopDot');
  const label     = document.getElementById('loopLabel');

  if (running) {
    circle?.classList.add('running');
    if (statusTxt) { statusTxt.textContent = 'Running'; statusTxt.className = 'running'; }
    if (startBtn) startBtn.style.display = 'none';
    if (stopBtn)  stopBtn.style.display  = '';
    dot?.classList.add('active');
    if (label) label.textContent = 'Loop active';
  } else {
    circle?.classList.remove('running');
    if (statusTxt) { statusTxt.textContent = 'Inactive'; statusTxt.className = ''; }
    if (startBtn) startBtn.style.display = '';
    if (stopBtn)  stopBtn.style.display  = 'none';
    dot?.classList.remove('active');
    if (label) label.textContent = 'Loop inactive';
  }
}

async function loadTracked() {
  const tracked = await (await fetch('/api/tracked')).json();
  const list = document.getElementById('trackedList');
  if (!tracked.accounts || !tracked.accounts.length) {
    list.innerHTML = '<p class="empty-state">No tracked accounts. Add one above.</p>';
    return;
  }
  list.innerHTML = tracked.accounts.map(a => `
    <div class="tracked-item">
      <span class="tracked-name">@${escHtml(a)}</span>
      <div class="tracked-actions">
        <button class="btn btn-ghost btn-sm" onclick="downloadAccountDirect('${escHtml(a)}')">⬇ Load Now</button>
        <button class="btn btn-danger btn-sm" onclick="removeAccount('${escHtml(a)}')">✕</button>
      </div>
    </div>
  `).join('');
}

async function addAccount() {
  const input = document.getElementById('addAccountInput');
  const account = input.value.trim().replace('@','');
  if (!account) return toast('Enter account', 'error');
  const r = await fetch('/api/tracked/account/add', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({account})
  });
  const d = await r.json();
  if (d.ok) { input.value = ''; loadTracked(); loadStatus(); toast(`@${account} added`, 'success'); }
  else toast('Error: ' + d.error, 'error');
}

async function removeAccount(account) {
  await fetch('/api/tracked/account/remove', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({account})
  });
  loadTracked(); loadStatus(); toast(`@${account} removed`, 'info');
}

async function downloadAccountDirect(account) {
  const r = await fetch('/api/download/account', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({account, mode:'media'})
  });
  const d = await r.json();
  if (d.ok) toast(`@${account} download started ▶`, 'success');
  else toast('Error: ' + d.error, 'error');
}

async function browseFiles(folder) {
  currentFolder = folder;
  const r = await fetch('/api/files?folder=' + encodeURIComponent(folder));
  const d = await r.json();

  const bc = document.getElementById('breadcrumb');
  const parts = folder ? folder.split('/').filter(Boolean) : [];
  let html = `<span class="bc-item" onclick="browseFiles('')">📁 downloads</span>`;
  let built = '';
  parts.forEach((p, i) => {
    built += (built ? '/' : '') + p;
    const path = built;
    html += `<span class="bc-sep">›</span><span class="bc-item" onclick="browseFiles('${escHtml(path)}')">${escHtml(p)}</span>`;
  });
  bc.innerHTML = html;

  const list = document.getElementById('fileList');
  if (!d.items.length) { list.innerHTML = '<p class="empty-state">No files.</p>'; return; }

  list.innerHTML = d.items.map(item => {
    const icon = item.is_dir ? '📁' : fileIcon(item.name);
    const size = item.is_dir ? '' : humanSize(item.size);
    const action = item.is_dir
      ? `onclick="browseFiles('${escHtml(item.path)}')"`
      : `onclick="window.open('/downloads/${escHtml(item.path)}','_blank')"`;
    return `<div class="file-item" ${action}>
      <span class="file-icon">${icon}</span>
      <span class="file-name">${escHtml(item.name)}</span>
      <span class="file-meta">${size}</span>
    </div>`;
  }).join('');
}

function fileIcon(name) {
  const ext = name.split('.').pop().toLowerCase();
  if (['jpg','jpeg','png','gif','webp','avif'].includes(ext)) return '🖼';
  if (['mp4','mov','avi','mkv','webm'].includes(ext)) return '🎬';
  if (['json'].includes(ext)) return '📄';
  return '📎';
}

function humanSize(b) {
  if (b < 1024) return b + ' B';
  if (b < 1024*1024) return (b/1024).toFixed(1) + ' KB';
  if (b < 1024**3) return (b/1024/1024).toFixed(1) + ' MB';
  return (b/1024**3).toFixed(2) + ' GB';
}

function clearLog() {
  document.getElementById('logContainer').innerHTML = '';
}

let toastContainer;
function toast(msg, type = 'info') {
  if (!toastContainer) {
    toastContainer = document.createElement('div');
    toastContainer.className = 'toast-container';
    document.body.appendChild(toastContainer);
  }
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = msg;
  toastContainer.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function escHtml(str) {
  return String(str).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

loadStatus();
setInterval(loadStatus, 15000);
