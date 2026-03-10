/**
 * Discord Bot Dashboard — app.js
 * Handles OAuth state, renders the guild/channel sidebar,
 * loads/saves channel settings, and fetches usage stats.
 */

// ── State ─────────────────────────────────────────────────────────────────────
const state = {
    me: null,   // { user_id, username, avatar, guilds }
    config: null,   // { languages, utc_range }
    selectedGuild: null,
    selectedChannel: null,
};

// ── DOM helpers ───────────────────────────────────────────────────────────────
const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);
const show = (el) => el && el.classList.remove('hidden');
const hide = (el) => el && el.classList.add('hidden');

// ── Theme ─────────────────────────────────────────────────────────────────────
function initTheme() {
    const saved = localStorage.getItem('theme');
    const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    const theme = saved || (prefersDark ? 'dark' : 'light');
    setTheme(theme);
}

function setTheme(t) {
    document.documentElement.setAttribute('data-theme', t);
    localStorage.setItem('theme', t);
    const sun = $('#theme-icon-sun');
    const moon = $('#theme-icon-moon');
    if (t === 'dark') { hide(sun); show(moon); }
    else { show(sun); hide(moon); }
}

function toggleTheme() {
    const current = document.documentElement.getAttribute('data-theme');
    setTheme(current === 'dark' ? 'light' : 'dark');
}

// ── Toast ─────────────────────────────────────────────────────────────────────
let _toastTimer;
function showToast(msg, type = 'default') {
    const el = $('#toast');
    el.textContent = msg;
    el.className = `toast ${type} show`;
    clearTimeout(_toastTimer);
    _toastTimer = setTimeout(() => { el.classList.remove('show'); }, 2800);
}

// ── API helpers ───────────────────────────────────────────────────────────────
async function apiFetch(url, options = {}) {
    const res = await fetch(url, {
        credentials: 'include',
        headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
        ...options,
    });
    if (res.status === 401) throw new Error('UNAUTHORIZED');
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
}

// ── Avatar URL ────────────────────────────────────────────────────────────────
function avatarUrl(userId, avatarHash) {
    if (!avatarHash) return `https://cdn.discordapp.com/embed/avatars/0.png`;
    return `https://cdn.discordapp.com/avatars/${userId}/${avatarHash}.webp?size=80`;
}

// ── Boot ──────────────────────────────────────────────────────────────────────
async function boot() {
    initTheme();
    $('#theme-toggle').addEventListener('click', toggleTheme);

    try {
        const [me, config] = await Promise.all([
            apiFetch('/api/me'),
            apiFetch('/api/config'),
        ]);
        state.me = me;
        state.config = config;
        renderApp();
    } catch (err) {
        if (err.message === 'UNAUTHORIZED') {
            showLoginScreen();
        } else {
            console.error('Boot error:', err);
            showToast('載入失敗，請重新整理', 'error');
        }
    }
}

// ── Login screen ──────────────────────────────────────────────────────────────
function showLoginScreen() {
    show($('#login-screen'));
    hide($('#app'));
}

// ── Render authenticated app ──────────────────────────────────────────────────
function renderApp() {
    const { me, config } = state;

    // Show app, fill user info
    hide($('#login-screen'));
    show($('#app'));

    $('#user-avatar').src = avatarUrl(me.user_id, me.avatar);
    $('#user-avatar').alt = me.username;
    $('#user-name').textContent = me.username;

    // Logout
    $('#logout-btn').addEventListener('click', async () => {
        await fetch('/logout', { method: 'POST', credentials: 'include' });
        location.reload();
    });

    // Populate UTC dropdown
    const utcSel = $('#utc-select');
    const { min, max } = config.utc_range;
    for (let i = min; i <= max; i++) {
        const opt = document.createElement('option');
        opt.value = i;
        opt.textContent = `UTC${i >= 0 ? '+' : ''}${i}`;
        utcSel.appendChild(opt);
    }

    // Populate language dropdown
    const langSel = $('#lang-select');
    for (const lang of config.languages) {
        const opt = document.createElement('option');
        opt.value = lang.code;
        opt.textContent = lang.label;
        langSel.appendChild(opt);
    }

    // Render sidebar guild/channel tree
    renderChannelTree(me.guilds);

    // Settings form submit
    $('#settings-form').addEventListener('submit', handleSaveSettings);
}

