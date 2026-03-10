import i18next from './i18n.js';

// Mock state for previewing the UI
const state = {
    user: {
        user_id: "123456789",
        username: i18next.t("preview_user"),
        avatar: null
    },
    config: {
        languages: [],
        utc_range: { min: -12, max: 14 }
    },
    guildId: "870682450152554567",
    guildData: null,
    selectedGuild: null,
    selectedChannel: null,
};

const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);
const show = (el) => el && el.classList.remove("hidden");
const hide = (el) => el && el.classList.add("hidden");

function initTheme() {
    const saved = localStorage.getItem("theme");
    const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    setTheme(saved || (prefersDark ? "dark" : "light"));
}

function setTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    localStorage.setItem("theme", t);
    const sun = $("#theme-icon-sun");
    const moon = $("#theme-icon-moon");
    if (t === "dark") { hide(sun); show(moon); }
    else { show(sun); hide(moon); }
}

function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme");
    setTheme(current === "dark" ? "light" : "dark");
}

let _toastTimer;
function showToast(msg, type = "default") {
    const el = $("#toast");
    el.textContent = msg;
    el.className = `toast ${type} show`;
    clearTimeout(_toastTimer);
    _toastTimer = setTimeout(() => el.classList.remove("show"), 2800);
}

function avatarUrl(userId, avatarHash) {
    return "https://cdn.discordapp.com/embed/avatars/0.png";
}

// Mock API responses
async function mockApiFetch(path, options = {}) {
    await new Promise(r => setTimeout(r, 400)); // simulate network delay
    if (options.method === 'POST') return { ok: true };
    throw new Error("404");
}

async function boot() {
    initTheme();

    // Fetch guild data from Python backend
    try {
        const resp = await fetch(`/api/guilds/${state.guildId}`, {
            headers: { 'Authorization': 'Bearer mock-token' }
        });
        if (resp.ok) {
            state.guildData = await resp.json();
            console.log("Loaded guild data from backend:", state.guildData);
        } else {
            console.error("Failed to fetch guild info from backend");
        }
    } catch (err) {
        console.error("Error fetching guild info:", err);
    }

    // Simulate loading Discord SDK
    setTimeout(() => {
        console.log("Mock SDK ready");
        renderApp();
    }, 800);
}

function renderApp() {
    const { user, config } = state;

    hide($("#loading-screen"));
    show($("#app"));

    $("#user-avatar").src = avatarUrl(user.user_id, user.avatar);
    $("#user-avatar").alt = user.username;
    $("#user-name").textContent = user.username;

    $("#theme-toggle").addEventListener("click", toggleTheme);

    // Mobile sidebar toggle
    const sidebar = $("#sidebar");
    const overlay = $("#sidebar-overlay");
    const mobileBtn = $("#mobile-menu-btn");

    function closeSidebar() {
        if (sidebar) sidebar.classList.remove("show");
        if (overlay) overlay.classList.remove("show");
    }

    if (mobileBtn) {
        mobileBtn.addEventListener("click", () => {
            if (sidebar) sidebar.classList.add("show");
            if (overlay) overlay.classList.add("show");
        });
    }
    if (overlay) {
        overlay.addEventListener("click", closeSidebar);
    }

    const utcSel = $("#utc-select");
    for (let i = config.utc_range.min; i <= config.utc_range.max; i++) {
        const opt = document.createElement("option");
        opt.value = i;
        opt.textContent = `UTC${i >= 0 ? "+" : ""}${i}`;
        utcSel.appendChild(opt);
    }

    const langSel = $("#lang-select");
    for (const [code, res] of Object.entries(i18next.options.resources)) {
        const opt = document.createElement("option");
        opt.value = code;
        opt.textContent = res.translation?.lang_label || code;
        langSel.appendChild(opt);
    }
    langSel.value = i18next.language;
    langSel.addEventListener("change", (e) => {
        i18next.changeLanguage(e.target.value).then(() => {
            localStorage.setItem('appLang', e.target.value);
            // location.reload(); // 每次儲存變更後會自己重新整理
        });
    });

    loadChannelTreeForGuild(state.guildId);

    $("#settings-form").addEventListener("submit", handleSaveSettings);
}

async function loadChannelTreeForGuild(guildId) {
    const tree = $("#channel-tree");
    tree.innerHTML = `<div class="tree-loading">${i18next.t('loading_channels')}</div>`;

    try {
        // 從 guildData 取 channels
        const channels = state.guildData && state.guildData.channels ? Object.entries(state.guildData.channels).filter(
            ([, ch]) => ch.has_permission && ch.channel_type !== "category" && ch.channel_type !== "voice"
        ) : [];
        tree.innerHTML = "";

        const list = document.createElement("div");
        list.className = "channel-list";

        for (const [chKey, ch] of channels) {
            const btn = document.createElement("button");
            btn.className = "channel-item";
            btn.dataset.guildId = guildId;
            btn.dataset.channelId = chKey; // 直接用 JSON 的字串 key 避免精度問題
            btn.dataset.channelName = ch.channel_name;
            btn.innerHTML = `<span class="ch-hash">#</span><span>${escHtml(ch.channel_name)}</span>`;
            btn.addEventListener("click", () => selectChannel(btn));
            list.appendChild(btn);
        }

        tree.appendChild(list);

        if (state.channelId) {
            const autoBtn = tree.querySelector(`[data-channel-id="${state.channelId}"]`);
            if (autoBtn) selectChannel(autoBtn);
        }
    } catch (err) {
        tree.innerHTML = `<div class="tree-empty" style="color:var(--error)">${i18next.t('load_failed')}</div>`;
    }
}