// ── Sidebar ───────────────────────────────────────────────────────────────────
function renderChannelTree(guilds) {
    const tree = $('#channel-tree');
    tree.innerHTML = '';

    if (!guilds || guilds.length === 0) {
        tree.innerHTML = '<div class="tree-empty">沒有共同的伺服器</div>';
        return;
    }

    for (const guild of guilds) {
        const guildEl = document.createElement('div');
        guildEl.className = 'guild-item';

        const initial = (guild.name || '?')[0].toUpperCase();
        guildEl.innerHTML = `
      <div class="guild-label">
        <span class="guild-icon">${initial}</span>
        <span>${escHtml(guild.name || guild.id)}</span>
      </div>
      <div class="channel-list" id="channels-${guild.id}">
        <div class="tree-loading" style="padding-left:28px;font-size:12px;">載入中…</div>
      </div>
    `;

        tree.appendChild(guildEl);
        loadChannels(guild.id, guild.name);
    }
}

async function loadChannels(guildId, guildName) {
    const list = $(`#channels-${guildId}`);
    try {
        const channels = await apiFetch(`/api/guilds/${guildId}/channels`);
        list.innerHTML = '';
        if (channels.length === 0) {
            list.innerHTML = '<div class="tree-empty" style="padding-left:28px;font-size:12px;">無可存取的頻道</div>';
            return;
        }
        for (const ch of channels) {
            const btn = document.createElement('button');
            btn.className = 'channel-item';
            btn.dataset.guildId = guildId;
            btn.dataset.guildName = guildName;
            btn.dataset.channelId = ch.channel_id;
            btn.dataset.channelName = ch.channel_name;
            btn.innerHTML = `<span class="ch-hash">#</span><span>${escHtml(ch.channel_name)}</span>`;
            btn.addEventListener('click', () => selectChannel(btn));
            list.appendChild(btn);
        }
    } catch {
        list.innerHTML = '<div class="tree-empty" style="padding-left:28px;font-size:12px;color:var(--error);">載入失敗</div>';
    }
}

// ── Channel selection ─────────────────────────────────────────────────────────
async function selectChannel(btn) {
    // Update active state
    $$('.channel-item.active').forEach(el => el.classList.remove('active'));
    btn.classList.add('active');

    const guildId = btn.dataset.guildId;
    const guildName = btn.dataset.guildName;
    const channelId = btn.dataset.channelId;
    const channelName = btn.dataset.channelName;

    state.selectedGuild = { id: guildId, name: guildName };
    state.selectedChannel = { id: channelId, name: channelName };

    // Update panel header
    $('#panel-guild-name').textContent = guildName;
    $('#panel-channel-name').textContent = `#${channelName}`;

    hide($('#empty-state'));
    show($('#settings-panel'));

    // Load settings & usage in parallel
    await Promise.all([
        loadSettings(guildId, channelId),
        loadUsage(guildId, channelId),
    ]);
}

async function loadSettings(guildId, channelId) {
    try {
        const s = await apiFetch(`/api/guilds/${guildId}/channels/${channelId}/settings`);
        $('#utc-select').value = s.utc_offset;
        $('#lang-select').value = s.language;
    } catch {
        showToast('無法載入設定', 'error');
    }
}

async function handleSaveSettings(e) {
    e.preventDefault();
    const { id: guildId } = state.selectedGuild;
    const { id: channelId } = state.selectedChannel;

    const body = {
        utc_offset: parseInt($('#utc-select').value, 10),
        language: $('#lang-select').value,
    };

    const saveBtn = $('#save-btn');
    saveBtn.disabled = true;
    saveBtn.textContent = '儲存中…';

    try {
        await apiFetch(
            `/api/guilds/${guildId}/channels/${channelId}/settings`,
            { method: 'POST', body: JSON.stringify(body) },
        );
        showToast('✓ 設定已儲存', 'success');
    } catch (err) {
        showToast('儲存失敗 — ' + (err.message || '未知錯誤'), 'error');
    } finally {
        saveBtn.disabled = false;
        saveBtn.textContent = '儲存設定';
    }
}

// ── Usage stats ───────────────────────────────────────────────────────────────
async function loadUsage(guildId, channelId) {
    const grid = $('#usage-grid');
    grid.innerHTML = '<div class="usage-loading">載入中…</div>';
    try {
        const u = await apiFetch(`/api/guilds/${guildId}/channels/${channelId}/usage`);

        // Label map — add new entries here when you extend UsageStats in models.py
        const labels = {
            messages_stored: '儲存訊息數',
            rag_queries_today: '今日查詢次數',
            summaries_generated: '摘要生成次數',
        };

        grid.innerHTML = '';
        for (const [key, label] of Object.entries(labels)) {
            const val = u[key] ?? 0;
            grid.innerHTML += `
        <div class="usage-item">
          <div class="usage-label">${label}</div>
          <div class="usage-value">${val.toLocaleString()}</div>
        </div>`;
        }
    } catch {
        grid.innerHTML = '<div class="usage-loading" style="color:var(--error)">無法載入</div>';
    }
}

// ── Utility ───────────────────────────────────────────────────────────────────
function escHtml(str) {
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

// ── Init ──────────────────────────────────────────────────────────────────────
boot();