async function selectChannel(btn) {
    $$(".channel-item.active").forEach((el) => el.classList.remove("active"));
    btn.classList.add("active");

    const guildId = btn.dataset.guildId;
    const channelId = btn.dataset.channelId;
    const channelName = btn.dataset.channelName;

    state.selectedGuild = { id: guildId };
    state.selectedChannel = { id: channelId, name: channelName };

    $("#panel-guild-name").textContent = i18next.t("preview_server");
    $("#panel-channel-name").textContent = `#${channelName}`;

    hide($("#empty-state"));
    show($("#settings-panel"));

    // Close sidebar on mobile after selection
    const sidebar = $("#sidebar");
    const overlay = $("#sidebar-overlay");
    if (sidebar) sidebar.classList.remove("show");
    if (overlay) overlay.classList.remove("show");

    await Promise.all([
        loadSettings(guildId, channelId),
        loadUsage(guildId, channelId),
    ]);
}

async function loadSettings(guildId, channelId) {
    try {
        // 直接從 cache 的 guildData 取用，用字串 channelId 確保 key 對得上
        const chKey = String(channelId);
        if (!state.guildData || !state.guildData.channels || !state.guildData.channels[chKey]) return;

        const s = state.guildData.channels[chKey].settings || {};
        console.log("當前頻道的 utc_offset 資料是：", s.utc_offset);

        $("#utc-select").value = String(s.utc_offset !== null && s.utc_offset !== undefined ? s.utc_offset : 8);


        const targetLang = s.language || "zh-TW";
        $("#lang-select").value = targetLang;

        // 當畫面載入到頻道設定時，將介面語系對齊該頻道的語系
        if (targetLang !== i18next.language) {
            i18next.changeLanguage(targetLang).then(() => {
                localStorage.setItem('appLang', targetLang);
                // 這裡如果不要 reload，那目前畫面上的其他文字並不會立馬更動
                // (因為原生 JS 必須手動賦值)，除非觸發 renderApp 或手動更換 $("#panel-guild-name").textContent 等。
            });
        }
    } catch {
        showToast(i18next.t("fail_load_settings"), "error");
    }
}

async function handleSaveSettings(e) {
    e.preventDefault();
    const { id: guildId } = state.selectedGuild;
    const { id: channelId } = state.selectedChannel;

    const saveBtn = $("#save-btn");
    saveBtn.disabled = true;
    saveBtn.textContent = i18next.t("saving");

    try {
        // 1. 先更新本地端 guildData
        const chKey = String(channelId);
        if (state.guildData && state.guildData.channels[chKey]) {
            if (!state.guildData.channels[chKey].settings) {
                state.guildData.channels[chKey].settings = {};
            }
            state.guildData.channels[chKey].settings.utc_offset = parseInt($("#utc-select").value, 10);
            state.guildData.channels[chKey].settings.language = $("#lang-select").value;
        }

        // 2. 調用真實 API，傳送完整的 state.guildData
        const resp = await fetch(`/api/guilds/${guildId}`, {
            method: "PUT",
            headers: {
                "Content-Type": "application/json",
                "Authorization": "Bearer mock-token"
            },
            body: JSON.stringify(state.guildData)
        });

        if (!resp.ok) {
            throw new Error(`HTTP error! status: ${resp.status}`);
        }

        showToast(i18next.t("save_success"), "success");
    } catch (err) {
        console.error("Save failed:", err);
        showToast(i18next.t("save_failed"), "error");
    } finally {
        saveBtn.disabled = false;
        saveBtn.textContent = i18next.t("save_settings");
    }
}

async function loadUsage(guildId, channelId) {
    const grid = $("#usage-grid");
    grid.innerHTML = `<div class="usage-loading">${i18next.t('loading_usage')}</div>`;
    try {
        // 直接從 cache 的 guildData 取用
        const chKey = String(channelId);
        let u = {};
        if (state.guildData && state.guildData.channels[chKey] && state.guildData.channels[chKey].usage_stats) {
            u = state.guildData.channels[chKey].usage_stats;
        }
        const labels = {
            messages_stored: i18next.t("messages_stored"),
            rag_queries_today: i18next.t("rag_queries_today"),
            summaries_generated: i18next.t("summaries_generated"),
        };
        grid.innerHTML = "";
        for (const [key, label] of Object.entries(labels)) {
            grid.innerHTML += `
        <div class="usage-item">
          <div class="usage-label">${label}</div>
          <div class="usage-value">${(u[key] ?? 0).toLocaleString()}</div>
        </div>`;
        }
    } catch {
        grid.innerHTML = `<div class="usage-loading" style="color:var(--error)">${i18next.t('fail_load_usage')}</div>`;
    }
}

function escHtml(str) {
    return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

boot();
