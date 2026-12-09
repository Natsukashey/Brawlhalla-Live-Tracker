let STATE = null;
let OPEN_GROUPS = new Set();
let CURRENT_DETAIL_MATCH = null;
let LOADED_BG_TOKEN = "";
let BG_FETCH_TOKEN = "";
let BG_RETRY_COUNT = 0;
let BG_RETRY_TMR = null;
let FIRST_RUN_SETUP_DISMISSED = false;
let _CHART_RAF = null;

function pyCall(fnName, ...args) {
  if (!window.pywebview || !window.pywebview.api || !window.pywebview.api[fnName]) {
    return Promise.resolve(null);
  }
  return window.pywebview.api[fnName](...args);
}

function escHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));
}
function escJs(s) {
  return String(s ?? "").replace(/\\/g, "\\\\").replace(/'/g, "\\'").replace(/"/g, "&quot;").replace(/\r|\n/g, " ");
}

let _COPY_TOAST_TMR = null;
function _fallbackCopyExec(text) {
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return !!ok;
  } catch { return false; }
}

async function copyIdText(rawId, el, ev) {
  if (ev) { ev.stopPropagation(); ev.preventDefault(); }
  const clean = String(rawId || "").replace(/^#/, "").trim();
  if (!clean) return;
  let ok = false;
  try {
    const r = await pyCall("copy_to_clipboard", clean);
    if (r && r.ok) ok = true;
  } catch {}
  if (!ok && navigator.clipboard && navigator.clipboard.writeText) {
    try { await navigator.clipboard.writeText(clean); ok = true; } catch {}
  }
  if (!ok) ok = _fallbackCopyExec(clean);
  if (el) {
    el.classList.add("copied");
    setTimeout(() => el.classList.remove("copied"), 900);
  }
  const t = document.getElementById("copyToast");
  if (t) {
    t.textContent = ok ? `📋 ID ${clean} in Zwischenablage kopiert!` : `ID: ${clean}`;
    t.classList.add("show");
    clearTimeout(_COPY_TOAST_TMR);
    _COPY_TOAST_TMR = setTimeout(() => t.classList.remove("show"), 1600);
  }
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove("open");
  if (id === "profileModal" && STATE && STATE.active_mode === "Ranked" && STATE.needs_ranked_id_prompt && !STATE.brawlhalla_id) {
    setTimeout(() => openRankedSetupModal(), 80);
  }
}

let PENDING_DELETE_PROFILE = "";

function openProfileModal(prefocus=true) {
  PENDING_DELETE_PROFILE = "";
  const msg = document.getElementById("profileModalMsg");
  if (msg) msg.textContent = "";
  const inp = document.getElementById("newProfileNameInput");
  if (inp) inp.value = "";
  const bidInp = document.getElementById("newProfileBidInput");
  if (bidInp) bidInp.value = "";
  renderProfileModalList();
  const chk = document.getElementById("autoSwitchChkNew");
  if (chk && STATE) chk.checked = !!STATE.auto_switch_profile;
  const mod = document.getElementById("profileModal");
  if (mod) mod.classList.add("open");
  if (prefocus && inp) setTimeout(() => inp.focus(), 40);
}

function renderProfileModalList() {
  const listEl = document.getElementById("profileModalList");
  if (!listEl) return;
  const profs = (STATE && STATE.profiles) || [];
  const active = (STATE && STATE.active_profile) || "";
  if (!profs.length) {
    listEl.innerHTML = `<div style="font-size:12px; color:var(--text-muted); padding:6px 2px;">Noch kein Account angelegt. Gib oben deinen Ingame-Namen ein!</div>`;
    return;
  }
  listEl.innerHTML = profs.map(p => {
    const isAct = (p === active);
    const isConfirmDel = (PENDING_DELETE_PROFILE === p);
    const safeP = escJs(p);
    return `
      <div class="prof-list-row ${isAct ? "active" : ""}">
        <div style="display:flex; align-items:center; gap:8px; cursor:pointer; flex:1; min-width:0;" onclick="selectProfileFromModal('${safeP}')">
          <span class="nt-avatar" style="width:24px; height:24px; font-size:11px;">${escHtml(String(p).charAt(0).toUpperCase() || "?")}</span>
          <span style="font-weight:700; font-size:13px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${escHtml(p)}</span>
          ${isAct ? `<span class="ver-badge" style="color:#4ade80; border-color:rgba(34,197,94,0.45);">Aktiv</span>` : ""}
        </div>
        <div style="display:flex; gap:5px; flex-shrink:0;">
          ${!isAct ? `<button style="padding:4px 9px; font-size:11px;" onclick="selectProfileFromModal('${safeP}')">Wechseln</button>` : ""}
          <button class="btn-danger" style="padding:4px 8px; font-size:11px;" onclick="deleteProfileFromModal('${safeP}')">${isConfirmDel ? "Wirklich löschen?" : "🗑"}</button>
        </div>
      </div>
    `;
  }).join("");
}

async function submitNewProfileFromModal() {
  const inp = document.getElementById("newProfileNameInput");
  const bidInp = document.getElementById("newProfileBidInput");
  const msg = document.getElementById("profileModalMsg");
  const clean = (inp ? inp.value : "").trim();
  const rawBid = (bidInp ? bidInp.value : "").trim();
  if (!clean) {
    if (msg) { msg.style.color = "#f87171"; msg.textContent = "Bitte zuerst deinen echten Brawlhalla Ingame-Namen eingeben."; }
    if (inp) inp.focus();
    return;
  }
  let cleanBid = "";
  if (rawBid) {
    cleanBid = extractBrawlhallaIdFromInputJS(rawBid);
    if (!cleanBid) {
      if (msg) { msg.style.color = "#fbbf24"; msg.textContent = "⚠ Ungültige Brawlhalla ID – gib eine Zahlen-ID (z. B. 4697805) oder einen Corehalla-Link ein (oder leer lassen)."; }
      if (bidInp) bidInp.focus();
      return;
    }
  }
  const st = await pyCall("add_profile", clean, cleanBid);
  FIRST_RUN_SETUP_DISMISSED = true;
  if (st) renderState(st);
  if (inp) inp.value = "";
  if (bidInp) bidInp.value = "";
  PENDING_DELETE_PROFILE = "";
  renderProfileModalList();
  if (msg) {
    msg.style.color = "#4ade80";
    msg.textContent = cleanBid
      ? `✅ Account '${clean}' inkl. ID #${cleanBid} erstellt (Elo-Sync läuft)...`
      : `✅ Account '${clean}' erstellt & aktiviert!`;
  }
}

function openFirstRunSetupModal() {
  const mod = document.getElementById("firstRunSetupModal");
  if (!mod || mod.classList.contains("open")) return;
  const nInp = document.getElementById("firstRunNameInput");
  const bInp = document.getElementById("firstRunBidInput");
  const msg = document.getElementById("firstRunSetupMsg");
  if (nInp) nInp.value = "";
  if (bInp) bInp.value = "";
  if (msg) msg.textContent = "";
  mod.classList.add("open");
  if (nInp) setTimeout(() => nInp.focus(), 60);
}

function dismissFirstRunSetup() {
  FIRST_RUN_SETUP_DISMISSED = true;
  closeModal("firstRunSetupModal");
}

async function submitFirstRunSetup() {
  const nInp = document.getElementById("firstRunNameInput");
  const bInp = document.getElementById("firstRunBidInput");
  const msg = document.getElementById("firstRunSetupMsg");
  const btn = document.getElementById("firstRunSubmitBtn");
  const cleanName = (nInp ? nInp.value : "").trim();
  const rawBid = (bInp ? bInp.value : "").trim();

  if (!cleanName) {
    if (msg) {
      msg.style.color = "#f87171";
      msg.textContent = "⚠ Bitte gib deinen echten Brawlhalla Ingame-Namen ein.";
    }
    if (nInp) nInp.focus();
    return;
  }

  let cleanBid = "";
  if (rawBid) {
    cleanBid = extractBrawlhallaIdFromInputJS(rawBid);
    if (!cleanBid) {
      if (msg) {
        msg.style.color = "#fbbf24";
        msg.textContent = "⚠ Ungültige Brawlhalla ID – gib eine Zahlen-ID (z. B. 4697805) oder einen Corehalla-Link ein (oder lass das Feld leer).";
      }
      if (bInp) bInp.focus();
      return;
    }
  }

  if (btn) btn.disabled = true;
  if (msg) {
    msg.style.color = "var(--accent)";
    msg.textContent = cleanBid
      ? `⏳ Erstelle Account '${cleanName}' & verbinde ID #${cleanBid}...`
      : `⏳ Erstelle Account '${cleanName}'...`;
  }
  try {
    const st = await pyCall("add_profile", cleanName, cleanBid);
    FIRST_RUN_SETUP_DISMISSED = true;
    closeModal("firstRunSetupModal");
    if (st) renderState(st);
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function selectProfileFromModal(name) {
  PENDING_DELETE_PROFILE = "";
  const st = await pyCall("select_profile", name);
  if (st) renderState(st);
  renderProfileModalList();
}

async function deleteProfileFromModal(name) {
  if (PENDING_DELETE_PROFILE !== name) {
    PENDING_DELETE_PROFILE = name;
    renderProfileModalList();
    return;
  }
  PENDING_DELETE_PROFILE = "";
  const st = await pyCall("delete_profile", name);
  if (st) renderState(st);
  renderProfileModalList();
  const msg = document.getElementById("profileModalMsg");
  if (msg) {
    msg.style.color = "#fbbf24";
    msg.textContent = `Account '${name}' wurde entfernt.`;
  }
}

function openSettingsModal() {
  const swBtn = document.getElementById("settingsSwitchLayoutBtn");
  if (swBtn) {
    const isNew = (CURRENT_LAYOUT === "new");
    swBtn.innerHTML = isNew
      ? `<span class="st-ico">🏛</span><span class="st-body"><span class="st-title">Altes Layout (Klassisch) aktivieren</span><span class="st-desc">Für diese Sitzung umschalten – nächster Start wieder automatisch in der neuen Optik</span></span><span class="st-arrow">›</span>`
      : `<span class="st-ico">✨</span><span class="st-body"><span class="st-title">Zurück zur neuen Optik (Seitenleiste)</span><span class="st-desc">Standard-Ansicht sofort wiederherstellen</span></span><span class="st-arrow">›</span>`;
  }
  const mod = document.getElementById("settingsModal");
  if (mod) mod.classList.add("open");
}

function openRightToolsModal() {
  const mod = document.getElementById("rightToolsModal");
  if (mod) mod.classList.add("open");
}

function openEloQuickModal() {
  const inp = document.getElementById("eloInputNew");
  if (inp) inp.value = (STATE && STATE.current_elo > 0) ? STATE.current_elo : "";
  const bidInp = document.getElementById("eloQuickBidInput");
  if (bidInp) bidInp.value = (STATE && STATE.brawlhalla_id) || "";
  const msg = document.getElementById("eloQuickMsg");
  if (msg) msg.textContent = "";
  const mod = document.getElementById("eloQuickModal");
  if (mod) mod.classList.add("open");
  const focusEl = (bidInp && !bidInp.value) ? bidInp : inp;
  if (focusEl) setTimeout(() => { focusEl.focus(); focusEl.select(); }, 40);
}

async function saveQuickBrawlhallaId() {
  const bidInp = document.getElementById("eloQuickBidInput");
  const msg = document.getElementById("eloQuickMsg");
  const bid = (bidInp ? bidInp.value : "").trim();
  if (msg) {
    msg.style.color = "var(--accent)";
    msg.textContent = "⏳ Rufe Ranked-1v1-Elo ab...";
  }
  const res = await pyCall("save_and_sync_api", bid, "");
  const st = await pyCall("get_state");
  if (st) renderState(st);
  if (msg && res) {
    msg.style.color = res.ok ? "#4ade80" : "#f87171";
    msg.textContent = res.message || "Fertig";
  }
}

let RANKED_SETUP_SHOWN_FOR = "";

function openRankedSetupModal() {
  const inp = document.getElementById("rankedSetupBidInput");
  const msg = document.getElementById("rankedSetupMsg");
  if (inp) inp.value = (STATE && STATE.brawlhalla_id) || "";
  if (msg) msg.textContent = "";
  const mod = document.getElementById("rankedSetupModal");
  if (mod) mod.classList.add("open");
  if (inp) setTimeout(() => inp.focus(), 50);
}

async function submitRankedSetupId() {
  const inp = document.getElementById("rankedSetupBidInput");
  const msg = document.getElementById("rankedSetupMsg");
  const bid = (inp ? inp.value : "").trim();
  if (!bid) {
    if (msg) {
      msg.style.color = "#fbbf24";
      msg.textContent = "Bitte eine gültige Brawlhalla ID eingeben oder unten 'Später im Stift ändern' wählen.";
    }
    if (inp) inp.focus();
    return;
  }
  if (msg) {
    msg.style.color = "var(--accent)";
    msg.textContent = "⏳ Speichere Brawlhalla ID & rufe Ranked-1v1-Elo ab...";
  }
  const res = await pyCall("save_and_sync_api", bid, "");
  const st = await pyCall("get_state");
  if (st) renderState(st);
  if (res && res.ok) {
    closeModal("rankedSetupModal");
  } else if (msg) {
    msg.style.color = "#f87171";
    msg.textContent = (res && res.message) || "Abruf fehlgeschlagen – prüfe deine ID oder ändere sie später im Stift.";
  }
}

async function dismissRankedSetupPrompt(openPencilAfter=false) {
  closeModal("rankedSetupModal");
  const st = await pyCall("dismiss_ranked_id_prompt");
  if (st) renderState(st);
  if (openPencilAfter) openEloQuickModal();
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    const fr = document.getElementById("firstRunSetupModal");
    if (fr && fr.classList.contains("open")) return;
    const rsm = document.getElementById("rankedSetupModal");
    if (rsm && rsm.classList.contains("open")) {
      dismissRankedSetupPrompt(false);
    }
    document.querySelectorAll(".modal-backdrop.open").forEach(m => m.classList.remove("open"));
  }
});

let CURRENT_LAYOUT = "new";
let RIGHT_PANEL_TAB = "verlauf";    // "verlauf" | "log"
let VERLAUF_SUB_MODE = "matches";   // "matches" | "days"

function toggleSidebarCollapse() {
  document.body.classList.toggle("sb-collapsed");
  setTimeout(() => {
    renderCharts();
    scheduleContourLayout();
  }, 200);
}

function applyLayoutClass(mode) {
  const m = (mode === "classic") ? "classic" : "new";
  const wantCls = (m === "new") ? "layout-new" : "layout-classic";
  if (CURRENT_LAYOUT === m && document.body.classList.contains(wantCls)) return;
  CURRENT_LAYOUT = m;
  document.body.classList.remove("layout-new", "layout-classic");
  document.body.classList.add(wantCls);
  scheduleContourLayout();
}

function _applyRightPanelVisibility() {
  const isLog = (RIGHT_PANEL_TAB === "log");
  const isDays = (!isLog && VERLAUF_SUB_MODE === "days");
  const isMatches = (!isLog && !isDays);

  const tV = document.getElementById("nruTabVerlauf");
  const tL = document.getElementById("nruTabLog");
  if (tV) tV.classList.toggle("active", !isLog);
  if (tL) tL.classList.toggle("active", isLog);

  const subToggle = document.getElementById("nruSubToggle");
  if (subToggle) subToggle.style.display = isLog ? "none" : "inline-flex";
  const bM = document.getElementById("nruSubMatches");
  const bD = document.getElementById("nruSubDays");
  if (bM) bM.classList.toggle("active", VERLAUF_SUB_MODE === "matches");
  if (bD) bD.classList.toggle("active", VERLAUF_SUB_MODE === "days");

  const pM = document.getElementById("nruMatchesPane");
  const pD = document.getElementById("nruDaysPane");
  const pL = document.getElementById("nruLogPane");
  if (pM) pM.style.display = isMatches ? "flex" : "none";
  if (pD) pD.style.display = isDays ? "flex" : "none";
  if (pL) pL.style.display = isLog ? "flex" : "none";
}

function switchRightPanelTab(tab) {
  RIGHT_PANEL_TAB = (tab === "log") ? "log" : "verlauf";
  _applyRightPanelVisibility();
}

function switchVerlaufSubMode(sub) {
  VERLAUF_SUB_MODE = (sub === "days") ? "days" : "matches";
  RIGHT_PANEL_TAB = "verlauf";
  _applyRightPanelVisibility();
}

async function switchLayoutLive(mode) {
  applyLayoutClass(mode);
  const st = await pyCall("set_ui_layout", mode);
  if (st) renderState(st);
  requestAnimationFrame(() => renderCharts());
}

async function onProfileChangedNew() {
  const val = document.getElementById("profileSelectNew").value;
  const st = await pyCall("select_profile", val);
  renderState(st);
}

async function onAutoSwitchChangedNew() {
  const checked = document.getElementById("autoSwitchChkNew").checked;
  const st = await pyCall("set_auto_switch", checked);
  renderState(st);
}

async function setManualEloNew() {
  const raw = document.getElementById("eloInputNew").value;
  const st = await pyCall("set_manual_elo", raw);
  renderState(st);
}

function _formatMatchDateCompact(dateStr, timeStr) {
  const d = String(dateStr || "").trim();
  const t = String(timeStr || "").trim().slice(0, 5);
  const m = d.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (m) return `${m[3]}.${m[2]}. ${t}`.trim();
  return `${d} ${t}`.trim() || "-";
}

function applyThemeToDom(theme, st) {
  if (!theme) return;
  const r = document.documentElement.style;
  r.setProperty("--bg-main", theme.bg_main || "#0f172a");
  r.setProperty("--bg-panel", theme.bg_panel || "#1e293b");
  r.setProperty("--bg-card", theme.bg_card || "#1e293b");
  r.setProperty("--bg-sub", theme.bg_sub || "#0f172a");
  r.setProperty("--bg-btn", theme.bg_btn || "#334155");
  r.setProperty("--border", theme.border || "rgba(56,189,248,0.28)");
  r.setProperty("--accent", theme.accent || "#38bdf8");
  r.setProperty("--active-btn", theme.active_btn || "#3b82f6");
  r.setProperty("--active-btn-end", theme.active_btn_end || "#1d4ed8");
  r.setProperty("--active-btn-text", theme.active_btn_text || "#ffffff");
  r.setProperty("--text-main", theme.text_main || "#f8fafc");
  r.setProperty("--text-muted", theme.text_muted || "#94a3b8");

  if (st) {
    const imgEl = document.getElementById("bgCustomImg");
    const dimEl = document.getElementById("bgDimLayer");
    const dimPct = Math.max(0, Math.min(95, Number(st.bg_image_dim ?? 65)));
    r.setProperty("--bg-dim", String(dimPct / 100));
    const blurPx = Math.max(0, Math.min(24, Number(st.chart_blur ?? 6)));
    r.setProperty("--chart-blur", blurPx + "px");
    r.setProperty("--panel-blur", blurPx > 0 ? `blur(${blurPx}px)` : "none");
    const alphaPct = Math.max(0, Math.min(100, Number(st.chart_opacity ?? 47)));
    r.setProperty("--chart-alpha", alphaPct + "%");
    const mAlpha = Math.max(0, Math.min(100, Number(st.modal_opacity ?? 10)));
    r.setProperty("--modal-alpha", mAlpha + "%");
    r.setProperty("--modal-sub-alpha", Math.round(mAlpha * 0.85) + "%");
    const mBlur = Math.max(0, Math.min(24, Number(st.modal_blur ?? 20)));
    r.setProperty("--modal-blur", mBlur > 0 ? `blur(${mBlur}px)` : "none");
    applyContourVisuals(st.contour_level ?? 0, st.contour_opacity ?? 45, st.contour_speed ?? 100, st.contour_blur ?? 4, st.contour_thickness ?? 2.0);
    const token = st.bg_image_token || "";
    const inlineUri = st.bg_image_data_uri || "";
    const _applyBgUri = (uri, tok) => {
      if (!uri) return false;
      LOADED_BG_TOKEN = tok;
      BG_FETCH_TOKEN = "";
      BG_RETRY_COUNT = 0;
      clearTimeout(BG_RETRY_TMR);
      imgEl.style.backgroundImage = `url("${uri}")`;
      imgEl.classList.add("active");
      dimEl.classList.add("active");
      document.body.classList.add("has-bg-image");
      return true;
    };
    if (!token) {
      LOADED_BG_TOKEN = "";
      BG_FETCH_TOKEN = "";
      BG_RETRY_COUNT = 0;
      clearTimeout(BG_RETRY_TMR);
      imgEl.style.backgroundImage = "none";
      imgEl.classList.remove("active");
      dimEl.classList.remove("active");
      document.body.classList.remove("has-bg-image");
    } else if (inlineUri && (token !== LOADED_BG_TOKEN || !imgEl.classList.contains("active"))) {
      _applyBgUri(inlineUri, token);
    } else if (token !== LOADED_BG_TOKEN || !imgEl.classList.contains("active")) {
      if (BG_FETCH_TOKEN !== token) {
        BG_FETCH_TOKEN = token;
        pyCall("get_bg_image").then(res => {
          if (BG_FETCH_TOKEN !== token) return;
          if (res && res.data_uri) {
            _applyBgUri(res.data_uri, token);
          } else {
            BG_FETCH_TOKEN = "";
            if (BG_RETRY_COUNT < 3) {
              BG_RETRY_COUNT += 1;
              clearTimeout(BG_RETRY_TMR);
              BG_RETRY_TMR = setTimeout(() => {
                if (STATE && (STATE.bg_image_token || "") === token && LOADED_BG_TOKEN !== token) {
                  applyThemeToDom(STATE.theme, STATE);
                }
              }, 300);
            }
          }
        }).catch(() => {
          if (BG_FETCH_TOKEN === token) BG_FETCH_TOKEN = "";
          if (BG_RETRY_COUNT < 3) {
            BG_RETRY_COUNT += 1;
            clearTimeout(BG_RETRY_TMR);
            BG_RETRY_TMR = setTimeout(() => {
              if (STATE && (STATE.bg_image_token || "") === token && LOADED_BG_TOKEN !== token) {
                applyThemeToDom(STATE.theme, STATE);
              }
            }, 350);
          }
        });
      }
    }
  }
}

// ================= UPDATE-PRÜFUNG (v0.90) =================
let UPDATE_SCHEDULED = false;
let UPDATE_INFO = null;
function _escHtml(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function _infoToast(msg) {
  const t = document.getElementById("copyToast");
  if (!t) return;
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(_COPY_TOAST_TMR);
  _COPY_TOAST_TMR = setTimeout(() => t.classList.remove("show"), 3200);
}
function _updBlocked() {
  if (_otherModalOpen()) return true;
  const h = document.getElementById("historyImportModal");
  return !!(h && h.classList.contains("open"));
}
async function maybeCheckForUpdate() {
  if (!STATE || STATE.update_check_enabled === false) return;
  if (_updBlocked()) { setTimeout(maybeCheckForUpdate, 2500); return; }   // erst Einrichtung/Import abwarten
  const r = await pyCall("check_for_update", false);
  if (r && r.ok && r.newer && !r.skipped) showUpdateModal(r);
}
async function checkForUpdateManual() {
  _infoToast("🔄 Suche nach Updates …");
  const r = await pyCall("check_for_update", true);
  if (!r) return;
  if (r.ok && r.newer) { closeModal("settingsModal"); showUpdateModal(r); }
  else if (r.ok) _infoToast(`✅ Du hast die neueste Version (${r.current}).`);
  else if (r.reason === "no_release") _infoToast("ℹ️ Auf GitHub wurde noch keine Version gefunden.");
  else _infoToast("⚠️ Update-Prüfung fehlgeschlagen – keine Verbindung zu GitHub.");
}
function showUpdateModal(r) {
  UPDATE_INFO = r;
  const notes = r.notes ? `<pre class="upd-notes" data-no-i18n>${_escHtml(r.notes)}</pre>` : "";
  document.getElementById("updateBody").innerHTML = `
    <div style="text-align:center; font-size:13px; opacity:.85;">Auf GitHub gibt es eine neuere Version des Trackers.</div>
    <div class="upd-ver"><span class="old" data-no-i18n>${_escHtml(r.current)}</span><span>→</span><span class="new" data-no-i18n>${_escHtml(r.latest)}</span></div>
    ${notes}
    <div style="font-size:11.5px; opacity:.75; margin-bottom:12px;">So aktualisierst du: Neue ZIP herunterladen, entpacken und in deinen Tracker-Ordner kopieren („Ersetzen“). Deine Matches und Einstellungen bleiben erhalten.</div>
    <div class="upd-btns">
      <button onclick="skipUpdateVersion()">Diese Version überspringen</button>
      <button onclick="closeModal('updateModal')">Später</button>
      <button class="btn-green" onclick="openUpdatePage()">⬇️ Zur Download-Seite</button>
    </div>`;
  document.getElementById("updateModal").classList.add("open");
}
async function openUpdatePage() {
  await pyCall("open_update_page", (UPDATE_INFO && UPDATE_INFO.url) || "");
  closeModal("updateModal");
}
async function skipUpdateVersion() {
  if (UPDATE_INFO && UPDATE_INFO.latest) await pyCall("skip_update_version", UPDATE_INFO.latest);
  closeModal("updateModal");
}
async function setUpdateCheckEnabled(on) {
  const st = await pyCall("set_update_check_enabled", !!on);
  if (st) renderState(st);
}

// ================= SPRACHE / LANGUAGE (v0.88) =================
function applyUiLanguage(lang) {
  if (window.I18N) I18N.setLang(lang === "de" ? "de" : "en");
  document.querySelectorAll("[data-lang-btn]").forEach(b => b.classList.toggle("active", b.dataset.langBtn === (lang === "de" ? "de" : "en")));
}
async function setUiLanguage(lang) {
  applyUiLanguage(lang);
  const st = await pyCall("set_ui_language", lang);
  if (st) renderState(st);
}

function renderState(st) {
  if (st && st.ui_language) applyUiLanguage(st.ui_language);
  if (!st) return;
  STATE = st;
  applyLayoutClass(st.ui_layout || "new");
  applyThemeToDom(st.theme, st);

  ["profileSelect", "profileSelectNew"].forEach(selId => {
    const sel = document.getElementById(selId);
    if (!sel) return;
    sel.innerHTML = "";
    (st.profiles || []).forEach(p => {
      const opt = document.createElement("option");
      opt.value = p;
      opt.textContent = p;
      if (p === st.active_profile) opt.selected = true;
      sel.appendChild(opt);
    });
  });

  const av = document.getElementById("ntAvatar");
  if (av) {
    const ch = String(st.active_profile || "B").trim().charAt(0).toUpperCase() || "B";
    av.textContent = ch;
  }

  document.getElementById("autoSwitchChk").checked = !!st.auto_switch_profile;
  const asNew = document.getElementById("autoSwitchChkNew");
  if (asNew) asNew.checked = !!st.auto_switch_profile;

  const isRanked = st.active_mode === "Ranked";
  const isCustom = st.active_mode === "Custom";
  setDashboardTabVisible(ACTIVE_UI_TAB === "search");

  const seasonTxt = st.season || "Season 42";
  document.getElementById("seasonBadge").textContent = "📅 Aktuell: " + seasonTxt;
  if (st.current_elo > 0) {
    document.getElementById("eloInput").value = st.current_elo;
    const eloNew = document.getElementById("eloInputNew");
    if (eloNew) eloNew.value = st.current_elo;
  }

  ["Tag", "Woche", "Monat"].forEach(v => {
    document.getElementById("view" + v).className = "view-btn" + (st.current_view === v ? " active" : "");
    const nv = document.getElementById("newView" + v);
    if (nv) nv.className = "seg-btn" + (st.current_view === v ? " active" : "");
  });

  const lTitleNew = document.getElementById("newLineChartTitle");
  if (lTitleNew) {
    lTitleNew.textContent = isRanked ? "Ranked 1v1 Elo" : (isCustom ? "Custom 1v1 Kurs" : "Unranked 1v1 Kurs");
  }

  const pill = document.getElementById("statusPill");
  pill.textContent = "● " + (st.status_text || "Aktiv");
  pill.style.color = st.status_color || "#22c55e";

  const liveTxt = document.getElementById("liveTextNew");
  const liveDot = document.getElementById("liveDotNew");
  const pillNew = document.getElementById("statusPillNew");
  if (liveTxt) {
    const rawSt = String(st.status_text || "Live");
    liveTxt.textContent = rawSt.includes("Live-Überwachung") ? "Live" : rawSt;
  }
  if (liveDot) {
    const col = st.status_color || "#22c55e";
    liveDot.style.background = col;
    liveDot.style.boxShadow = `0 0 8px ${col}`;
  }
  if (pillNew) pillNew.title = st.status_text || "Live-Überwachung aktiv";

  const obsDot = document.getElementById("obsDotNew");
  if (obsDot) obsDot.className = "srv-dot" + (st.obs_running ? " on" : "");

  const k = st.kpis || {};
  const wNum = Number(k.wins ?? 0);
  const lNum = Number(k.losses ?? 0);
  document.getElementById("kpiMatches").textContent = k.matches ?? 0;
  document.getElementById("kpiWins").textContent = wNum;
  document.getElementById("kpiLosses").textContent = lNum;
  const bilEl = document.getElementById("kpiBilanzVal");
  if (bilEl) {
    bilEl.innerHTML = `<span style="color:#4ade80;">${wNum}W</span> <span style="color:rgba(248,250,252,0.45); font-weight:500;">/</span> <span style="color:#f87171;">${lNum}L</span>`;
  }

  const wrRaw = String(k.winrate_str || "0.0 % (0)");
  const wrEl = document.getElementById("kpiWinrate");
  const mWr = wrRaw.match(/^([^(]+)\(([^)]+)\)$/);
  if (mWr && CURRENT_LAYOUT === "new") {
    const netTxt = mWr[2].trim();
    const netCol = netTxt.startsWith("+") ? "#4ade80" : (netTxt.startsWith("-") ? "#f87171" : "#94a3b8");
    wrEl.innerHTML = `<span style="color:#fbbf24;">${escHtml(mWr[1].trim())}</span> <span style="font-size:15px; color:${netCol}; font-weight:700;">(${escHtml(netTxt)})</span>`;
  } else {
    wrEl.textContent = wrRaw;
  }

  const extraCard = document.getElementById("kpiExtraCard");
  const extraTitle = document.getElementById("kpiExtraTitle");
  const extraEl = document.getElementById("kpiExtraVal");
  const crest = document.getElementById("kpiRankCrest");

  extraTitle.textContent = isRanked ? (`Elo (${seasonTxt}):`) : "Quits / Disconnects:";
  if (isRanked && st.current_elo > 0) {
    const ti = _rankInfoForTierAndElo(st.rank_tier, st.current_elo);
    if (extraCard) {
      extraCard.style.setProperty("--kpi-accent", ti.color);
      extraCard.classList.add("has-rank-badge");
    }
    extraTitle.style.color = ti.light;
    extraEl.style.color = ti.color;
    extraEl.innerHTML = `<span style="color:${ti.color};">${st.current_elo}</span> <span style="font-size:15px; color:${ti.light}; font-weight:700;">· ${escHtml(ti.label)}</span>`;

    const prog = _rankProgressDetailsJS(st.current_elo);
    const badgeUri = st.rank_badge_uri || "";
    CURRENT_RANK_TOOLTIP_DATA = {
      ti,
      elo: Number(st.current_elo || 0),
      peak: Number(st.peak_elo || 0),
      prog
    };
    if (crest) {
      _bindRankBadgeHoverOnce();
      if (badgeUri) {
        crest.style.display = "inline-flex";
        crest.removeAttribute("title");
        crest.innerHTML = `<img src="${badgeUri}" alt="${escHtml(ti.label)}" />`;
      } else {
        crest.style.display = "none";
        crest.innerHTML = "";
      }
    }
  } else {
    if (extraCard) {
      extraCard.style.setProperty("--kpi-accent", isRanked ? "#94a3b8" : "#c084fc");
      extraCard.classList.remove("has-rank-badge");
    }
    extraTitle.style.color = "";
    extraEl.style.color = "";
    extraEl.textContent = k.extra_str || "0 Q / 0 DC";
    CURRENT_RANK_TOOLTIP_DATA = null;
    _hideRankBadgeTooltip();
    if (crest) {
      crest.style.display = "none";
      crest.innerHTML = "";
    }
  }

  // Zeitraum-Tabelle (für Klassik #treeBody UND Neu -> Verlauf/Tage #treeBodyNew)
  const sortedRowsDesc = [...(st.agg_rows || [])].sort((a, b) =>
    String(b.sort_key || "").localeCompare(String(a.sort_key || ""))
  );
  ["treeBody", "treeBodyNew"].forEach(tbId => {
    const tbody = document.getElementById(tbId);
    if (!tbody) return;
    tbody.innerHTML = "";
    sortedRowsDesc.forEach(grp => {
      const isOpen = OPEN_GROUPS.has(grp.sort_key);
      const tr = document.createElement("tr");
      tr.className = "group-row";
      const sign = grp.netto > 0 ? "+" : "";
      tr.innerHTML = `
        <td>${isOpen ? "▼" : "▶"} ${escHtml(grp.label)}</td>
        <td>${grp.matches}</td>
        <td style="color:#22c55e;">${grp.wins}</td>
        <td style="color:#ef4444;">${grp.losses}</td>
        <td>${grp.winrate.toFixed(1)} %</td>
        <td>${sign}${grp.netto}</td>
      `;
      tr.onclick = () => {
        if (OPEN_GROUPS.has(grp.sort_key)) OPEN_GROUPS.delete(grp.sort_key);
        else OPEN_GROUPS.add(grp.sort_key);
        renderState(STATE);
      };
      tbody.appendChild(tr);

      if (isOpen) {
        (grp.matches_list || []).forEach(m => {
          const ctr = document.createElement("tr");
          const outLower = (m.outcome || "OFFEN").toLowerCase();
          ctr.className = "child-row " + (outLower === "win" ? "win" : (outLower === "loss" ? "loss" : "open"));
          const stTxt = (m.stocks_me !== null && m.stocks_me !== undefined && m.stocks_opp !== null && m.stocks_opp !== undefined)
            ? `${m.stocks_me}:${m.stocks_opp}` : "-";
          const mapShort = (m.map_name || "-").slice(0, 10);
          ctr.innerHTML = `
            <td>&nbsp;&nbsp;&nbsp;${escHtml((m.time || "").slice(0,5))} vs. ${escHtml(m.opponent || "Gegner")}</td>
            <td><b>${escHtml(m.outcome || "OFFEN")}</b></td>
            <td>${m.outcome === "WIN" ? 1 : 0}</td>
            <td>${m.outcome === "LOSS" ? 1 : 0}</td>
            <td>${stTxt}</td>
            <td>${escHtml(mapShort)}</td>
          `;
          ctr.onclick = (ev) => {
            ev.stopPropagation();
            openMatchDetail(m.id);
          };
          tbody.appendChild(ctr);
        });
      }
    });
  });

  // NEUES LAYOUT: Schlanke Match-Liste mit Trennlinien & W/L-Badges (exakt wie auf dem Foto!)
  const nruList = document.getElementById("nruMatchList");
  if (nruList) {
    const recRev = [...(st.recent_matches || [])].reverse();
    if (!recRev.length) {
      nruList.innerHTML = `<div style="padding:22px 14px; text-align:center; font-size:12px; color:var(--text-muted);">Noch keine Matches in diesem Modus erfasst.</div>`;
    } else {
      nruList.innerHTML = recRev.map(m => {
        const out = String(m.outcome || "OFFEN").toUpperCase();
        const badgeCls = out === "WIN" ? "win" : (out === "LOSS" ? "loss" : "open");
        const badgeTxt = out === "WIN" ? "W" : (out === "LOSS" ? "L" : "?");
        const dtCompact = _formatMatchDateCompact(m.date, m.time);
        const stocksHint = (m.stocks_me !== null && m.stocks_me !== undefined && m.stocks_opp !== null && m.stocks_opp !== undefined)
          ? ` (${m.stocks_me}:${m.stocks_opp})` : "";
        const tipTitle = `${m.date || ""} ${m.time || ""} · vs. ${m.opponent || "Gegner"}${stocksHint}${m.map_name ? " · " + m.map_name : ""} (Klick für Details)`;
        return `
          <div class="nru-match-row" title="${escHtml(tipTitle)}" onclick="openMatchDetail('${escJs(m.id || "")}')">
            <span class="nru-dt">${escHtml(dtCompact)}</span>
            <span class="nru-opp">${escHtml(m.opponent || "Gegner")}</span>
            <span class="nru-wl-wrap">
              <span class="wl-sq ${badgeCls}">${badgeTxt}</span>
              <span class="nru-chev">⌄</span>
            </span>
          </div>
        `;
      }).join("");
    }
  }

  const logHeading = (isRanked ? "🏆 Ranked Matches" : (isCustom ? "⚔️ Custom 1v1 Matches" : "📜 Unranked 1v1 Matches"))
    + (st.active_profile ? ` [${st.active_profile}]` : "");
  document.getElementById("logTitle").textContent = logHeading;
  const ltNew = document.getElementById("logTitleNew");
  if (ltNew) ltNew.textContent = logHeading;

  const lines = (st.recent_matches || []).slice(-50).reverse().map(m => {
    const rTag = `[${m.reason || "Offen"}]`;
    return `[${m.time || ""}] ${(m.outcome || "").padEnd(4)} ${rTag.padEnd(15)} vs. ${m.opponent || "Gegner"}`;
  });
  const logStr = lines.join("\n");
  document.getElementById("logBox").value = logStr;
  const lbNew = document.getElementById("logBoxNew");
  if (lbNew) lbNew.value = logStr;

  const nBtn = document.getElementById("notifBtn");
  const pCnt = (st.pending_checks || []).length;
  nBtn.textContent = pCnt > 0 ? `🔔 Korrektur (${pCnt})` : "🔔 Korrektur";
  nBtn.style.color = pCnt > 0 ? "#fbbf24" : "var(--text-main)";
  const nbNew = document.getElementById("notifBadgeNew");
  if (nbNew) {
    nbNew.textContent = String(pCnt);
    nbNew.classList.toggle("show", pCnt > 0);
  }

  _applyRightPanelVisibility();
  const bgModEl = document.getElementById("bgModal");
  if (bgModEl && bgModEl.classList.contains("open")) {
    syncBgModalFields();
  }
  const hasProfiles = Array.isArray(st.profiles) && st.profiles.length > 0;
  if (hasProfiles) setTimeout(maybeOfferHistoryImport, 900);
  const updChk = document.getElementById("updateCheckChk");
  if (updChk) updChk.checked = st.update_check_enabled !== false;
  if (!UPDATE_SCHEDULED) { UPDATE_SCHEDULED = true; setTimeout(maybeCheckForUpdate, 3000); }
  if (!hasProfiles && !FIRST_RUN_SETUP_DISMISSED) {
    setTimeout(() => openFirstRunSetupModal(), 60);
  } else if (hasProfiles) {
    FIRST_RUN_SETUP_DISMISSED = true;
    const frMod = document.getElementById("firstRunSetupModal");
    if (frMod && frMod.classList.contains("open")) frMod.classList.remove("open");
  }

  const needGate = Boolean(
    st.active_mode === "Ranked" &&
    st.needs_ranked_id_prompt &&
    !st.brawlhalla_id &&
    ACTIVE_UI_TAB !== "search"
  );
  const gateEl = document.getElementById("rankedGateOverlay");
  if (gateEl) gateEl.classList.toggle("active", needGate);
  const lineCanvasEl = document.getElementById("lineChart");
  if (lineCanvasEl) lineCanvasEl.style.visibility = needGate ? "hidden" : "visible";
  if (needGate && st.active_profile && RANKED_SETUP_SHOWN_FOR !== st.active_profile) {
    RANKED_SETUP_SHOWN_FOR = st.active_profile;
    const profMod = document.getElementById("profileModal");
    const frMod = document.getElementById("firstRunSetupModal");
    if ((!profMod || !profMod.classList.contains("open")) && (!frMod || !frMod.classList.contains("open"))) {
      setTimeout(() => openRankedSetupModal(), 60);
    }
  }
  renderCharts();
  const obsMod = document.getElementById("obsModal");
  if (obsMod && obsMod.classList.contains("open")) {
    pyCall("get_obs_info").then(info => { if (info) renderObsModal(info, false); });
  }
}

function renderCharts() {
  if (!STATE || ACTIVE_UI_TAB === "search") return;
  if (_CHART_RAF) cancelAnimationFrame(_CHART_RAF);
  _CHART_RAF = requestAnimationFrame(() => {
    _CHART_RAF = null;
    drawBarChart();
    drawLineChart();
  });
}

let BAR_CHART_HITS = [];
let BAR_CHART_META = null;
let BAR_HOVER_IDX = -1;
let BAR_HOVER_BOUND = false;

function _hideBarChartTooltip() {
  const tip = document.getElementById("barChartTooltip");
  if (tip) tip.classList.remove("visible");
  const canvas = document.getElementById("barChart");
  if (canvas) canvas.style.cursor = "default";
}

function _updateBarChartTooltip(hit) {
  const tip = document.getElementById("barChartTooltip");
  const canvas = document.getElementById("barChart");
  if (!tip || !canvas || !hit) {
    _hideBarChartTooltip();
    return;
  }
  const sign = hit.netto > 0 ? "+" : "";
  const cls = hit.netto > 0 ? "pos" : (hit.netto < 0 ? "neg" : "neu");
  tip.innerHTML = `
    <div class="ct-main">
      <span>${escHtml(hit.label)}</span>
      <span class="ct-delta ${cls}">${sign}${hit.netto} Netto</span>
    </div>
    <div class="ct-sub">
      <span><b style="color:#4ade80;">${hit.wins}W</b> / <b style="color:#f87171;">${hit.losses}L</b></span>
      <span style="color:#facc15; font-weight:800;">${Number(hit.winrate || 0).toFixed(1)} %</span>
    </div>
    <div class="ct-time">🎮 ${hit.matches} ${hit.matches === 1 ? "Match" : "Matches"}</div>
  `;
  tip.classList.add("visible");
  const panel = canvas.parentElement;
  const pRect = panel.getBoundingClientRect();
  const cRect = canvas.getBoundingClientRect();
  const offX = cRect.left - pRect.left;
  const offY = cRect.top - pRect.top;
  const tw = tip.offsetWidth || 155;
  const th = tip.offsetHeight || 64;

  let left = offX + hit.cx + 14;
  if (left + tw > panel.clientWidth - 8) left = offX + hit.cx - tw - 14;
  left = Math.max(8, Math.min(panel.clientWidth - tw - 8, left));

  let top = offY + hit.topY - th - 10;
  if (top < 8) top = offY + hit.topY + 12;
  top = Math.max(8, Math.min(panel.clientHeight - th - 8, top));

  tip.style.left = Math.round(left) + "px";
  tip.style.top = Math.round(top) + "px";
}

function _bindBarChartHoverOnce() {
  if (BAR_HOVER_BOUND) return;
  const canvas = document.getElementById("barChart");
  if (!canvas) return;
  BAR_HOVER_BOUND = true;

  canvas.addEventListener("mousemove", (ev) => {
    if (!BAR_CHART_HITS.length || !BAR_CHART_META) {
      _hideBarChartTooltip();
      return;
    }
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    const m = BAR_CHART_META;
    if (mx < m.padL || mx > m.w - m.padR || my < m.padT - 8 || my > m.h - m.padB + 12) {
      if (BAR_HOVER_IDX !== -1) {
        BAR_HOVER_IDX = -1;
        _hideBarChartTooltip();
        drawBarChart();
      }
      return;
    }
    let bestIdx = -1;
    for (let i = 0; i < BAR_CHART_HITS.length; i++) {
      const h = BAR_CHART_HITS[i];
      if (mx >= h.x0 && mx <= h.x1) { bestIdx = i; break; }
    }
    if (bestIdx !== -1) {
      canvas.style.cursor = "pointer";
      const changed = (BAR_HOVER_IDX !== bestIdx);
      BAR_HOVER_IDX = bestIdx;
      if (changed) drawBarChart();
      _updateBarChartTooltip(BAR_CHART_HITS[bestIdx]);
    } else if (BAR_HOVER_IDX !== -1) {
      BAR_HOVER_IDX = -1;
      _hideBarChartTooltip();
      drawBarChart();
    }
  });

  canvas.addEventListener("mouseleave", () => {
    if (BAR_HOVER_IDX !== -1) {
      BAR_HOVER_IDX = -1;
      drawBarChart();
    }
    _hideBarChartTooltip();
  });
}

function drawBarChart() {
  const canvas = document.getElementById("barChart");
  if (!canvas) return;
  _bindBarChartHoverOnce();

  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(200, Math.floor(rect.width * dpr));
  canvas.height = Math.max(150, Math.floor(rect.height * dpr));
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  const w = rect.width, h = rect.height;
  ctx.clearRect(0, 0, w, h);

  BAR_CHART_HITS = [];
  BAR_CHART_META = null;

  const data = STATE.agg_rows || [];
  const profPrefix = STATE.active_profile ? `[${STATE.active_profile}] ` : "";
  const modePrefix = STATE.active_mode === "Ranked" ? `Ranked (${STATE.season || "Season"})` : (STATE.active_mode === "Custom" ? "Custom 1v1" : "Unranked 1v1");

  const isNewUi = (CURRENT_LAYOUT === "new");
  if (!isNewUi) {
    ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--text-main").trim() || "#f8fafc";
    ctx.font = "bold 12px 'Segoe UI', sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(`${profPrefix}${modePrefix}: Wins vs. Losses pro ${STATE.current_view || "Tag"}`, 42, 18);
  }

  ctx.fillStyle = "#22c55e";
  ctx.fillRect(w - 135, 9, 10, 10);
  ctx.fillStyle = "#cbd5e1";
  ctx.font = "11px 'Segoe UI', sans-serif";
  ctx.fillText("Wins", w - 120, 18);

  ctx.fillStyle = "#ef4444";
  ctx.fillRect(w - 75, 9, 10, 10);
  ctx.fillText("Losses", w - 60, 18);

  if (!data.length) {
    BAR_HOVER_IDX = -1;
    _hideBarChartTooltip();
    ctx.fillStyle = "#94a3b8";
    ctx.font = "12px 'Segoe UI', sans-serif";
    ctx.fillText("Noch keine Matches für dieses Profil/Ansicht vorhanden.", Math.max(24, w / 2 - 145), h / 2);
    return;
  }

  const padL = 42, padR = 18, padT = 32, padB = 28;
  const pw = Math.max(40, w - padL - padR);
  const ph = Math.max(40, h - padT - padB);
  const rawMax = Math.max(1, ...data.map(d => Math.max(Number(d.wins || 0), Number(d.losses || 0))));
  const yScale = _computeNiceIntScale(0, rawMax);
  const maxVal = Math.max(1, yScale.maxV);
  BAR_CHART_META = { padL, padR, padT, padB, pw, ph, w, h };

  yScale.ticks.forEach(val => {
    if (val < 0) return;
    const y = padT + ph - (val / maxVal) * ph;
    ctx.strokeStyle = val === 0 ? "rgba(148, 163, 184, 0.25)" : "rgba(148, 163, 184, 0.14)";
    ctx.lineWidth = val === 0 ? 1.1 : 0.9;
    ctx.setLineDash(val === 0 ? [] : [3, 3]);
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "10px 'Segoe UI', sans-serif";
    ctx.textAlign = "right";
    ctx.fillText(String(val), padL - 7, y + 3.5);
  });
  ctx.textAlign = "left";

  const n = data.length;
  const gw = pw / n;
  const bw = Math.min(26, Math.max(5, gw * 0.28));
  let lastLblX = -999;
  const lastCx = padL + (n - 0.5) * gw;

  data.forEach((d, idx) => {
    const cx = padL + (idx + 0.5) * gw;
    const wVal = Number(d.wins || 0);
    const lVal = Number(d.losses || 0);
    const wh = (wVal / maxVal) * ph;
    const lh = (lVal / maxVal) * ph;
    const isHov = (idx === BAR_HOVER_IDX);

    BAR_CHART_HITS.push({
      idx,
      cx,
      x0: padL + idx * gw,
      x1: padL + (idx + 1) * gw,
      topY: padT + ph - Math.max(wh, lh),
      label: String(d.label || ""),
      wins: wVal,
      losses: lVal,
      matches: Number(d.matches || (wVal + lVal)),
      netto: Number(d.netto ?? (wVal - lVal)),
      winrate: Number(d.winrate || 0)
    });

    if (isHov) {
      ctx.fillStyle = "rgba(56, 189, 248, 0.09)";
      ctx.beginPath();
      ctx.roundRect(padL + idx * gw + 2, padT, Math.max(8, gw - 4), ph, 6);
      ctx.fill();
    }

    ctx.fillStyle = isHov ? "#4ade80" : "#22c55e";
    if (wh > 0) {
      ctx.beginPath();
      ctx.roundRect(cx - bw - 2, padT + ph - wh, bw, wh, [5, 5, 0, 0]);
      ctx.fill();
    }

    ctx.fillStyle = isHov ? "#f87171" : "#ef4444";
    if (lh > 0) {
      ctx.beginPath();
      ctx.roundRect(cx + 2, padT + ph - lh, bw, lh, [5, 5, 0, 0]);
      ctx.fill();
    }

    ctx.fillStyle = "#f8fafc";
    ctx.font = "bold 10px 'Segoe UI', sans-serif";
    ctx.textAlign = "center";
    if (wVal > 0 && (gw >= 26 || isHov)) ctx.fillText(String(wVal), cx - bw / 2 - 2, padT + ph - wh - 4);
    if (lVal > 0 && (gw >= 26 || isHov)) ctx.fillText(String(lVal), cx + bw / 2 + 2, padT + ph - lh - 4);

    // Überlappungsfreie X-Achsen-Labels
    const isFirstOrLast = (idx === 0 || idx === n - 1);
    const canDrawMid = (!isFirstOrLast && (cx - lastLblX >= 58) && (lastCx - cx >= 54));
    if (isFirstOrLast || canDrawMid) {
      ctx.fillStyle = isHov ? "#f8fafc" : "#cbd5e1";
      ctx.font = isHov ? "bold 10px 'Segoe UI', sans-serif" : "10px 'Segoe UI', sans-serif";
      ctx.fillText(String(d.label).slice(0, 10), cx, padT + ph + 15);
      lastLblX = cx;
    }
  });
  ctx.textAlign = "left";
}

let LINE_CHART_HITS = [];
let LINE_CHART_META = null;
let LINE_HOVER_IDX = -1;
let LINE_HOVER_BOUND = false;

const RANK_PALETTE = {
  Valhallan: { main: "Valhallan", color: "#fb7185", light: "#fecdd3", dark: "#9f1239", rgb: "251, 113, 133" },
  Diamond:   { main: "Diamond",   color: "#2dd4bf", light: "#99f6e4", dark: "#0f766e", rgb: "45, 212, 191" },
  Platinum:  { main: "Platinum",  color: "#3b82f6", light: "#93c5fd", dark: "#1d4ed8", rgb: "59, 130, 246" },
  Gold:      { main: "Gold",      color: "#facc15", light: "#fef08a", dark: "#a16207", rgb: "250, 204, 21" },
  Silver:    { main: "Silver",    color: "#cbd5e1", light: "#f1f5f9", dark: "#475569", rgb: "203, 213, 225" },
  Bronze:    { main: "Bronze",    color: "#d97706", light: "#fdba74", dark: "#78350f", rgb: "217, 119, 6" },
  Tin:       { main: "Tin",       color: "#4ade80", light: "#86efac", dark: "#166534", rgb: "74, 222, 128" },
  Unranked:  { main: "Unranked",  color: "#94a3b8", light: "#cbd5e1", dark: "#334155", rgb: "148, 163, 184" }
};

function _eloToDetailedTierJS(elo) {
  const e = Math.round(Number(elo || 0));
  if (e <= 0) return { ...RANK_PALETTE.Unranked, sub: "", label: "Unranked" };
  if (e >= 2500) return { ...RANK_PALETTE.Valhallan, sub: "", label: "Valhallan" };
  if (e >= 2000) return { ...RANK_PALETTE.Diamond, sub: "", label: "Diamond" };
  if (e >= 1680) {
    const sub = String(Math.min(5, Math.floor((e - 1680) / 64) + 1));
    return { ...RANK_PALETTE.Platinum, sub, label: `Platinum ${sub}` };
  }
  if (e >= 1390) {
    const sub = String(Math.min(5, Math.floor((e - 1390) / 58) + 1));
    return { ...RANK_PALETTE.Gold, sub, label: `Gold ${sub}` };
  }
  if (e >= 1130) {
    const sub = String(Math.min(5, Math.floor((e - 1130) / 52) + 1));
    return { ...RANK_PALETTE.Silver, sub, label: `Silver ${sub}` };
  }
  if (e >= 910) {
    const sub = String(Math.min(5, Math.floor((e - 910) / 44) + 1));
    return { ...RANK_PALETTE.Bronze, sub, label: `Bronze ${sub}` };
  }
  const sub = String(e >= 720 ? Math.min(5, Math.floor((e - 720) / 38) + 1) : 0);
  return { ...RANK_PALETTE.Tin, sub, label: `Tin ${sub}` };
}

function _rankProgressDetailsJS(elo) {
  const e = Math.round(Number(elo || 0));
  if (e <= 0) return { nextSubText: "", nextMainText: "", subPct: 0 };
  if (e >= 2500) return { nextSubText: "Höchster Rang erreicht!", nextMainText: "", subPct: 100 };
  const bands = [
    { start: 720,  step: 38,  name: "Tin",      nextName: "Bronze 1",   nextMain: "Bronze",   nextAt: 910 },
    { start: 910,  step: 44,  name: "Bronze",   nextName: "Silver 1",   nextMain: "Silver",   nextAt: 1130 },
    { start: 1130, step: 52,  name: "Silver",   nextName: "Gold 1",     nextMain: "Gold",     nextAt: 1390 },
    { start: 1390, step: 58,  name: "Gold",     nextName: "Platinum 1", nextMain: "Platinum", nextAt: 1680 },
    { start: 1680, step: 64,  name: "Platinum", nextName: "Diamond",    nextMain: "Diamond",  nextAt: 2000 },
    { start: 2000, step: 500, name: "Diamond",  nextName: "Valhallan",  nextMain: "Valhallan", nextAt: 2500 }
  ];
  if (e < 720) {
    return {
      nextSubText: `noch ${720 - e} Elo bis Tin 1 (720)`,
      nextMainText: `noch ${910 - e} Elo bis Bronze (910)`,
      subPct: Math.max(0, Math.min(100, Math.round((e / 720) * 100)))
    };
  }
  const b = bands.find(x => e >= x.start && e < x.nextAt);
  if (!b) return { nextSubText: "", nextMainText: "", subPct: 100 };
  if (b.name === "Diamond") {
    return {
      nextSubText: `noch ${2500 - e} Elo bis Valhallan (2500)`,
      nextMainText: "",
      subPct: Math.max(0, Math.min(100, Math.round(((e - 2000) / 500) * 100)))
    };
  }
  const sub = Math.min(5, Math.floor((e - b.start) / b.step) + 1);
  const subStart = b.start + (sub - 1) * b.step;
  const subEnd = (sub < 5) ? (b.start + sub * b.step) : b.nextAt;
  const subPct = Math.max(0, Math.min(100, Math.round(((e - subStart) / Math.max(1, subEnd - subStart)) * 100)));
  const nextSubText = (sub < 5)
    ? `noch ${Math.max(1, subEnd - e)} Elo bis ${b.name} ${sub + 1} (${subEnd})`
    : `noch ${Math.max(1, b.nextAt - e)} Elo bis ${b.nextName} (${b.nextAt})`;
  const nextMainText = (sub < 5)
    ? `noch ${Math.max(1, b.nextAt - e)} Elo bis ${b.nextMain} (${b.nextAt})`
    : "";
  return { nextSubText, nextMainText, subPct };
}

function _rankInfoForTierAndElo(tierStr, elo) {
  const base = _eloToDetailedTierJS(elo);
  const raw = String(tierStr || "").trim();
  if (!raw || raw.toLowerCase() === "unranked") {
    const bBars = base.sub !== "" ? Math.max(0, Math.min(5, parseInt(base.sub, 10) || 0)) : 0;
    return { ...base, bars: bBars };
  }
  const low = raw.toLowerCase();
  const romMap = { i: "1", ii: "2", iii: "3", iv: "4", v: "5" };
  for (const key of ["Valhallan", "Diamond", "Platinum", "Gold", "Silver", "Bronze", "Tin"]) {
    if (low.includes(key.toLowerCase())) {
      const pal = RANK_PALETTE[key];
      if (key === "Diamond" || key === "Valhallan") {
        return { ...pal, sub: "", bars: 0, label: key };
      }
      let sub = "";
      const m = low.match(/\b([0-5])\b/);
      if (m) {
        sub = m[1];
      } else {
        const mr = low.match(/\b(i{1,3}|iv|v)\b/);
        if (mr) sub = romMap[mr[1]] || "";
      }
      if (!sub && base.main === key) sub = base.sub || "1";
      const bars = sub !== "" ? Math.max(0, Math.min(5, parseInt(sub, 10) || 0)) : 0;
      return { ...pal, sub, bars, label: sub !== "" ? `${key} ${sub}` : key };
    }
  }
  const bBars = base.sub !== "" ? Math.max(0, Math.min(5, parseInt(base.sub, 10) || 0)) : 0;
  return { ...base, bars: bBars };
}

let RANK_TOOLTIP_BOUND = false;
let CURRENT_RANK_TOOLTIP_DATA = null;

function _hideRankBadgeTooltip() {
  const tip = document.getElementById("rankBadgeTooltip");
  if (tip) tip.classList.remove("visible");
}

function _positionRankBadgeTooltip(anchorEl) {
  const tip = document.getElementById("rankBadgeTooltip");
  if (!tip || !anchorEl) return;
  const r = anchorEl.getBoundingClientRect();
  const tw = tip.offsetWidth || 225;
  const th = tip.offsetHeight || 96;
  let left = r.right - tw;
  if (left < 10) left = r.left;
  if (left + tw > window.innerWidth - 10) left = window.innerWidth - tw - 10;
  left = Math.max(10, left);
  let top = r.bottom + 8;
  if (top + th > window.innerHeight - 10) top = Math.max(10, r.top - th - 8);
  tip.style.left = Math.round(left) + "px";
  tip.style.top = Math.round(top) + "px";
}

function _showRankBadgeTooltip(anchorEl, dataOverride=null) {
  const tip = document.getElementById("rankBadgeTooltip");
  const d = dataOverride || CURRENT_RANK_TOOLTIP_DATA;
  if (!tip || !d) {
    _hideRankBadgeTooltip();
    return;
  }
  const hasBars = (d.ti.main !== "Diamond" && d.ti.main !== "Valhallan" && d.ti.main !== "Unranked");
  const filled = d.ti.bars || 0;
  const barsRow = hasBars
    ? `<div class="rt-bars-row">${[1,2,3,4,5].map(i => `<span class="rt-bar-seg ${i <= filled ? "gold" : ""}"></span>`).join("")}</div>`
    : "";
  const barLabel = hasBars ? `<span style="color:#fde047; font-size:11px; font-weight:800;">${filled} / 5 Balken</span>` : "";

  tip.style.borderColor = d.ti.color || "#3b82f6";
  tip.innerHTML = `
    <div style="display:flex; align-items:center; justify-content:space-between; gap:12px;">
      <span style="font-size:14px; font-weight:900; color:${d.ti.color};">${escHtml(d.ti.label)}</span>
      <span style="font-size:13px; font-weight:800; color:${d.ti.light};">${d.elo} Elo</span>
    </div>
    ${barsRow}
    <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-top:5px;">
      ${barLabel}
      ${d.peak > 0 ? `<span style="color:#94a3b8; font-size:10.5px;">Peak: <b style="color:#f8fafc;">${d.peak}</b></span>` : ""}
    </div>
    ${d.prog.nextSubText ? `<div style="margin-top:5px; font-size:11px; color:#cbd5e1;">▲ ${escHtml(d.prog.nextSubText)}</div>` : ""}
    ${d.prog.nextMainText ? `<div style="margin-top:2px; font-size:10.5px; color:#94a3b8;">🏆 ${escHtml(d.prog.nextMainText)}</div>` : ""}
  `;
  tip.classList.add("visible");
  _positionRankBadgeTooltip(anchorEl);
}

function _bindRankBadgeHoverOnce() {
  if (RANK_TOOLTIP_BOUND) return;
  const crest = document.getElementById("kpiRankCrest");
  if (!crest) return;
  RANK_TOOLTIP_BOUND = true;
  crest.addEventListener("mouseenter", () => _showRankBadgeTooltip(crest));
  crest.addEventListener("mousemove", () => {
    const tip = document.getElementById("rankBadgeTooltip");
    if (tip && tip.classList.contains("visible")) _positionRankBadgeTooltip(crest);
  });
  crest.addEventListener("mouseleave", () => _hideRankBadgeTooltip());
}

function _bindCustomRankTooltip(el, tipData) {
  if (!el || !tipData) return;
  el.addEventListener("mouseenter", () => _showRankBadgeTooltip(el, tipData));
  el.addEventListener("mousemove", () => {
    const tip = document.getElementById("rankBadgeTooltip");
    if (tip && tip.classList.contains("visible")) _positionRankBadgeTooltip(el);
  });
  el.addEventListener("mouseleave", () => _hideRankBadgeTooltip());
}

function _formatShortDateDE(dateStr) {
  if (!dateStr) return "";
  const m = String(dateStr).match(/^(\d{4})-(\d{2})-(\d{2})$/);
  return m ? `${m[3]}.${m[2]}.${m[1]}` : String(dateStr);
}

function _computeNiceEloScale(rawMin, rawMax, rankBands) {
  const rawSpan = Math.max(0, rawMax - rawMin);
  let step = rawSpan > 560 ? 200 : (rawSpan > 260 ? 100 : 50);

  // Relevante Rank-Grenzen in der Nähe sanft mit in den Sichtbereich nehmen (z. B. Platinum 1680 oder Diamond 2000)
  const lowerRank = [...rankBands].reverse().find(r => r.elo <= rawMin);
  const upperRank = rankBands.find(r => r.elo > rawMax);

  let loTarget = rawMin - Math.max(20, step * 0.4);
  let hiTarget = rawMax + Math.max(20, step * 0.4);
  if (lowerRank && (rawMin - lowerRank.elo) <= 85) {
    loTarget = Math.min(loTarget, lowerRank.elo);
  }
  if (upperRank && (upperRank.elo - rawMax) <= 85) {
    hiTarget = Math.max(hiTarget, upperRank.elo);
  }

  let minV = Math.max(600, Math.floor(loTarget / step) * step);
  let maxV = Math.ceil(hiTarget / step) * step;

  // Wenn > 6 Stufen entstehen, sauber auf nächstgrößere runde Stufe (50 -> 100 -> 200) hochskalieren
  while ((maxV - minV) / step > 6 && step < 200) {
    step = (step === 50) ? 100 : 200;
    minV = Math.max(600, Math.floor(loTarget / step) * step);
    maxV = Math.ceil(hiTarget / step) * step;
  }

  // Sicherstellen: mindestens 3 saubere Stufen für gute Lesbarkeit
  while ((maxV - minV) / step < 3) {
    maxV += step;
    if ((maxV - minV) / step < 3 && minV - step >= 600) {
      minV -= step;
    }
  }

  const ticks = [];
  for (let v = minV; v <= maxV + 0.001; v += step) {
    ticks.push(Math.round(v));
  }
  return { minV, maxV, step, ticks };
}

function _computeNiceIntScale(rawMin, rawMax) {
  let lo = Math.min(0, Math.floor(rawMin));
  let hi = Math.max(1, Math.ceil(rawMax));
  const span = Math.max(1, hi - lo);
  const candidates = [1, 2, 5, 10, 20, 25, 50, 100];
  let step = candidates[candidates.length - 1];
  for (const s of candidates) {
    if (span / s <= 5) { step = s; break; }
  }
  let minV = Math.floor(lo / step) * step;
  let maxV = Math.ceil(hi / step) * step;
  if (maxV === minV) maxV = minV + step;
  const ticks = [];
  for (let v = minV; v <= maxV; v += step) {
    ticks.push(v);
  }
  return { minV, maxV, step, ticks };
}

function _hideLineChartTooltip() {
  const tip = document.getElementById("lineChartTooltip");
  if (tip) tip.classList.remove("visible");
  const canvas = document.getElementById("lineChart");
  if (canvas) canvas.style.cursor = "default";
}

function _updateLineChartTooltip(hit) {
  const tip = document.getElementById("lineChartTooltip");
  const canvas = document.getElementById("lineChart");
  if (!tip || !canvas || !hit) {
    _hideLineChartTooltip();
    return;
  }

  if (hit.mode === "Ranked") {
    const tierInfo = _eloToDetailedTierJS(hit.elo);
    const tierLabel = hit.tier || tierInfo.label;
    let deltaHtml = `<span class="ct-delta neu">Start</span>`;
    if (hit.idx > 0) {
      const d = Number(hit.diff || 0);
      const cls = d > 0 ? "pos" : (d < 0 ? "neg" : "neu");
      const sym = d > 0 ? "▲ +" : (d < 0 ? "▼ " : "◆ ±");
      deltaHtml = `<span class="ct-delta ${cls}">${sym}${d}</span>`;
    }
    const dFmt = _formatShortDateDE(hit.date);
    const dtLine = [dFmt, hit.time || hit.label].filter(Boolean).join(" · ");
    tip.innerHTML = `
      <div class="ct-main">
        <span style="color:${tierInfo.color};">${hit.elo} Elo</span>
        ${deltaHtml}
      </div>
      <div class="ct-sub">
        <span style="color:${tierInfo.color}; font-weight:800;">🏆 ${tierLabel}</span>
        <span style="color:#94a3b8; font-size:10px;">Punkt #${hit.idx + 1}</span>
      </div>
      ${dtLine ? `<div class="ct-time">🕒 ${dtLine}</div>` : ""}
    `;
  } else {
    const valStr = (hit.val > 0 ? "+" : "") + hit.val;
    const isStart = hit.idx === 0;
    const badgeCls = isStart ? "neu" : (hit.is_win ? "pos" : "neg");
    const badgeTxt = isStart ? "Start" : (hit.is_win ? "WIN (+1)" : "LOSS (-1)");
    const oppTxt = (!isStart && hit.opponent) ? `vs. <b>${escHtml(hit.opponent)}</b>` : "Ausgangspunkt";
    const dFmt = _formatShortDateDE(hit.date);
    const dtLine = [dFmt, hit.time].filter(Boolean).join(" · ");
    tip.innerHTML = `
      <div class="ct-main">
        <span style="color:${hit.val >= 0 ? "#4ade80" : "#f87171"};">Kurs: ${valStr}</span>
        <span class="ct-delta ${badgeCls}">${badgeTxt}</span>
      </div>
      <div class="ct-sub">
        <span>${oppTxt}</span>
        ${!isStart ? `<span style="color:#94a3b8; font-size:10px;">Match #${hit.matchIdx}</span>` : ""}
      </div>
      ${dtLine ? `<div class="ct-time">🕒 ${dtLine}</div>` : ""}
    `;
  }

  tip.classList.add("visible");
  const panel = canvas.parentElement;
  const pRect = panel.getBoundingClientRect();
  const cRect = canvas.getBoundingClientRect();
  const offX = cRect.left - pRect.left;
  const offY = cRect.top - pRect.top;
  const tw = tip.offsetWidth || 160;
  const th = tip.offsetHeight || 66;

  let left = offX + hit.x + 14;
  if (left + tw > panel.clientWidth - 8) {
    left = offX + hit.x - tw - 14;
  }
  left = Math.max(8, Math.min(panel.clientWidth - tw - 8, left));

  let top = offY + hit.y - th - 12;
  if (top < 8) {
    top = offY + hit.y + 14;
  }
  top = Math.max(8, Math.min(panel.clientHeight - th - 8, top));

  tip.style.left = Math.round(left) + "px";
  tip.style.top = Math.round(top) + "px";
}

function _bindLineChartHoverOnce() {
  if (LINE_HOVER_BOUND) return;
  const canvas = document.getElementById("lineChart");
  if (!canvas) return;
  LINE_HOVER_BOUND = true;

  canvas.addEventListener("mousemove", (ev) => {
    if (!LINE_CHART_HITS.length || !LINE_CHART_META) {
      _hideLineChartTooltip();
      return;
    }
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    const m = LINE_CHART_META;

    if (mx < m.padL - 14 || mx > m.w - m.padR + 14 || my < m.padT - 10 || my > m.h - m.padB + 12) {
      if (LINE_HOVER_IDX !== -1) {
        LINE_HOVER_IDX = -1;
        _hideLineChartTooltip();
        drawLineChart();
      }
      return;
    }

    // Nächsten Punkt nach X-Koordinate finden (flüssiges Entlanggleiten wie bei Aktien-Charts)
    let bestIdx = -1;
    let bestDist = Infinity;
    for (let i = 0; i < LINE_CHART_HITS.length; i++) {
      const pt = LINE_CHART_HITS[i];
      const dx = Math.abs(mx - pt.x);
      const dy = Math.abs(my - pt.y);
      const score = dx + dy * 0.12;
      if (score < bestDist) {
        bestDist = score;
        bestIdx = i;
      }
    }

    const maxSnapX = LINE_CHART_HITS.length > 1
      ? Math.max(26, (m.pw / (LINE_CHART_HITS.length - 1)) * 0.75)
      : 48;
    if (bestIdx !== -1 && Math.abs(mx - LINE_CHART_HITS[bestIdx].x) <= maxSnapX) {
      canvas.style.cursor = "crosshair";
      const changed = (LINE_HOVER_IDX !== bestIdx);
      LINE_HOVER_IDX = bestIdx;
      if (changed) drawLineChart();
      _updateLineChartTooltip(LINE_CHART_HITS[bestIdx]);
    } else if (LINE_HOVER_IDX !== -1) {
      LINE_HOVER_IDX = -1;
      _hideLineChartTooltip();
      drawLineChart();
    }
  });

  canvas.addEventListener("mouseleave", () => {
    if (LINE_HOVER_IDX !== -1) {
      LINE_HOVER_IDX = -1;
      drawLineChart();
    }
    _hideLineChartTooltip();
  });
}

function drawLineChart() {
  const canvas = document.getElementById("lineChart");
  if (!canvas) return;
  _bindLineChartHoverOnce();

  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(200, Math.floor(rect.width * dpr));
  canvas.height = Math.max(150, Math.floor(rect.height * dpr));
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  const w = rect.width, h = rect.height;
  ctx.clearRect(0, 0, w, h);

  LINE_CHART_HITS = [];
  LINE_CHART_META = null;

  const profPrefix = STATE.active_profile ? `[${STATE.active_profile}] ` : "";
  const textMain = getComputedStyle(document.documentElement).getPropertyValue("--text-main").trim() || "#f8fafc";
  const accentCol = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() || "#38bdf8";

  // ==================== RANKED 1v1: ELO-VERLAUF (50er/100er STAFFELUNG + HOVER) ====================
  if (STATE.active_mode === "Ranked") {
    const eloPts = STATE.elo_series || [];
    if (CURRENT_LAYOUT !== "new") {
      ctx.fillStyle = textMain;
      ctx.font = "bold 12px 'Segoe UI', sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(`${profPrefix}Ranked 1v1 Elo-Verlauf (${STATE.season || "Season"})`, 52, 18);
    }

    if (!eloPts.length) {
      LINE_HOVER_IDX = -1;
      _hideLineChartTooltip();
      ctx.fillStyle = "#94a3b8";
      ctx.font = "12px 'Segoe UI', sans-serif";
      ctx.fillText("Noch keine Elo erfasst. Klicke oben rechts auf den ✏-Stift für Brawlhalla ID oder manuelle Elo.", Math.max(24, w / 2 - 255), h / 2);
      return;
    }

    const vals = eloPts.map(p => Number(p.elo || 0));
    const curElo = vals[vals.length - 1];
    const peakElo = Math.max(Number(STATE.peak_elo || 0), ...vals);
    const curRankInfo = _rankInfoForTierAndElo(STATE.rank_tier, curElo);

    ctx.fillStyle = curRankInfo.light || curRankInfo.color || "#facc15";
    ctx.font = "bold 11px 'Segoe UI', sans-serif";
    ctx.textAlign = "right";
    ctx.fillText(`Aktuell: ${curElo} (${curRankInfo.label})  |  Peak: ${peakElo}`, w - 12, 18);
    ctx.textAlign = "left";

    const RANK_BANDS = [
      { elo: 910,  label: "Bronze",    color: RANK_PALETTE.Bronze.color,    light: RANK_PALETTE.Bronze.light },
      { elo: 1130, label: "Silver",    color: RANK_PALETTE.Silver.color,    light: RANK_PALETTE.Silver.light },
      { elo: 1390, label: "Gold",      color: RANK_PALETTE.Gold.color,      light: RANK_PALETTE.Gold.light },
      { elo: 1680, label: "Platinum",  color: RANK_PALETTE.Platinum.color,  light: RANK_PALETTE.Platinum.light },
      { elo: 2000, label: "Diamond",   color: RANK_PALETTE.Diamond.color,   light: RANK_PALETTE.Diamond.light },
      { elo: 2500, label: "Valhallan", color: RANK_PALETTE.Valhallan.color, light: RANK_PALETTE.Valhallan.light }
    ];

    const rawMin = Math.min(...vals);
    const rawMax = Math.max(...vals);
    const scale = _computeNiceEloScale(rawMin, rawMax, RANK_BANDS);
    const { minV, maxV, ticks } = scale;

    // Volle Breite ohne Rechts-Lücke (padR = 16)
    const padL = 52, padR = 16, padT = 30, padB = 24;
    const pw = Math.max(40, w - padL - padR);
    const ph = Math.max(40, h - padT - padB);
    const yFor = (v) => padT + ph - ((v - minV) / (maxV - minV)) * ph;
    const xFor = (i) => eloPts.length === 1 ? (padL + pw * 0.5) : (padL + (i / (eloPts.length - 1)) * pw);

    LINE_CHART_META = { padL, padR, padT, padB, pw, ph, w, h };

    // Dezente farbige Rank-Zonen im Hintergrund (Platinum = Blau, Diamond = Türkis, Gold = Gold, ...)
    const zoneStops = [
      { min: 0,    max: 910,  color: "rgba(148, 163, 184, 0.03)" },
      { min: 910,  max: 1130, color: "rgba(217, 119, 6, 0.045)" },
      { min: 1130, max: 1390, color: "rgba(203, 213, 225, 0.04)" },
      { min: 1390, max: 1680, color: "rgba(250, 204, 21, 0.045)" },
      { min: 1680, max: 2000, color: "rgba(59, 130, 246, 0.055)" },
      { min: 2000, max: 2500, color: "rgba(45, 212, 191, 0.06)" },
      { min: 2500, max: 9999, color: "rgba(251, 113, 133, 0.06)" }
    ];
    zoneStops.forEach(z => {
      const lo = Math.max(minV, z.min);
      const hi = Math.min(maxV, z.max);
      if (hi > lo) {
        const yTop = yFor(hi);
        const yBot = yFor(lo);
        ctx.fillStyle = z.color;
        ctx.fillRect(padL, yTop, pw, yBot - yTop);
      }
    });

    const visibleRanks = RANK_BANDS.filter(rb => rb.elo >= minV && rb.elo <= maxV);

    // Einheitliche 50er- / 100er-Y-Rasterlinien (graue Beschriftung weicht zurück, falls Rang-Elo direkt daneben steht)
    ticks.forEach(v => {
      const y = yFor(v);
      const isCentury = (v % 100 === 0);
      const nearRank = visibleRanks.some(rb => Math.abs(yFor(rb.elo) - y) < 13);
      ctx.strokeStyle = isCentury ? "rgba(148, 163, 184, 0.20)" : "rgba(148, 163, 184, 0.10)";
      ctx.lineWidth = isCentury ? 1.05 : 0.85;
      ctx.setLineDash(isCentury ? [4, 3] : [2, 4]);
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
      ctx.setLineDash([]);

      if (!nearRank) {
        ctx.fillStyle = isCentury ? "#cbd5e1" : "#94a3b8";
        ctx.font = isCentury ? "bold 10.5px 'Segoe UI', sans-serif" : "10px 'Segoe UI', sans-serif";
        ctx.textAlign = "right";
        ctx.fillText(String(v), padL - 8, y + 3.5);
      }
    });

    // Offizielle Rank-Grenzen: benötigte Elo links an der Y-Achse + Rangname mittig auf der gestrichelten Linie im Hintergrund!
    const midX = padL + pw * 0.5;
    visibleRanks.forEach(rb => {
      const ry = yFor(rb.elo);
      const rankTitle = rb.label.toUpperCase();
      ctx.font = "800 10.5px 'Segoe UI', sans-serif";
      const tw = ctx.measureText(rankTitle).width;
      const gapHalf = (tw * 0.5) + 12;

      // Gestrichelte Linie links & rechts neben dem mittigen Rangnamen (sauber im Hintergrund)
      ctx.strokeStyle = rb.color;
      ctx.globalAlpha = 0.55;
      ctx.lineWidth = 1.3;
      ctx.setLineDash([6, 4]);
      if (midX - gapHalf > padL + 4) {
        ctx.beginPath(); ctx.moveTo(padL, ry); ctx.lineTo(midX - gapHalf, ry); ctx.stroke();
      }
      if (midX + gapHalf < w - padR - 4) {
        ctx.beginPath(); ctx.moveTo(midX + gapHalf, ry); ctx.lineTo(w - padR, ry); ctx.stroke();
      }
      ctx.setLineDash([]);

      // Rangname mittig auf der gestrichelten Linie, dezent im Hintergrund
      ctx.globalAlpha = 0.44;
      ctx.fillStyle = rb.light || rb.color;
      ctx.textAlign = "center";
      ctx.fillText(rankTitle, midX, ry + 3.8);

      // Benötigte Rang-Elo (z. B. 1680 / 2000 / 1390) klar farbig links auf der Y-Achse
      ctx.globalAlpha = 1.0;
      ctx.fillStyle = rb.light || rb.color;
      ctx.font = "bold 10.5px 'Segoe UI', sans-serif";
      ctx.textAlign = "right";
      ctx.fillText(String(rb.elo), padL - 8, ry + 3.5);
    });
    ctx.textAlign = "left";

    // Hit-Liste für Maus-Hover aufbauen
    let peakIdx = 0;
    for (let i = 0; i < eloPts.length; i++) {
      const p = eloPts[i];
      const eVal = Number(p.elo || 0);
      if (eVal >= Number(eloPts[peakIdx].elo || 0)) peakIdx = i;
      LINE_CHART_HITS.push({
        mode: "Ranked",
        idx: i,
        x: xFor(i),
        y: yFor(eVal),
        elo: eVal,
        diff: i === 0 ? 0 : (eVal - Number(eloPts[i - 1].elo || 0)),
        label: p.label || `#${i + 1}`,
        date: p.date || "",
        time: p.time || "",
        tier: p.tier || ""
      });
    }

    if (eloPts.length === 1) {
      const pt = LINE_CHART_HITS[0];
      ctx.strokeStyle = accentCol;
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(padL, pt.y); ctx.lineTo(w - padR, pt.y); ctx.stroke();
      ctx.fillStyle = accentCol;
      ctx.beginPath(); ctx.arc(pt.x, pt.y, LINE_HOVER_IDX === 0 ? 6.5 : 5, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = textMain;
      ctx.font = "bold 11px 'Segoe UI', sans-serif";
      ctx.textAlign = "center";
      const nextRank = RANK_BANDS.find(r => r.elo > curElo);
      const distTxt = nextRank ? ` (+${nextRank.elo - curElo} bis ${nextRank.label})` : "";
      ctx.fillText(`${curElo} Elo${distTxt}`, pt.x, pt.y - 10);
      ctx.textAlign = "left";
      return;
    }

    // Verlauf unter der Elo-Kurve
    const grad = ctx.createLinearGradient(0, padT, 0, padT + ph);
    grad.addColorStop(0, `rgba(${curRankInfo.rgb || "59, 130, 246"}, 0.22)`);
    grad.addColorStop(1, `rgba(${curRankInfo.rgb || "59, 130, 246"}, 0.0)`);
    ctx.fillStyle = grad;
    ctx.beginPath();
    LINE_CHART_HITS.forEach((pt, i) => {
      if (i === 0) ctx.moveTo(pt.x, pt.y); else ctx.lineTo(pt.x, pt.y);
    });
    ctx.lineTo(LINE_CHART_HITS[LINE_CHART_HITS.length - 1].x, padT + ph);
    ctx.lineTo(LINE_CHART_HITS[0].x, padT + ph);
    ctx.closePath();
    ctx.fill();

    // Hover-Fadenkreuz (hinter der Linie)
    if (LINE_HOVER_IDX >= 0 && LINE_HOVER_IDX < LINE_CHART_HITS.length) {
      const hp = LINE_CHART_HITS[LINE_HOVER_IDX];
      ctx.strokeStyle = "rgba(248, 250, 252, 0.28)";
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(hp.x, padT); ctx.lineTo(hp.x, padT + ph); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(padL, hp.y); ctx.lineTo(w - padR, hp.y); ctx.stroke();
      ctx.setLineDash([]);
    }

    // Segmente (Grün hoch, Rot runter, Gold gleich)
    for (let i = 1; i < LINE_CHART_HITS.length; i++) {
      const p1 = LINE_CHART_HITS[i - 1], p2 = LINE_CHART_HITS[i];
      ctx.strokeStyle = p2.diff > 0 ? "#22c55e" : (p2.diff < 0 ? "#ef4444" : "#facc15");
      ctx.lineWidth = 2.6;
      ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
    }

    // Punkte & saubere Beschriftungen (Start, Peak & Aktuell + Hover-Highlight)
    const lastIdx = LINE_CHART_HITS.length - 1;
    let lastDrawnX = -999;
    const finalX = LINE_CHART_HITS[lastIdx].x;

    LINE_CHART_HITS.forEach((pt, i) => {
      const isHovered = (i === LINE_HOVER_IDX);
      const isPeak = (i === peakIdx && peakIdx !== 0 && peakIdx !== lastIdx);
      const dotCol = i === 0 ? "#38bdf8" : (pt.diff > 0 ? "#22c55e" : (pt.diff < 0 ? "#ef4444" : "#facc15"));

      if (isHovered) {
        ctx.fillStyle = "rgba(250, 204, 21, 0.24)";
        ctx.beginPath(); ctx.arc(pt.x, pt.y, 10, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = dotCol;
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(pt.x, pt.y, 5.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      } else {
        ctx.fillStyle = dotCol;
        ctx.beginPath(); ctx.arc(pt.x, pt.y, isPeak ? 4.4 : 3.5, 0, Math.PI * 2); ctx.fill();
        if (isPeak) {
          ctx.strokeStyle = "#facc15";
          ctx.lineWidth = 1.4;
          ctx.beginPath(); ctx.arc(pt.x, pt.y, 6.2, 0, Math.PI * 2); ctx.stroke();
        }
      }

      // Nur Start, Aktuell und Peak direkt beschriften (restliche Werte sauber per Maus-Hover -> kein Zahlen-Salat!)
      if (!isHovered && (i === 0 || i === lastIdx || isPeak)) {
        ctx.fillStyle = isPeak ? "#facc15" : "#f8fafc";
        ctx.font = "bold 9.5px 'Segoe UI', sans-serif";
        ctx.textAlign = i === 0 ? "left" : (i === lastIdx ? "right" : "center");
        const lx = i === 0 ? pt.x - 4 : (i === lastIdx ? pt.x + 4 : pt.x);
        ctx.fillText(String(pt.elo), lx, pt.y - 9);
      }

      // X-Achsen-Zeitstempel ohne Überlappung
      const isFirstOrLast = (i === 0 || i === lastIdx);
      const canDrawMid = (!isFirstOrLast && (pt.x - lastDrawnX >= 56) && (finalX - pt.x >= 52));
      if (isFirstOrLast || canDrawMid) {
        ctx.fillStyle = isHovered ? "#f8fafc" : "#94a3b8";
        ctx.font = isHovered ? "bold 9.5px 'Segoe UI', sans-serif" : "9.5px 'Segoe UI', sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(pt.label, pt.x, padT + ph + 15);
        lastDrawnX = pt.x;
      }
    });
    ctx.textAlign = "left";
    return;
  }

  // ==================== UNRANKED / CUSTOM: MATCH-KURS AKTIEN-ANSICHT (+ CLEAN Y-TICKS & HOVER) ====================
  const pts = STATE.stock_series || [];
  if (CURRENT_LAYOUT !== "new") {
    ctx.fillStyle = textMain;
    ctx.font = "bold 12px 'Segoe UI', sans-serif";
    ctx.textAlign = "left";
    const modeLbl = STATE.active_mode === "Custom" ? "Custom 1v1 – " : "";
    ctx.fillText(`${profPrefix}${modeLbl}Match-Kurs pro Spiel (Aktien-Ansicht)`, 44, 18);
  }

  if (pts.length <= 1) {
    LINE_HOVER_IDX = -1;
    _hideLineChartTooltip();
    ctx.fillStyle = "#94a3b8";
    ctx.font = "12px 'Segoe UI', sans-serif";
    ctx.fillText("Noch keine Einzelspiele für den Kursverlauf vorhanden.", w / 2 - 140, h / 2);
    return;
  }

  const vals = pts.map(p => Number(p.val || 0));
  const curVal = vals[vals.length - 1];
  const peakVal = Math.max(...vals);
  ctx.fillStyle = curVal >= 0 ? "#4ade80" : "#f87171";
  ctx.font = "bold 11px 'Segoe UI', sans-serif";
  ctx.textAlign = "right";
  ctx.fillText(`Aktuell: ${curVal > 0 ? "+" : ""}${curVal}  |  Hoch: ${peakVal > 0 ? "+" : ""}${peakVal}`, w - 12, 18);
  ctx.textAlign = "left";

  const padL = 44, padR = 20, padT = 32, padB = 26;
  const pw = Math.max(40, w - padL - padR);
  const ph = Math.max(40, h - padT - padB);
  const iScale = _computeNiceIntScale(Math.min(...vals), Math.max(...vals));
  const { minV, maxV, ticks } = iScale;

  const yFor = (v) => padT + ph - ((v - minV) / (maxV - minV)) * ph;
  const xFor = (i) => padL + (i / (pts.length - 1)) * pw;
  LINE_CHART_META = { padL, padR, padT, padB, pw, ph, w, h };

  // Saubere ganzzahlige Y-Achse + hervorgehobene 0-Nulllinie
  ticks.forEach(v => {
    const y = yFor(v);
    const isZero = (v === 0);
    ctx.strokeStyle = isZero ? "rgba(56, 189, 248, 0.35)" : "rgba(148, 163, 184, 0.14)";
    ctx.lineWidth = isZero ? 1.2 : 0.9;
    ctx.setLineDash(isZero ? [5, 3] : [2, 4]);
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
    ctx.setLineDash([]);

    ctx.fillStyle = isZero ? "#cbd5e1" : "#94a3b8";
    ctx.font = isZero ? "bold 10px 'Segoe UI', sans-serif" : "10px 'Segoe UI', sans-serif";
    ctx.textAlign = "right";
    ctx.fillText((v > 0 ? "+" : "") + v, padL - 7, y + 3.5);
  });
  ctx.textAlign = "left";

  pts.forEach((p, i) => {
    LINE_CHART_HITS.push({
      mode: STATE.active_mode || "Unranked",
      idx: i,
      matchIdx: p.idx,
      x: xFor(i),
      y: yFor(Number(p.val || 0)),
      val: Number(p.val || 0),
      is_win: p.is_win,
      opponent: p.opponent || "",
      date: p.date || "",
      time: p.time || ""
    });
  });

  const grad = ctx.createLinearGradient(0, padT, 0, padT + ph);
  grad.addColorStop(0, "rgba(34, 197, 94, 0.24)");
  grad.addColorStop(1, "rgba(34, 197, 94, 0.0)");
  ctx.fillStyle = grad;
  ctx.beginPath();
  LINE_CHART_HITS.forEach((pt, i) => {
    if (i === 0) ctx.moveTo(pt.x, pt.y); else ctx.lineTo(pt.x, pt.y);
  });
  ctx.lineTo(LINE_CHART_HITS[LINE_CHART_HITS.length - 1].x, padT + ph);
  ctx.lineTo(LINE_CHART_HITS[0].x, padT + ph);
  ctx.closePath();
  ctx.fill();

  if (LINE_HOVER_IDX >= 0 && LINE_HOVER_IDX < LINE_CHART_HITS.length) {
    const hp = LINE_CHART_HITS[LINE_HOVER_IDX];
    ctx.strokeStyle = "rgba(248, 250, 252, 0.28)";
    ctx.lineWidth = 1;
    ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(hp.x, padT); ctx.lineTo(hp.x, padT + ph); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(padL, hp.y); ctx.lineTo(w - padR, hp.y); ctx.stroke();
    ctx.setLineDash([]);
  }

  for (let i = 1; i < LINE_CHART_HITS.length; i++) {
    const p1 = LINE_CHART_HITS[i - 1], p2 = LINE_CHART_HITS[i];
    ctx.strokeStyle = p2.is_win ? "#22c55e" : "#ef4444";
    ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
  }

  const lastIdx = LINE_CHART_HITS.length - 1;
  let lastDrawnX = -999;
  const finalX = LINE_CHART_HITS[lastIdx].x;

  LINE_CHART_HITS.forEach((pt, i) => {
    const isHovered = (i === LINE_HOVER_IDX);
    const dotCol = i === 0 ? "#38bdf8" : (pt.is_win ? "#22c55e" : "#ef4444");
    if (isHovered) {
      ctx.fillStyle = "rgba(56, 189, 248, 0.24)";
      ctx.beginPath(); ctx.arc(pt.x, pt.y, 9.5, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = dotCol;
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(pt.x, pt.y, 5.2, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else {
      ctx.fillStyle = dotCol;
      ctx.beginPath(); ctx.arc(pt.x, pt.y, 3.5, 0, Math.PI * 2); ctx.fill();
    }

    if (!isHovered && (pts.length <= 14 || i === lastIdx)) {
      ctx.fillStyle = "#e2e8f0";
      ctx.font = "bold 9.5px 'Segoe UI', sans-serif";
      ctx.textAlign = "center";
      ctx.fillText((pt.val > 0 ? "+" : "") + pt.val, pt.x, pt.y - 8);
    }
    const isFirstOrLast = (i === 0 || i === lastIdx);
    const canDrawMid = (!isFirstOrLast && (pt.x - lastDrawnX >= 48) && (finalX - pt.x >= 44));
    if (isFirstOrLast || canDrawMid) {
      ctx.fillStyle = isHovered ? "#f8fafc" : "#94a3b8";
      ctx.font = "9.5px 'Segoe UI', sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(i === 0 ? "Start" : `#${pt.matchIdx}`, pt.x, padT + ph + 15);
      lastDrawnX = pt.x;
    }
  });
  ctx.textAlign = "left";
}

async function onProfileChanged() {
  const val = document.getElementById("profileSelect").value;
  const st = await pyCall("select_profile", val);
  renderState(st);
}

async function addProfilePrompt() {
  openProfileModal(true);
}

async function deleteCurrentProfile() {
  if (!STATE || !STATE.active_profile) return;
  if (!confirm(`Profil '${STATE.active_profile}' wirklich löschen?`)) return;
  const st = await pyCall("delete_profile", STATE.active_profile);
  renderState(st);
}

async function onAutoSwitchChanged() {
  const checked = document.getElementById("autoSwitchChk").checked;
  const st = await pyCall("set_auto_switch", checked);
  renderState(st);
}

let ACTIVE_UI_TAB = "dashboard";

function setDashboardTabVisible(showSearch) {
  _hideRankBadgeTooltip();
  ACTIVE_UI_TAB = showSearch ? "search" : "dashboard";
  const dash = document.getElementById("dashboardView");
  const ps = document.getElementById("playerSearchView");
  if (dash) dash.style.display = showSearch ? "none" : "";
  if (ps) ps.style.display = showSearch ? "flex" : "none";

  const curMode = (STATE && STATE.active_mode) || "Unranked";
  const isRanked = curMode === "Ranked";
  const isCustom = curMode === "Custom";
  const isUnranked = !isRanked && !isCustom;
  const tU = document.getElementById("tabUnranked");
  const tR = document.getElementById("tabRanked");
  const tC = document.getElementById("tabCustom");
  const tS = document.getElementById("tabSearch");
  if (tU) tU.className = "mode-tab" + (!showSearch && isUnranked ? " active" : "");
  if (tR) tR.className = "mode-tab" + (!showSearch && isRanked ? " active ranked" : "");
  if (tC) tC.className = "mode-tab" + (!showSearch && isCustom ? " active custom" : "");
  if (tS) tS.className = "mode-tab" + (showSearch ? " active" : "");
  scheduleContourLayout();
  const rc = document.getElementById("rankedControls");
  if (rc) rc.className = "ranked-box" + (!showSearch && isRanked ? " visible" : "");
  const sbU = document.getElementById("sbUnranked");
  const sbR = document.getElementById("sbRanked");
  const sbC = document.getElementById("sbCustom");
  const sbS = document.getElementById("sbSearch");
  if (sbU) sbU.className = "sb-btn" + (!showSearch && isUnranked ? " active" : "");
  if (sbR) sbR.className = "sb-btn" + (!showSearch && isRanked ? " active ranked" : "");
  if (sbC) sbC.className = "sb-btn" + (!showSearch && isCustom ? " active custom" : "");
  if (sbS) sbS.className = "sb-btn" + (showSearch ? " active" : "");
  const nra = document.getElementById("newRankedActions");
  if (nra) nra.style.display = (!showSearch && isRanked) ? "flex" : "none";
}

async function openPlayerSearchTab() {
  setDashboardTabVisible(true);
  await loadRecentOpponentsForSearch();
}

async function jumpToPlayerSearch(queryStr) {
  closeModal("detailModal");
  await openPlayerSearchTab();
  const inp = document.getElementById("psQueryInput");
  if (inp && queryStr) {
    inp.value = queryStr;
    await runPlayerSearch();
  }
}

async function loadRecentOpponentsForSearch() {
  const bar = document.getElementById("psRecentBar");
  if (!bar) return;
  const res = await pyCall("get_recent_opponents");
  if (!res) return;
  const pills = [];
  if (res.my_profile && res.my_brawlhalla_id) {
    const myId = String(res.my_brawlhalla_id).replace(/'/g, "\\'");
    pills.push(`<button class="ps-pill" style="border-color:#22c55e; color:#86efac;" onclick="quickSearchPlayer('${escJs(res.my_brawlhalla_id)}')">⭐ Mein Profil (${escHtml(res.my_profile)}) <span class="copy-id" style="font-size:10px; opacity:0.9;" title="ID kopieren" onclick="copyIdText('${escJs(res.my_brawlhalla_id)}', this, event)">#${escHtml(res.my_brawlhalla_id)}</span></button>`);
  }
  (res.opponents || []).forEach(op => {
    const q = String(op.acc_id || op.name || "").replace(/'/g, "\\'");
    const safeOpId = String(op.acc_id || "").replace(/'/g, "\\'");
    const idHtml = op.acc_id ? ` <span class="copy-id" style="color:var(--text-muted); font-size:10px;" title="ID kopieren" onclick="copyIdText('${safeOpId}', this, event)">#${op.acc_id}</span>` : "";
    const wlTag = ` (${op.wins}W/${op.losses}L)`;
    pills.push(`<button class="ps-pill" onclick="quickSearchPlayer('${escJs(op.acc_id || op.name || "")}')">${escHtml(op.name)}${wlTag}${idHtml}</button>`);
  });
  bar.innerHTML = pills.length
    ? `<span style="font-size:11px; color:var(--text-muted); font-weight:700;">Schnellauswahl:</span> ${pills.join("")}`
    : `<span style="font-size:11px; color:var(--text-muted);">Tipp: Gib einen Ingame-Namen oder eine numerische Brawlhalla-ID ein.</span>`;
}

async function quickSearchPlayer(q) {
  const inp = document.getElementById("psQueryInput");
  if (inp) inp.value = q;
  await runPlayerSearch();
}

let PS_REQ_SEQ = 0;

function _fmtCacheClock(tsSec) {
  if (!tsSec) return "";
  const d = new Date(Number(tsSec) * 1000);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function extractBrawlhallaIdFromInputJS(raw) {
  const q = String(raw || "").trim();
  if (!q) return "";
  if (/^#?\d{4,12}$/.test(q)) return q.replace(/^#/, "");
  const m1 = q.match(/(?:corehalla\.com|brawlhalla\.com|brawlhalla\.fr|brawlhub\.com|brawldb\.com)[^\s]*?(?:\/(?:player|players|profile|stats\/player)\/|[?&](?:brawlhalla_id|player_id|id)=)(\d{4,12})/i);
  if (m1) return m1[1];
  if (/https?:\/\/|corehalla/i.test(q)) {
    const m2 = q.match(/(?:\/player\/|[?&](?:brawlhalla_id|player_id|id)=)(\d{4,12})/i);
    if (m2) return m2[1];
    const m3 = q.match(/\/(\d{5,12})(?:[/?#]|$)/);
    if (m3) return m3[1];
  }
  return "";
}

function handlePsUrlPaste() {
  const inp = document.getElementById("psQueryInput");
  if (!inp) return;
  const raw = (inp.value || "").trim();
  if (!raw || /^#?\d{4,12}$/.test(raw)) return;
  const bid = extractBrawlhallaIdFromInputJS(raw);
  if (bid) {
    inp.value = bid;
    runPlayerSearch(false);
  }
}

async function openCorehallaSearch(overrideQuery=null) {
  const inp = document.getElementById("psQueryInput");
  const q = overrideQuery !== null ? String(overrideQuery) : (inp ? inp.value.trim() : "");
  const res = await pyCall("open_corehalla_search", q);
  const msgEl = document.getElementById("psStatusMsg");
  if (msgEl && res && res.message) {
    msgEl.style.color = res.ok ? "var(--accent)" : "#fca5a5";
    msgEl.textContent = res.message;
  }
}

function renderPlayerSearchError(msg, retryActionJs, h2h, diagText="", localPlayer=null, targetId="") {
  const msgEl = document.getElementById("psStatusMsg");
  const resEl = document.getElementById("psResultArea");
  const coreTarget = String(targetId || (localPlayer && localPlayer.brawlhalla_id) || "").trim();
  const coreOnClick = coreTarget
    ? `openCorehallaSearch('${escJs(coreTarget)}')`
    : "openCorehallaSearch()";
  const coreBtnLabel = coreTarget ? `🌐 Profil #${escHtml(coreTarget)} auf Corehalla` : "🌐 Auf Corehalla suchen";

  if (msgEl) {
    msgEl.style.color = "#fca5a5";
    const diagHtml = diagText ? `<div class="ps-diag-tag">${escHtml(diagText)}</div>` : "";
    msgEl.innerHTML = `
      <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; background:rgba(239,68,68,0.12); border:1px solid rgba(239,68,68,0.35); border-radius:10px; padding:9px 12px;">
        <div style="flex:1; min-width:220px;">
          <div>⚠ ${escHtml(msg || "Abruf fehlgeschlagen.")}</div>
          ${diagHtml}
        </div>
        <div style="display:flex; gap:6px; flex-wrap:wrap; flex-shrink:0;">
          <button style="padding:5px 10px; font-size:11.5px; color:var(--accent);" onclick="${coreOnClick}">${coreBtnLabel}</button>
          <button style="padding:5px 10px; font-size:11.5px; color:#f8fafc;" onclick="${retryActionJs}">🔄 Erneut versuchen</button>
        </div>
      </div>
    `;
  }
  if (!resEl) return;
  const hasH2h = Boolean(h2h && h2h.games > 0);
  const hasLocal = Boolean(localPlayer && (localPlayer.name || localPlayer.brawlhalla_id));
  if (hasLocal || hasH2h) {
    const lpName = (localPlayer && localPlayer.name) ? localPlayer.name : (coreTarget ? `Spieler #${coreTarget}` : "Lokaler Gegner");
    const lpId = coreTarget || "";
    const lpRating = Number((localPlayer && localPlayer.rating) || 0);
    const lpTier = (localPlayer && localPlayer.tier) ? localPlayer.tier : "";
    const lpReg = (localPlayer && localPlayer.region) ? localPlayer.region : "";
    const lpSrc = (localPlayer && localPlayer.source) ? localPlayer.source : "Lokal";
    const hGames = Number((h2h && h2h.games) || 0);
    const hWins = Number((h2h && h2h.wins) || 0);
    const hLosses = Number((h2h && h2h.losses) || 0);
    const hWr = hGames > 0 ? ((hWins / hGames) * 100).toFixed(0) : "0";

    const oppLegends = (h2h && Array.isArray(h2h.opp_legends)) ? h2h.opp_legends : [];
    const oppLgHtml = oppLegends.length
      ? oppLegends.map(x => `<span class="ver-badge" style="color:var(--accent);">${escHtml(x.name)} (${x.games}×)</span>`).join(" ")
      : `<span style="color:var(--text-muted); font-size:12px;">Keine Legenden-Daten vorhanden</span>`;

    const h2hRows = hasH2h
      ? (h2h.matches || []).slice(0, 8).map(m => `
          <div class="acc-row" style="cursor:pointer;" onclick="openMatchDetail('${String(m.id).replace(/'/g, "\\'")}')">
            <span>
              <b style="color:${m.outcome === "WIN" ? "#22c55e" : (m.outcome === "LOSS" ? "#ef4444" : "#f59e0b")};">${m.outcome}</b>
              <span style="color:var(--text-muted); font-size:11px;"> ${m.date} · ${m.mode} · ${m.map_name || "-"}</span>
            </span>
            <span style="font-size:11.5px; color:var(--accent);">${m.stocks_str || ""} (${escHtml(m.opp_legend || "-")})</span>
          </div>
        `).join("")
      : `<div style="color:var(--text-muted); font-size:12px;">Noch keine gespeicherten Matches im aktiven Profil gegen diesen Spieler.</div>`;

    const eloBadgeHtml = lpRating > 0
      ? `<span class="ver-badge" style="color:#facc15; border-color:rgba(250,204,21,0.4);">🏆 ${lpRating} Elo${lpTier ? " · " + escHtml(lpTier) : ""}</span>`
      : `<span class="ver-badge" style="color:var(--text-muted);">Lokale Übersicht</span>`;

    resEl.innerHTML = `
      <div class="ps-profile-hdr" style="margin-top:12px;">
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
          <span style="font-size:19px; font-weight:900;">${escHtml(lpName)}</span>
          ${lpId ? `<span class="ver-badge copy-id" title="Klicken zum Kopieren" onclick="copyIdText('${escJs(lpId)}', this, event)">ID #${escHtml(lpId)} 📋</span>` : ""}
          ${eloBadgeHtml}
          ${lpReg ? `<span class="ver-badge">${escHtml(lpReg)}</span>` : ""}
          <span class="ver-badge" style="color:#94a3b8;">📁 ${escHtml(lpSrc)}</span>
        </div>
        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
          <button style="padding:5px 10px; font-size:11.5px; color:var(--accent);" onclick="${coreOnClick}">🌐 Auf Corehalla öffnen</button>
          <button style="padding:5px 10px; font-size:11.5px;" onclick="${retryActionJs}">🔄 API erneut prüfen</button>
        </div>
      </div>

      <div class="ps-card" style="margin-top:10px;">
        <div class="ps-card-title">🥊 Lokale Bilanz gegen ${escHtml(lpName)}: <span style="color:#4ade80;">${hWins}W</span> / <span style="color:#f87171;">${hLosses}L</span>${hGames > 0 ? ` (${hWr} % in ${hGames} ${hGames === 1 ? "Match" : "Matches"})` : ""}</div>
        <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-bottom:10px;">
          <span style="font-size:11.5px; color:var(--text-muted); font-weight:700;">Gespielte Legenden gegen dich:</span>
          ${oppLgHtml}
        </div>
        ${h2hRows}
      </div>
    `;
  } else {
    resEl.innerHTML = "";
  }
}

async function runPlayerSearch(forceRefresh=false) {
  const inpEl = document.getElementById("psQueryInput");
  let q = (inpEl ? inpEl.value : "").trim();
  const extractedFromUrl = (q && !/^#?\d{4,12}$/.test(q)) ? extractBrawlhallaIdFromInputJS(q) : "";
  if (extractedFromUrl) {
    q = extractedFromUrl;
    if (inpEl) inpEl.value = extractedFromUrl;
  }
  const reg = (document.getElementById("psRegionSelect").value || "EU").trim();
  const msgEl = document.getElementById("psStatusMsg");
  const candEl = document.getElementById("psCandidates");
  const resEl = document.getElementById("psResultArea");
  if (!q) {
    if (msgEl) { msgEl.style.color = "var(--accent)"; msgEl.textContent = "Bitte einen Namen, eine Brawlhalla-ID oder einen Corehalla-Link eingeben."; }
    return;
  }
  const mySeq = ++PS_REQ_SEQ;
  if (msgEl) {
    msgEl.style.color = "var(--accent)";
    msgEl.textContent = `⏳ Suche '${q}' über Brawlhalla API v1 (inkl. Auto-Retry)...`;
  }
  if (candEl) candEl.innerHTML = "";
  const resp = await pyCall("search_player_stats", q, reg, !!forceRefresh);
  if (mySeq !== PS_REQ_SEQ) return;

  if (!resp) {
    renderPlayerSearchError("Keine Antwort vom Backend.", "runPlayerSearch(true)", null);
    return;
  }
  if (resp.status === "profile" && resp.profile) {
    const p = resp.profile;
    if (msgEl) {
      if (p.stale_fallback) {
        msgEl.style.color = "#fbbf24";
        msgEl.textContent = `🟡 ${p.notice || "API kurzzeitig gestört – letzter gespeicherter Stand geladen."}`;
      } else if (p.notice) {
        msgEl.style.color = "#fbbf24";
        msgEl.textContent = `🟡 ${p.notice}`;
      } else if (p.from_cache) {
        msgEl.style.color = "#4ade80";
        msgEl.textContent = `⚡ ${p.name} (ID #${p.brawlhalla_id}) aus Schnell-Cache geladen (Stand ${_fmtCacheClock(p.cached_at)})`;
      } else {
        msgEl.style.color = "#4ade80";
        msgEl.textContent = `✅ Spielerprofil live geladen: ${p.name} (ID #${p.brawlhalla_id})${p.transport ? " [" + p.transport + "]" : ""}`;
      }
    }
    renderPlayerSearchProfile(p, resp.h2h);
    _psMaybeCompletePartial(p, mySeq, 0);
  } else if (resp.status === "candidates" && (resp.candidates || []).length) {
    if (msgEl) { msgEl.style.color = "var(--accent)"; msgEl.textContent = `${resp.candidates.length} Treffer gefunden – bitte Spieler anklicken:`; }
    if (resEl) resEl.innerHTML = "";
    candEl.innerHTML = resp.candidates.map(c => {
      const cRating = Number(c.rating || 0);
      const cRank = _rankInfoForTierAndElo(c.tier, cRating);
      const cColor = cRating > 0 ? cRank.color : "#94a3b8";
      const cBannerHtml = c.rank_badge_uri
        ? `<img class="ps-cand-banner" src="${c.rank_badge_uri}" alt="${escHtml(cRank.label)}" />`
        : "";
      return `
      <div class="ps-cand-card" style="border-color:color-mix(in srgb, ${cColor} 42%, var(--border));" onclick="loadPlayerProfileById('${String(c.brawlhalla_id).replace(/'/g, "\\'")}', false)">
        <div style="min-width:0; flex:1;">
          <div style="font-weight:800; font-size:14px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${escHtml(c.name || "Unbekannt")}</div>
          <div style="font-size:12px; color:${cColor}; font-weight:700; margin-top:3px;">${cRating > 0 ? `${cRating} Elo · ${escHtml(cRank.label)}` : "Unranked"}</div>
          <div style="font-size:11px; color:var(--text-muted); margin-top:2px;"><span class="copy-id" title="ID kopieren" onclick="copyIdText('${String(c.brawlhalla_id).replace(/'/g, "\\'")}', this, event)">ID #${c.brawlhalla_id} 📋</span> · Region: ${escHtml(c.region || "-")}</div>
        </div>
        ${cBannerHtml}
      </div>`;
    }).join("");
  } else {
    if (resp.retry_id && _psIsRetryable(resp) && _psScheduleAutoRetry(String(resp.retry_id), 0, mySeq)) return;
    const retryAction = resp.retry_id
      ? `loadPlayerProfileById('${String(resp.retry_id).replace(/'/g, "\\'")}', true)`
      : "runPlayerSearch(true)";
    renderPlayerSearchError(
      resp.message || "Kein Spieler gefunden.",
      retryAction,
      resp.h2h,
      resp.diag || "",
      resp.local_player || null,
      resp.retry_id || ""
    );
  }
}

// v0.93: Die Brawlhalla-API meldet Spieler oft nur kurzzeitig als "nicht gefunden" oder antwortet mit 5xx.
// Statt sofort aufzugeben, wird automatisch mehrfach mit wachsender Pause neu geladen (sichtbarer Countdown).
const PS_AUTO_RETRY_DELAYS = [3, 6, 12];
function _psIsRetryable(resp) {
  const t = `${(resp && resp.message) || ""} ${(resp && resp.diag) || ""}`;
  return /HTTP (404|408|429|5\d\d)|Verbindungsfehler|keine Antwort|timed out|Timeout|nicht erreichbar/i.test(t);
}
function _psScheduleAutoRetry(bid, attempt, seq) {
  const msgEl = document.getElementById("psStatusMsg");
  if (attempt >= PS_AUTO_RETRY_DELAYS.length) return false;
  let left = PS_AUTO_RETRY_DELAYS[attempt];
  const tick = () => {
    if (seq !== PS_REQ_SEQ) return;                     // neue Suche gestartet -> abbrechen
    if (left <= 0) { loadPlayerProfileById(bid, true, attempt + 1); return; }
    if (msgEl) {
      msgEl.style.color = "#fbbf24";
      msgEl.textContent = `🔄 Brawlhalla-API antwortet gerade nicht zuverlässig – neuer Versuch in ${left} s (${attempt + 1}/${PS_AUTO_RETRY_DELAYS.length})…`;
    }
    left -= 1;
    setTimeout(tick, 1000);
  };
  tick();
  return true;
}

async function loadPlayerProfileById(bid, forceRefresh=false, autoAttempt=0) {
  const msgEl = document.getElementById("psStatusMsg");
  const candEl = document.getElementById("psCandidates");
  const mySeq = ++PS_REQ_SEQ;
  if (msgEl) {
    msgEl.style.color = "var(--accent)";
    msgEl.textContent = `⏳ Lade vollständige Stats für ID #${bid}${forceRefresh ? " (Live-Reload)" : ""}...`;
  }
  if (candEl) candEl.innerHTML = "";
  const resp = await pyCall("load_player_profile_by_id", bid, !!forceRefresh);
  if (mySeq !== PS_REQ_SEQ) return;

  if (resp && resp.status === "profile" && resp.profile) {
    const p = resp.profile;
    if (msgEl) {
      if (p.stale_fallback || p.notice) {
        msgEl.style.color = "#fbbf24";
        msgEl.textContent = `🟡 ${p.notice}`;
      } else if (p.from_cache) {
        msgEl.style.color = "#4ade80";
        msgEl.textContent = `⚡ ${p.name} (ID #${p.brawlhalla_id}) aus Schnell-Cache (Stand ${_fmtCacheClock(p.cached_at)})`;
      } else {
        msgEl.style.color = "#4ade80";
        msgEl.textContent = `✅ Spielerprofil live geladen: ${p.name} (ID #${p.brawlhalla_id})${p.transport ? " [" + p.transport + "]" : ""}`;
      }
    }
    renderPlayerSearchProfile(p, resp.h2h);
    _psMaybeCompletePartial(p, mySeq, autoAttempt);
  } else {
    const safeBid = String(bid || "").replace(/'/g, "\\'");
    if (_psIsRetryable(resp) && _psScheduleAutoRetry(String(bid || ""), autoAttempt, mySeq)) return;
    renderPlayerSearchError(
      (resp && resp.message) || "Fehler beim Laden.",
      `loadPlayerProfileById('${safeBid}', true)`,
      resp && resp.h2h,
      (resp && resp.diag) || "",
      (resp && resp.local_player) || null,
      (resp && resp.retry_id) || String(bid || "")
    );
  }
}

// Unvollständiges Profil (allgemeine Stats fehlten) -> nach kurzer Pause einmal still vervollständigen
function _psMaybeCompletePartial(p, seq, autoAttempt) {
  if (!p || !p.partial || autoAttempt >= PS_AUTO_RETRY_DELAYS.length) return;
  const bid = String(p.brawlhalla_id || "");
  if (!bid) return;
  setTimeout(() => { if (seq === PS_REQ_SEQ) loadPlayerProfileById(bid, true, autoAttempt + 1); }, 5000);
}

let PS_LAST_PROFILE = null;
let PS_WEAPON_SORT = { key: "time_held_sec", dir: -1 };

function sortPsWeapons(key) {
  if (PS_WEAPON_SORT.key === key) PS_WEAPON_SORT.dir *= -1;
  else PS_WEAPON_SORT = { key, dir: key === "name" ? 1 : -1 };
  const body = document.getElementById("psWeaponsCardBody");
  if (body && PS_LAST_PROFILE) body.innerHTML = renderPlayerSearchWeaponsCard(PS_LAST_PROFILE);
}

function renderPlayerSearchWeaponsCard(p) {
  const rows = (p && Array.isArray(p.weapons)) ? p.weapons.slice() : [];
  const meta = (p && p.weapons_meta) || {};
  if (!rows.length) {
    const hint = meta.has_weapon_fields === false
      ? "Die API liefert für dieses Profil derzeit keine Waffen-Details."
      : "Noch keine Waffen-Daten im Cache – klicke oben auf „🔄 Live aktualisieren“, um sie nachzuladen.";
    return `<div style="color:var(--text-muted); font-size:12px;">${hint}</div>`;
  }

  const mostPlayed = rows.reduce((best, r) => (!best || Number(r.time_held_sec || 0) > Number(best.time_held_sec || 0)) ? r : best, null);
  const dmgPool = rows.filter(r => Number(r.time_held_sec || 0) >= 600 && Number(r.dmg_per_min || 0) > 0);
  const dmgSrc = dmgPool.length ? dmgPool : rows.filter(r => Number(r.dmg_per_min || 0) > 0);
  const highestDpm = dmgSrc.reduce((best, r) => (!best || Number(r.dmg_per_min || 0) > Number(best.dmg_per_min || 0)) ? r : best, null);
  const mostKos = rows.reduce((best, r) => (!best || Number(r.kos || 0) > Number(best.kos || 0)) ? r : best, null);

  const hlCard = (icon, label, r, valFn, emptyTxt) => `
    <div class="weapon-hl">
      <div class="weapon-hl-lbl">${icon} ${label}</div>
      <div class="weapon-hl-name">${r ? escHtml(r.name) : "–"}</div>
      <div class="weapon-hl-val">${r ? valFn(r) : `<span style="color:var(--text-muted);">${emptyTxt}</span>`}</div>
    </div>`;

  const hlHtml = `<div class="weapon-hl-grid">
    ${hlCard("❤️", "Lieblingswaffe", mostPlayed, r => `${fmtHeldTime(r.time_held_sec)} in der Hand (${Number(r.time_share || 0).toFixed(1)} %)`, "Keine Daten")}
    ${hlCard("💥", "Höchster Schaden/Min", highestDpm, r => `${Number(r.dmg_per_min || 0).toFixed(0)} Schaden/Min${Number(r.kos_per_hour || 0) > 0 ? ` · ${Number(r.kos_per_hour || 0).toFixed(0)} KOs/h` : ""}`, "Ab 1 Min Haltezeit")}
    ${hlCard("☠️", "Meiste KOs", mostKos, r => `${Number(r.kos || 0).toLocaleString("de-DE")} KOs · ${Number(r.damage || 0).toLocaleString("de-DE")} Schaden`, "Keine Daten")}
  </div>`;

  const sk = PS_WEAPON_SORT.key || "time_held_sec";
  const sd = PS_WEAPON_SORT.dir || -1;
  rows.sort((a, b) => (sk === "name"
    ? String(a.name || "").localeCompare(String(b.name || ""))
    : (Number(a[sk] || 0) - Number(b[sk] || 0))) * sd);

  const th = (key, label, title) => {
    const arrow = sk === key ? (sd < 0 ? " ▼" : " ▲") : "";
    return `<th title="${title}" onclick="sortPsWeapons('${key}')">${label}${arrow}</th>`;
  };
  const maxShare = Math.max(1, ...rows.map(r => Number(r.time_share || 0)));
  const tbodyHtml = rows.map(r => {
    const share = Number(r.time_share || 0);
    const legs = (r.top_legends || []).length ? `<div class="weapon-sub">${r.top_legends.map(escHtml).join(", ")}</div>` : "";
    return `<tr>
      <td><b>${escHtml(r.name)}</b>${legs}
        <div class="weapon-bar"><span style="width:${(share / maxShare * 100).toFixed(1)}%;"></span></div></td>
      <td>${fmtHeldTime(r.time_held_sec)}<div class="weapon-sub">${share.toFixed(1)} %</div></td>
      <td>${Number(r.damage || 0).toLocaleString("de-DE")}</td>
      <td>${Number(r.dmg_per_min || 0) > 0 ? Number(r.dmg_per_min).toFixed(0) : "–"}</td>
      <td>${Number(r.kos || 0).toLocaleString("de-DE")}</td>
      <td>${Number(r.kos_per_hour || 0) > 0 ? Number(r.kos_per_hour).toFixed(0) : "–"}</td>
    </tr>`;
  }).join("");

  const extras = (meta.extras || []).filter(e => Number(e.damage || 0) > 0 || Number(e.kos || 0) > 0);
  const extrasHtml = extras.length
    ? `<div class="ps-weapon-extras">${extras.map(e =>
        `<span class="ver-badge" style="color:var(--text-muted); border-color:rgba(148,163,184,0.28);">${escHtml(e.name)}: <b style="color:var(--text-main);">${Number(e.kos || 0).toLocaleString("de-DE")} KOs</b> · ${Number(e.damage || 0).toLocaleString("de-DE")} Schaden</span>`
      ).join("")}</div>`
    : "";

  return `
    ${hlHtml}
    <div style="overflow-x:auto;">
      <table class="weapon-table">
        <thead><tr>
          ${th("name", "Waffe", "Nach Name sortieren")}
          ${th("time_held_sec", "Haltezeit", "Gesamte Zeit mit dieser Waffe in der Hand")}
          ${th("damage", "Schaden", "Gesamter verursachter Schaden")}
          ${th("dmg_per_min", "Schaden/Min", "Durchschnittlicher Schaden pro Minute Haltezeit")}
          ${th("kos", "KOs", "Gesamte KOs mit dieser Waffe")}
          ${th("kos_per_hour", "KOs/h", "KOs pro Stunde Haltezeit (ab 10 Min)")}
        </tr></thead>
        <tbody>${tbodyHtml}</tbody>
      </table>
    </div>
    ${extrasHtml}
  `;
}

function renderPlayerSearchProfile(p, h2h) {
  const resEl = document.getElementById("psResultArea");
  if (!resEl || !p) return;
  const rk = p.ranked || {};
  const ov = p.overall || {};
  const h = h2h || { games: 0, wins: 0, losses: 0, matches: [] };
  const safeBid = String(p.brawlhalla_id || "").replace(/'/g, "\\'");

  const clanBadge = p.clan_name ? renderClanBadges(p) : "";
  const lvlTitle = p.level_source === "Corehalla"
    ? `Account-Level laut Corehalla${p.level_api_v1 ? ` (die Brawlhalla-API v1 meldet veraltet Lv. ${p.level_api_v1})` : ""}`
    : "Account-Level laut Brawlhalla-API v1 – kann vom Spiel abweichen";
  const lvlBadge = p.level > 0 ? `<span class="ver-badge" title="${escHtml(lvlTitle)}">Lv. ${p.level}${p.level_source === "Corehalla" ? "" : "*"}</span>` : "";
  const regBadge = rk.region ? `<span class="ver-badge">${escHtml(rk.region)}</span>` : "";
  const srcBadge = p.source === "Corehalla-Fallback" ? `<span class="ver-badge" style="color:#38bdf8; border-color:rgba(56,189,248,0.4);">🌐 Corehalla</span>` : "";
  const gRankTxt = rk.global_rank > 0 ? ` · Global #${rk.global_rank}` : "";
  const rRankTxt = rk.region_rank > 0 ? ` · ${escHtml(rk.region || "Region")} #${rk.region_rank}` : "";

  const legendsHtml = (p.legends || []).length
    ? p.legends.map((lg, idx) => `
        <div class="acc-row">
          <span>
            <b>#${idx + 1} ${lg.name}</b>
            <span style="color:var(--text-muted); font-size:11px;"> (Lv.${lg.level} · ${lg.games} Spiele${lg.rating > 0 ? " · " + lg.rating + " Elo" : ""})</span>
          </span>
          <span style="font-weight:700; color:${lg.winrate >= 50 ? "#22c55e" : "#fca5a5"};">${lg.wins}W / ${lg.losses}L (${lg.winrate.toFixed(1)} %)</span>
        </div>
      `).join("")
    : `<div style="color:var(--text-muted); font-size:12px;">Keine Legenden-Details von der API zurückgegeben.</div>`;

  const h2hMatchesHtml = (h.matches || []).length
    ? h.matches.slice(0, 8).map(m => `
        <div class="acc-row" style="cursor:pointer;" onclick="openMatchDetail('${String(m.id).replace(/'/g, "\\'")}')">
          <span>
            <b style="color:${m.outcome === "WIN" ? "#22c55e" : (m.outcome === "LOSS" ? "#ef4444" : "#f59e0b")};">${m.outcome}</b>
            <span style="color:var(--text-muted); font-size:11px;"> ${m.date} · ${m.mode} · ${m.map_name || "-"}</span>
          </span>
          <span style="font-size:11.5px; color:var(--accent);">${m.stocks_str || ""} (${m.opp_legend || "-"})</span>
        </div>
      `).join("")
    : `<div style="color:var(--text-muted); font-size:12px;">Noch keine gespeicherten lokalen Matches gegen diesen Spieler.</div>`;

  resEl.innerHTML = `
    <div class="ps-profile-hdr">
      <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
        <span style="font-size:20px; font-weight:900;">${escHtml(p.name)}</span>
        <span class="ver-badge copy-id" title="Klicken zum Kopieren" onclick="copyIdText('${safeBid}', this, event)">ID #${p.brawlhalla_id} 📋</span>
        ${lvlBadge} ${regBadge} ${clanBadge} ${srcBadge}
      </div>
      <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
        <span style="font-size:12px; color:var(--text-muted);">Peak 1v1: <b style="color:#facc15;">${rk.peak_rating || 0}</b>${rRankTxt}${gRankTxt}</span>
        <button style="padding:5px 10px; font-size:11.5px; color:var(--accent);" onclick="openCorehallaSearch('${safeBid}')" title="Spielerprofil direkt auf Corehalla im Browser öffnen">🌐 Corehalla</button>
        <button style="padding:5px 10px; font-size:11.5px; color:var(--accent);" onclick="loadPlayerProfileById('${safeBid}', true)" title="Frisch von der Brawlhalla API nachladen">🔄 Live aktualisieren</button>
      </div>
    </div>

    <div class="kpi-grid ps-kpi-grid">
      ${(() => {
        const psRating = Number(rk.rating || 0);
        if (psRating > 0) {
          const psTi = _rankInfoForTierAndElo(rk.tier, psRating);
          const hasImg = !!rk.rank_badge_uri;
          return `
            <div class="kpi-card ps-kpi-card kpi-elo-card ${hasImg ? "has-rank-badge" : ""}" style="--kpi-accent:${psTi.color};">
              <div class="kpi-elo-body">
                <div class="kpi-elo-text">
                  <div class="kpi-title" style="color:${psTi.light};">Ranked 1v1 Elo</div>
                  <div class="ps-kpi-main" style="color:${psTi.color};">${psRating}</div>
                  <div class="ps-kpi-sub" style="color:${psTi.light};">${escHtml(psTi.label)}</div>
                </div>
                ${hasImg ? `<div id="psRankCrest" class="kpi-rank-crest"><img src="${rk.rank_badge_uri}" alt="${escHtml(psTi.label)}" /></div>` : ""}
              </div>
            </div>`;
        }
        return `
          <div class="kpi-card ps-kpi-card" style="--kpi-accent:#94a3b8;">
            <div class="kpi-title">Ranked 1v1 Elo</div>
            <div class="ps-kpi-main" style="color:var(--text-muted);">Unranked</div>
            <div class="ps-kpi-sub" style="color:var(--text-muted);">Keine Season-Elo</div>
          </div>`;
      })()}

      ${(() => {
        const hasRk = Number(rk.rating || 0) > 0;
        const ttl = hasRk ? "Ranked 1v1 Bilanz" : "Allgemeine Bilanz";
        const src = hasRk ? rk : ov;
        const g = Number(src.games || 0);
        const w = Number(src.wins || 0);
        const l = Number(src.losses || 0);
        const wr = Number(src.winrate || 0).toFixed(1);
        const mainHtml = g > 0
          ? `<span style="color:#4ade80;">${w}W</span> <span style="color:rgba(248,250,252,0.42); font-weight:600;">/</span> <span style="color:#f87171;">${l}L</span>`
          : `<span style="color:#38bdf8;">0 Spiele</span>`;
        const subTxt = g > 0 ? `${wr} % Winrate` : "Noch keine Matches";
        return `
          <div class="kpi-card ps-kpi-card" style="--kpi-accent:#38bdf8;">
            <div class="kpi-title">${ttl}</div>
            <div class="ps-kpi-main">${mainHtml}</div>
            <div class="ps-kpi-sub" style="color:#7dd3fc;">${subTxt}</div>
          </div>`;
      })()}

      <div class="kpi-card ps-kpi-card" style="--kpi-accent:#22c55e;">
        <div class="kpi-title">Gesamt-Account</div>
        <div class="ps-kpi-main" style="color:#22c55e;">${Number(ov.games || 0).toLocaleString("de-DE")} Spiele</div>
        <div class="ps-kpi-sub" style="color:#86efac;">${Number(ov.winrate || 0).toFixed(1)} % Winrate</div>
      </div>

      ${(() => {
        const hg = Number(h.games || 0);
        const hw = Number(h.wins || 0);
        const hl = Number(h.losses || 0);
        const mainHtml = hg > 0
          ? `<span style="color:#4ade80;">${hw}W</span> <span style="color:rgba(248,250,252,0.42); font-weight:600;">/</span> <span style="color:#f87171;">${hl}L</span>`
          : `<span style="color:#c084fc;">0 Spiele</span>`;
        const subTxt = hg > 0
          ? `${hg} ${hg === 1 ? "Match" : "Matches"} (${((hw / hg) * 100).toFixed(0)} %)`
          : "Noch kein direktes Match";
        return `
          <div class="kpi-card ps-kpi-card" style="--kpi-accent:#c084fc;">
            <div class="kpi-title">Deine Bilanz (Lokal)</div>
            <div class="ps-kpi-main">${mainHtml}</div>
            <div class="ps-kpi-sub" style="color:#d8b4fe;">${subTxt}</div>
          </div>`;
      })()}
    </div>

    <div class="ps-grid-2">
      <div class="ps-card">
        <div class="ps-card-title">⚔️ Meistgespielte Legenden (Account)</div>
        ${legendsHtml}
      </div>
      <div style="display:flex; flex-direction:column; gap:12px;">
        <div class="ps-card">
          <div class="ps-card-title">📊 Kampf-Statistiken (Gesamt)</div>
          <div class="acc-row"><span>Gesamt Wins / Losses</span><b>${ov.wins} W / ${ov.losses} L</b></div>
          <div class="acc-row"><span>KOs / Falls (K/D)</span><b>${ov.kos} / ${ov.falls} (${ov.kd_ratio})</b></div>
          <div class="acc-row"><span>Suicides (SDs)</span><b>${ov.suicides}</b></div>
          <div class="acc-row"><span>Ø Schaden pro Match</span><b>${ov.avg_dmg > 0 ? ov.avg_dmg : "-"}</b></div>
          <div class="acc-row"><span>Spielzeit (in Matches)</span><b>${ov.hours_played > 0 ? ov.hours_played + " Std." : "-"}</b></div>
        </div>
        <div class="ps-card">
          <div class="ps-card-title">🥊 Deine Matches gegen ${escHtml(p.name)} (Klick für Details)</div>
          ${h2hMatchesHtml}
        </div>
      </div>
    </div>

    <div class="ps-card" style="margin-top:12px;">
      <div class="ps-card-title">⚔️ Waffen-Statistiken (Account)</div>
      <div id="psWeaponsCardBody">${renderPlayerSearchWeaponsCard(p)}</div>
    </div>
  `;

  PS_LAST_PROFILE = p;
  _bindClanTooltips(p);
  const psRatingNum = Number(rk.rating || 0);
  const psCrestEl = document.getElementById("psRankCrest");
  if (psCrestEl && psRatingNum > 0) {
    const psTi = _rankInfoForTierAndElo(rk.tier, psRatingNum);
    _bindCustomRankTooltip(psCrestEl, {
      ti: psTi,
      elo: psRatingNum,
      peak: Number(rk.peak_rating || 0),
      prog: _rankProgressDetailsJS(psRatingNum)
    });
  }
}

async function switchMode(m) {
  LINE_HOVER_IDX = -1;
  BAR_HOVER_IDX = -1;
  _hideLineChartTooltip();
  _hideBarChartTooltip();
  setDashboardTabVisible(false);
  const st = await pyCall("switch_mode", m);
  renderState(st);
  renderCharts();
}

async function switchView(v) {
  const st = await pyCall("switch_view", v);
  renderState(st);
}

async function setManualElo() {
  const raw = document.getElementById("eloInput").value;
  const st = await pyCall("set_manual_elo", raw);
  renderState(st);
}

async function testLatestReplay() {
  const res = await pyCall("test_latest_replay");
  if (res) alert(res.message || "Fertig");
  const st = await pyCall("get_state");
  renderState(st);
}

let RF_ITEMS = [];
let RF_FILTER = "All";

async function openReplayFolderModal() {
  const modal = document.getElementById("replayFolderModal");
  if (modal) modal.classList.add("open");
  const msg = document.getElementById("rfStatusMsg");
  if (msg) { msg.style.color = "var(--accent)"; msg.textContent = "⏳ Lade Replays aus dem Ordner..."; }
  const res = await pyCall("list_replay_folder", false);
  applyReplayFolderPayload(res);
}

async function refreshAndSortReplays() {
  const msg = document.getElementById("rfStatusMsg");
  if (msg) { msg.style.color = "var(--accent)"; msg.textContent = "⏳ Prüfe Replays & sortiere Custom-Matches..."; }
  const res = await pyCall("list_replay_folder", true);
  applyReplayFolderPayload(res);
  const st = await pyCall("get_state");
  renderState(st);
}

async function changeReplayDirFromModal() {
  const st = await pyCall("choose_replay_dir");
  renderState(st);
  const res = await pyCall("list_replay_folder", true);
  applyReplayFolderPayload(res);
}

async function resetDefaultReplayDir() {
  const res = await pyCall("set_replay_dir_path", "__DEFAULT__");
  if (res && res.state) renderState(res.state);
  const listRes = await pyCall("list_replay_folder", true);
  applyReplayFolderPayload(listRes);
}

async function openReplayDirInExplorer(filename="") {
  const res = await pyCall("open_replay_in_explorer", filename || "");
  if (res && !res.ok && res.message) {
    const msg = document.getElementById("rfStatusMsg");
    if (msg) { msg.style.color = "#f87171"; msg.textContent = res.message; }
  }
}

async function importSingleReplayFromFolder(filename) {
  const msg = document.getElementById("rfStatusMsg");
  if (msg) { msg.style.color = "var(--accent)"; msg.textContent = `⏳ Importiere ${filename}...`; }
  const res = await pyCall("import_single_replay", filename);
  if (res && res.ok) {
    if (msg) { msg.style.color = "#4ade80"; msg.textContent = res.message || "✅ Replay importiert."; }
    const st = await pyCall("get_state");
    renderState(st);
    const listRes = await pyCall("list_replay_folder", false);
    applyReplayFolderPayload(listRes, true);
  } else if (msg) {
    msg.style.color = "#f87171";
    msg.textContent = (res && res.message) || "Import fehlgeschlagen.";
  }
}

function setReplayFilter(f) {
  RF_FILTER = f || "All";
  ["All", "Unranked", "Ranked", "Custom", "Other"].forEach(k => {
    const b = document.getElementById("rfFilt" + k);
    if (b) b.className = "acc-filter-btn" + (k === RF_FILTER ? " active" : "");
  });
  renderReplayFolderList();
}

function applyReplayFolderPayload(res, keepMsg=false) {
  if (!res) return;
  RF_ITEMS = res.items || [];
  const pEl = document.getElementById("rfPathLabel");
  if (pEl) pEl.textContent = res.replay_dir || "";
  const cntEl = document.getElementById("rfCountBadge");
  if (cntEl) cntEl.textContent = `${res.total_files || RF_ITEMS.length} Replays`;
  const rstBtn = document.getElementById("rfResetPathBtn");
  if (rstBtn) {
    const curLow = String(res.replay_dir || "").trim().toLowerCase();
    const defLow = String(res.default_replay_dir || "").trim().toLowerCase();
    rstBtn.style.display = (defLow && curLow !== defLow) ? "" : "none";
  }
  const msg = document.getElementById("rfStatusMsg");
  if (msg && !keepMsg) {
    if (!res.exists) {
      msg.style.color = "#f87171";
      msg.textContent = `Ordner existiert nicht: ${res.replay_dir}`;
    } else if (res.sorted_count > 0) {
      msg.style.color = "#4ade80";
      msg.textContent = `✅ ${res.sorted_count} Custom-Match(es) automatisch in den Custom-Reiter sortiert!`;
    } else {
      msg.style.color = "var(--text-muted)";
      msg.textContent = `Direkter Zugriff auf ${RF_ITEMS.length} Replays (neueste oben). Klicke auf „👁 Angucken“ für volle Match-Details.`;
    }
  }
  renderReplayFolderList();
}

function renderReplayFolderList() {
  const box = document.getElementById("rfListBox");
  if (!box) return;
  const q = (document.getElementById("rfSearchInput")?.value || "").trim().toLowerCase();
  const filtered = RF_ITEMS.filter(it => {
    if (RF_FILTER !== "All") {
      if (RF_FILTER === "Other") {
        if (["Unranked", "Ranked", "Custom"].includes(it.mode)) return false;
      } else if (it.mode !== RF_FILTER) {
        return false;
      }
    }
    if (q) {
      const hay = `${it.filename} ${it.opponent} ${it.map_name} ${it.my_legend} ${it.opp_legend} ${it.mode}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (!filtered.length) {
    box.innerHTML = `<div style="color:var(--text-muted); padding:14px; text-align:center;">Keine passenden .replay-Dateien gefunden.</div>`;
    return;
  }

  box.innerHTML = filtered.map(it => {
    const safeFn = String(it.filename || "").replace(/\\/g, "\\\\").replace(/'/g, "\\'");
    const safeMid = String(it.match_id || "").replace(/'/g, "\\'");
    const mCls = it.mode === "Ranked" ? "ranked" : (it.mode === "Custom" ? "custom" : (it.mode === "Unranked" ? "unranked" : "other"));
    const outCol = it.outcome === "WIN" ? "#22c55e" : (it.outcome === "LOSS" ? "#ef4444" : "#f59e0b");
    const stTxt = (it.stocks_me !== null && it.stocks_me !== undefined && it.stocks_opp !== null && it.stocks_opp !== undefined)
      ? ` (${it.stocks_me}:${it.stocks_opp})` : "";
    const detailClick = it.match_id
      ? `openMatchDetail('${safeMid}')`
      : `openReplayFileDetail('${safeFn}')`;
    const viewBtn = !it.ignored
      ? `<button style="padding:5px 9px; font-size:11.5px; color:var(--accent);" onclick="${detailClick}" title="Match-Details & Legenden/Skins ansehen">👁 Angucken</button>`
      : "";
    const importBtn = (!it.ignored && !it.tracked)
      ? `<button class="btn-green" style="padding:5px 9px; font-size:11.5px;" onclick="importSingleReplayFromFolder('${safeFn}')" title="In den Tracker (${it.mode}) übernehmen">➕ Import</button>`
      : "";
    const trackedBadge = it.tracked
      ? `<span style="font-size:10px; color:#4ade80; font-weight:700;">✔ Erfasst</span>`
      : (!it.ignored ? `<span style="font-size:10px; color:#fbbf24; font-weight:700;">● Neu</span>` : "");

    const subInfo = it.ignored
      ? `<span style="color:var(--text-muted);">${it.reason || "Kein 1v1"}</span>`
      : `<b style="color:${outCol};">${escHtml(it.outcome)}${escHtml(stTxt)}</b> vs. <b>${escHtml(it.opponent || "Gegner")}</b> · ${escHtml(it.map_name || "-")} · <span style="color:var(--text-muted);">${escHtml(it.my_legend || "?")} vs. ${escHtml(it.opp_legend || "?")}</span>`;

    return `
      <div class="rf-item">
        <div style="flex:1; min-width:260px;">
          <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
            <span class="rf-mode ${mCls}">${it.mode_label || it.mode}</span>
            <span style="font-size:12.5px;">${subInfo}</span>
            ${trackedBadge}
          </div>
          <div style="font-size:10.5px; color:var(--text-muted); margin-top:4px;">
            🕒 ${escHtml(it.mtime_str)} &nbsp;|&nbsp; 📄 ${escHtml(it.filename)} (${it.size_kb} KB)
          </div>
        </div>
        <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
          ${viewBtn}
          ${importBtn}
          <button style="padding:5px 9px; font-size:11.5px;" onclick="openReplayDirInExplorer('${safeFn}')" title="Datei im Windows Explorer markieren">📂 Datei</button>
        </div>
      </div>
    `;
  }).join("");
}

async function importTxtPrompt() {
  const st = await pyCall("import_txt_dialog");
  renderState(st);
}

const PRESET_THUMB_CACHE = {}; // bg_image_token -> data_uri (0 ms Reuse im Frontend)
let PRESET_THUMBS_INFLIGHT = false;

function _ensurePresetThumbsLoaded() {
  if (PRESET_THUMBS_INFLIGHT) return;
  const presets = (STATE && Array.isArray(STATE.saved_theme_presets)) ? STATE.saved_theme_presets : [];
  const needTokens = presets
    .map(p => String(p.bg_image_token || ""))
    .filter(tok => tok && !(tok in PRESET_THUMB_CACHE));
  if (!needTokens.length) return;
  PRESET_THUMBS_INFLIGHT = true;
  pyCall("get_theme_preset_thumbs").then(res => {
    PRESET_THUMBS_INFLIGHT = false;
    if (res && res.thumbs && typeof res.thumbs === "object") {
      Object.keys(res.thumbs).forEach(tok => {
        PRESET_THUMB_CACHE[tok] = res.thumbs[tok] || "";
      });
    }
    needTokens.forEach(tok => {
      if (!(tok in PRESET_THUMB_CACHE)) PRESET_THUMB_CACHE[tok] = "";
    });
    const bgModEl = document.getElementById("bgModal");
    if (bgModEl && bgModEl.classList.contains("open")) {
      renderSavedThemePresets();
    }
  }).catch(() => {
    PRESET_THUMBS_INFLIGHT = false;
  });
}

function renderSavedThemePresets() {
  const wrap = document.getElementById("savedPresetsWrap");
  const listEl = document.getElementById("savedPresetsList");
  if (!wrap || !listEl) return;
  const presets = (STATE && Array.isArray(STATE.saved_theme_presets)) ? STATE.saved_theme_presets : [];
  const activePid = (STATE && STATE.active_theme_preset) || "";
  if (!presets.length) {
    wrap.style.display = "none";
    listEl.innerHTML = "";
    return;
  }
  wrap.style.display = "block";
  listEl.innerHTML = presets.map(p => {
    const pid = String(p.id || "");
    const isAct = (activePid && activePid === pid);
    const cBg = /^#[0-9a-fA-F]{6}$/.test(String(p.custom_bg || "")) ? p.custom_bg : "#0b132b";
    const cFg = /^#[0-9a-fA-F]{6}$/.test(String(p.custom_fg || "")) ? p.custom_fg : "#1c2541";
    const cAcc = /^#[0-9a-fA-F]{6}$/.test(String(p.custom_accent || "")) ? p.custom_accent : "#38bdf8";
    const imgTok = String(p.bg_image_token || "");
    const thumbUri = imgTok ? (PRESET_THUMB_CACHE[imgTok] || "") : "";
    const bgStyle = thumbUri
      ? `background-image:url('${thumbUri.replace(/'/g, "%27")}'); background-color:${cBg};`
      : `background:linear-gradient(135deg, ${cBg} 0%, ${cFg} 58%, ${cAcc} 100%);`;
    const colorBarStyle = `background:linear-gradient(90deg, ${cBg} 0% 33.3%, ${cFg} 33.3% 66.6%, ${cAcc} 66.6% 100%);`;
    const tipParts = [`Farben: ${cBg} · ${cFg} · ${cAcc}`];
    if (p.has_bg_image) tipParts.push(`Bild: ${p.bg_image_name || "Gespeichert"}`);
    else tipParts.push("Ohne Hintergrundbild");
    return `
      <div class="preset-card${isAct ? " active" : ""}" style="${bgStyle} --preset-acc:${cAcc};"
           onclick="applyThemePreset('${escJs(pid)}')" title="${escHtml(tipParts.join(" | "))}">
        <div class="preset-card-top">
          <span class="preset-radio-dot">${isAct ? "✓" : ""}</span>
          <button type="button" class="preset-del-btn" title="Design löschen" onclick="deleteThemePreset('${escJs(pid)}', event)">✕</button>
        </div>
        <div class="preset-card-bot">
          <span class="preset-card-name">${escHtml(p.name || "Eigenes Theme")}</span>
          <span class="preset-swatches" title="Farb-Schema (BG · Boxen · Akzent)">
            <span class="preset-swatch-dot" style="background:${cBg};"></span>
            <span class="preset-swatch-dot" style="background:${cFg};"></span>
            <span class="preset-swatch-dot round" style="background:${cAcc};"></span>
          </span>
        </div>
        <span class="preset-color-bar" style="${colorBarStyle}"></span>
      </div>
    `;
  }).join("");
  const accP = document.getElementById("accBgPresets");
  if (!accP || accP.open) {
    _ensurePresetThumbsLoaded();
  }
}

function syncBgModalFields() {
  const curKey = (STATE && STATE.bg_theme) || "default";
  const activePid = (STATE && STATE.active_theme_preset) || "";
  const builtIns = ["default", "deep_blue_arena", "small_big_world", "demonisle", "custom"];
  builtIns.forEach(k => {
    const isSel = (!activePid && curKey === k);
    const optEl = document.getElementById("opt_" + k);
    if (optEl) optEl.classList.toggle("active", isSel);
    const r = document.getElementById("th_" + k);
    if (r) r.checked = isSel;
  });

  const bg = (STATE && STATE.custom_bg) || "#0b132b";
  const fg = (STATE && STATE.custom_fg) || "#1c2541";
  const acc = (STATE && STATE.custom_accent) || "#38bdf8";
  document.getElementById("custBgHex").value = bg;
  document.getElementById("custFgHex").value = fg;
  document.getElementById("custAccHex").value = acc;
  document.getElementById("custBgPicker").value = /^#[0-9a-fA-F]{6}$/.test(bg) ? bg : "#0b132b";
  document.getElementById("custFgPicker").value = /^#[0-9a-fA-F]{6}$/.test(fg) ? fg : "#1c2541";
  document.getElementById("custAccPicker").value = /^#[0-9a-fA-F]{6}$/.test(acc) ? acc : "#38bdf8";
  const imgName = (STATE && STATE.bg_image_name) || "Kein Bild gewählt";
  document.getElementById("bgImgName").textContent = imgName;
  const dimPct = Math.max(0, Math.min(95, Number((STATE && STATE.bg_image_dim) ?? 65)));
  document.getElementById("bgDimSlider").value = dimPct;
  document.getElementById("bgDimVal").textContent = dimPct + " %";

  const blurPx = Math.max(0, Math.min(24, Number((STATE && STATE.chart_blur) ?? 12)));
  document.getElementById("chartBlurSlider").value = blurPx;
  document.getElementById("chartBlurVal").textContent = blurPx + " px";

  const alphaPct = Math.max(0, Math.min(100, Number((STATE && STATE.chart_opacity) ?? 78)));
  document.getElementById("chartAlphaSlider").value = alphaPct;
  document.getElementById("chartAlphaVal").textContent = alphaPct + " %";

  const cLvl = Math.max(0, Math.min(4, Number((STATE && STATE.contour_level) ?? 0)));
  document.getElementById("contourLevelSlider").value = cLvl;
  document.getElementById("contourLevelVal").textContent = CONTOUR_LEVEL_LABELS[cLvl] || "0 – Aus";

  const cOp = Math.max(10, Math.min(100, Number((STATE && STATE.contour_opacity) ?? 45)));
  document.getElementById("contourOpacitySlider").value = cOp;
  document.getElementById("contourOpacityVal").textContent = cOp + " %";

  const cSpd = Math.max(25, Math.min(250, Number((STATE && STATE.contour_speed) ?? 100)));
  document.getElementById("contourSpeedSlider").value = cSpd;
  document.getElementById("contourSpeedVal").textContent = cSpd + " %";

  const cBlur = Math.max(0, Math.min(16, Number((STATE && STATE.contour_blur) ?? 4)));
  document.getElementById("contourBlurSlider").value = cBlur;
  document.getElementById("contourBlurVal").textContent = cBlur + " px";

  const cThick = Math.max(1, Math.min(5, Number((STATE && STATE.contour_thickness) ?? 2.0)));
  document.getElementById("contourThickSlider").value = cThick;
  document.getElementById("contourThickVal").textContent = cThick.toFixed(1).replace(".", ",") + " px";

  const mAlpha = Math.max(0, Math.min(100, Number((STATE && STATE.modal_opacity) ?? 10)));
  const mAlphaSl = document.getElementById("modalAlphaSlider");
  const mAlphaVl = document.getElementById("modalAlphaVal");
  if (mAlphaSl) mAlphaSl.value = mAlpha;
  if (mAlphaVl) mAlphaVl.textContent = mAlpha + " %";

  const mBlur = Math.max(0, Math.min(24, Number((STATE && STATE.modal_blur) ?? 20)));
  const mBlurSl = document.getElementById("modalBlurSlider");
  const mBlurVl = document.getElementById("modalBlurVal");
  if (mBlurSl) mBlurSl.value = mBlur;
  if (mBlurVl) mBlurVl.textContent = mBlur + " px";

  renderSavedThemePresets();
  updateBgAccBadges();
}

const DEFAULT_BG_ACC_OPEN = ["accBgPresets", "accBgContours"];
let _BG_ACC_SYNCING = false;
let _BG_ACC_SAVE_TMR = null;

function _getSavedBgAccOpenList() {
  if (STATE && Array.isArray(STATE.bg_acc_open)) {
    return STATE.bg_acc_open.map(x => String(x));
  }
  return [...DEFAULT_BG_ACC_OPEN];
}

function _readDomBgAccOpenList() {
  const ids = [];
  document.querySelectorAll("#bgModal details.bg-acc").forEach(d => {
    if (d.open && d.id) ids.push(d.id);
  });
  return ids;
}

function _applySavedBgAccOpenState() {
  const openSet = new Set(_getSavedBgAccOpenList());
  _BG_ACC_SYNCING = true;
  document.querySelectorAll("#bgModal details.bg-acc").forEach(d => {
    const want = openSet.has(d.id);
    if (d.open !== want) d.open = want;
  });
  setTimeout(() => { _BG_ACC_SYNCING = false; }, 0);
}

function updateBgAccBadges() {
  const curKey = (STATE && STATE.bg_theme) || "default";
  const activePid = (STATE && STATE.active_theme_preset) || "";
  const presets = (STATE && Array.isArray(STATE.saved_theme_presets)) ? STATE.saved_theme_presets : [];
  const themeNames = {
    default: "Default",
    deep_blue_arena: "Deep Blue",
    small_big_world: "Small Big World",
    demonisle: "Demonisle",
    custom: "Custom"
  };
  const actPreset = activePid ? presets.find(x => x.id === activePid) : null;
  const bTheme = document.getElementById("accBadgeTheme");
  if (bTheme) bTheme.textContent = actPreset ? actPreset.name : (themeNames[curKey] || "Default");

  const bPresets = document.getElementById("accBadgePresets");
  if (bPresets) {
    const cnt = presets.length;
    bPresets.textContent = cnt === 1 ? "1 Design" : `${cnt} Designs`;
  }

  const bColors = document.getElementById("accBadgeColors");
  if (bColors) {
    const cBg = document.getElementById("custBgHex")?.value || (STATE && STATE.custom_bg) || "#000000";
    const cFg = document.getElementById("custFgHex")?.value || (STATE && STATE.custom_fg) || "#291500";
    const cAcc = document.getElementById("custAccHex")?.value || (STATE && STATE.custom_accent) || "#dd8508";
    bColors.innerHTML = `<span class="preset-swatch-dot" style="background:${escHtml(cBg)};"></span><span class="preset-swatch-dot" style="background:${escHtml(cFg)};"></span><span class="preset-swatch-dot round" style="background:${escHtml(cAcc)};"></span>`;
  }

  const bImg = document.getElementById("accBadgeImg");
  if (bImg) {
    const dimV = document.getElementById("bgDimSlider")?.value ?? (STATE && STATE.bg_image_dim) ?? 50;
    const alphaV = document.getElementById("chartAlphaSlider")?.value ?? (STATE && STATE.chart_opacity) ?? 47;
    const blurV = document.getElementById("chartBlurSlider")?.value ?? (STATE && STATE.chart_blur) ?? 6;
    bImg.textContent = `${dimV}% · ${alphaV}% · ${blurV}px`;
  }

  const bWin = document.getElementById("accBadgeWindows");
  if (bWin) {
    const mA = document.getElementById("modalAlphaSlider")?.value ?? (STATE && STATE.modal_opacity) ?? 10;
    const mB = document.getElementById("modalBlurSlider")?.value ?? (STATE && STATE.modal_blur) ?? 20;
    bWin.textContent = `${mA} % · ${mB} px`;
  }

  const bCont = document.getElementById("accBadgeContours");
  if (bCont) {
    const lv = Number(document.getElementById("contourLevelSlider")?.value ?? (STATE && STATE.contour_level) ?? 0);
    const op = Number(document.getElementById("contourOpacitySlider")?.value ?? (STATE && STATE.contour_opacity) ?? 45);
    bCont.textContent = lv <= 0 ? "Aus" : `Stufe ${lv} · ${op} %`;
  }
}

function onBgAccToggle(el) {
  if (el && el.id === "accBgPresets" && el.open) {
    _ensurePresetThumbsLoaded();
  }
  if (CURRENT_CONTOUR_LEVEL > 0) {
    requestAnimationFrame(() => syncModalContourOverlays());
  }
  if (_BG_ACC_SYNCING) return;
  const curOpen = _readDomBgAccOpenList();
  const prevOpen = _getSavedBgAccOpenList();
  const same = curOpen.length === prevOpen.length && curOpen.every((id, i) => id === prevOpen[i]);
  if (same) return;
  if (STATE) STATE.bg_acc_open = curOpen;
  clearTimeout(_BG_ACC_SAVE_TMR);
  _BG_ACC_SAVE_TMR = setTimeout(() => {
    pyCall("set_bg_acc_open", curOpen);
  }, 120);
}

function openBgModal() {
  _applySavedBgAccOpenState();
  syncBgModalFields();
  const msgEl = document.getElementById("presetStatusMsg");
  if (msgEl) msgEl.textContent = "";
  document.getElementById("bgModal").classList.add("open");
}

function previewBgDim(val) {
  const n = Math.max(0, Math.min(95, Number(val)));
  document.getElementById("bgDimVal").textContent = n + " %";
  document.documentElement.style.setProperty("--bg-dim", String(n / 100));
  updateBgAccBadges();
}

async function saveBgDim(val) {
  const n = Math.max(0, Math.min(95, Number(val)));
  const st = await pyCall("set_bg_image_dim", n);
  renderState(st);
}

function previewChartBlur(val) {
  const n = Math.max(0, Math.min(24, Number(val)));
  document.getElementById("chartBlurVal").textContent = n + " px";
  const r = document.documentElement.style;
  r.setProperty("--chart-blur", n + "px");
  r.setProperty("--panel-blur", n > 0 ? `blur(${n}px)` : "none");
  updateBgAccBadges();
}

async function saveChartBlur(val) {
  const n = Math.max(0, Math.min(24, Number(val)));
  const st = await pyCall("set_chart_blur", n);
  renderState(st);
}

function previewChartAlpha(val) {
  const n = Math.max(0, Math.min(100, Number(val)));
  document.getElementById("chartAlphaVal").textContent = n + " %";
  document.documentElement.style.setProperty("--chart-alpha", n + "%");
  updateBgAccBadges();
}

async function saveChartAlpha(val) {
  const n = Math.max(0, Math.min(100, Number(val)));
  const st = await pyCall("set_chart_opacity", n);
  renderState(st);
}

function previewModalAlpha(val) {
  const n = Math.max(0, Math.min(100, Number(val)));
  const el = document.getElementById("modalAlphaVal");
  if (el) el.textContent = n + " %";
  const r = document.documentElement.style;
  r.setProperty("--modal-alpha", n + "%");
  r.setProperty("--modal-sub-alpha", Math.round(n * 0.85) + "%");
  updateBgAccBadges();
}

async function saveModalAlpha(val) {
  const n = Math.max(0, Math.min(100, Number(val)));
  const st = await pyCall("set_modal_opacity", n);
  renderState(st);
}

function previewModalBlur(val) {
  const n = Math.max(0, Math.min(24, Number(val)));
  const el = document.getElementById("modalBlurVal");
  if (el) el.textContent = n + " px";
  document.documentElement.style.setProperty("--modal-blur", n > 0 ? `blur(${n}px)` : "none");
  updateBgAccBadges();
}

async function saveModalBlur(val) {
  const n = Math.max(0, Math.min(24, Number(val)));
  const st = await pyCall("set_modal_blur", n);
  renderState(st);
}

async function syncModalLookFromDashboard() {
  const st = await pyCall("sync_modal_from_dashboard");
  if (st) renderState(st);
}

const CONTOUR_LEVEL_LABELS = {
  0: "0 – Aus",
  1: "1 – Niedrig (Haupt-Boxen)",
  2: "2 – Mittel (+ Äußerer Rahmen / Leisten)",
  3: "3 – Hoch (+ KPI-Karten)",
  4: "4 – Maximal (Alle Elemente)"
};

const CONTOUR_SELECTORS_BY_LEVEL = {
  1: ".chart-panel, .table-panel, .log-panel, .new-right-unified",
  2: ".chart-panel, .table-panel, .log-panel, .new-right-unified, body.layout-new .app-shell, .top-header, .mode-bar",
  3: ".chart-panel, .table-panel, .log-panel, .new-right-unified, body.layout-new .app-shell, .top-header, .mode-bar, .kpi-card",
  4: ".chart-panel, .table-panel, .log-panel, .new-right-unified, body.layout-new .app-shell, .top-header, .mode-bar, .kpi-card, .mode-tab.active, .btn-play, .nt-play-btn, .nt-profile-pill"
};

let CURRENT_CONTOUR_LEVEL = 0;
let CURRENT_CONTOUR_OPACITY = 45;
let CURRENT_CONTOUR_SPEED = 100;
let CURRENT_CONTOUR_BLUR = 4;
let CURRENT_CONTOUR_THICKNESS = 2.0;
let CONTOUR_LAYOUT_RAF = null;

function _createContourLayer(isGlow) {
  const fx = document.createElement("span");
  fx.className = "contour-fx";
  fx.setAttribute("aria-hidden", "true");
  const sc = document.createElement("span");
  sc.className = "contour-scale";
  const rot = document.createElement("span");
  rot.className = "contour-rot";
  sc.appendChild(rot);
  fx.appendChild(sc);
  if (!isGlow) return fx;
  const wrap = document.createElement("span");
  wrap.className = "contour-glow-wrap";
  wrap.setAttribute("aria-hidden", "true");
  wrap.appendChild(fx);
  return wrap;
}

function _applyContourSpeedRate(rootEl) {
  const rate = Math.max(0.25, Math.min(2.5, CURRENT_CONTOUR_SPEED / 100));
  const scope = rootEl || document;
  scope.querySelectorAll(".contour-rot").forEach((rot) => {
    try {
      const anims = rot.getAnimations ? rot.getAnimations() : [];
      for (let i = 0; i < anims.length; i++) {
        anims[i].playbackRate = rate;
      }
    } catch (_) {}
  });
}

function _syncGlowPhaseWithMain(hostEl) {
  try {
    const mainRot = hostEl.querySelector(":scope > .contour-fx .contour-rot");
    const glowRot = hostEl.querySelector(":scope > .contour-glow-wrap .contour-rot");
    if (!mainRot || !glowRot || !mainRot.getAnimations || !glowRot.getAnimations) return;
    const mAnim = mainRot.getAnimations()[0];
    const gAnim = glowRot.getAnimations()[0];
    if (mAnim && gAnim && mAnim.currentTime != null) {
      gAnim.playbackRate = mAnim.playbackRate;
      gAnim.currentTime = mAnim.currentTime;
    }
  } catch (_) {}
}

function _updateHostContourGeometry(el) {
  const rect = el.getBoundingClientRect();
  if (rect.width < 12 || rect.height < 12) return false;
  const w = rect.width;
  const h = rect.height;
  let sx = 1;
  let sy = 1;
  let size;
  if (w >= h) {
    sx = Math.max(1, Math.min(3.2, Math.sqrt(w / h)));
    size = Math.ceil(Math.hypot(w / sx, h) + 6);
  } else {
    sy = Math.max(1, Math.min(3.2, Math.sqrt(h / w)));
    size = Math.ceil(Math.hypot(w, h / sy) + 6);
  }
  el.style.setProperty("--contour-sx", sx.toFixed(3));
  el.style.setProperty("--contour-sy", sy.toFixed(3));
  el.style.setProperty("--contour-size", size + "px");
  return true;
}

function syncContourOverlays() {
  const lvl = CURRENT_CONTOUR_LEVEL;
  const wantGlow = lvl >= 1 && CURRENT_CONTOUR_BLUR > 0;
  const sel = CONTOUR_SELECTORS_BY_LEVEL[lvl] || "";
  const candidates = sel ? document.querySelectorAll(sel) : [];
  const wanted = new Set();

  if (lvl >= 1) {
    candidates.forEach((el) => {
      const rect = el.getBoundingClientRect();
      if (rect.width >= 12 && rect.height >= 12) {
        wanted.add(el);
      }
    });
  }

  document.querySelectorAll(".contour-fx").forEach((fx) => {
    const p = fx.parentElement;
    if (!p) return;
    if (p.classList.contains("contour-glow-wrap")) return;
    if (!wanted.has(p)) fx.remove();
  });
  document.querySelectorAll(".contour-glow-wrap").forEach((gw) => {
    if (!wantGlow || !wanted.has(gw.parentElement)) gw.remove();
  });

  if (lvl <= 0) {
    document.querySelectorAll(".modal-contour-shell").forEach((s) => s.remove());
    return;
  }

  wanted.forEach((el) => {
    _updateHostContourGeometry(el);
    let mainFx = el.querySelector(":scope > .contour-fx");
    let addedMain = false;
    if (!mainFx) {
      mainFx = _createContourLayer(false);
      el.appendChild(mainFx);
      addedMain = true;
    }
    let addedGlow = false;
    if (wantGlow && !el.querySelector(":scope > .contour-glow-wrap")) {
      el.appendChild(_createContourLayer(true));
      addedGlow = true;
    }
    if (addedMain || addedGlow) {
      _applyContourSpeedRate(el);
      if (addedGlow && !addedMain) {
        _syncGlowPhaseWithMain(el);
      }
    }
  });

  syncModalContourOverlays();
}

const _MODAL_CONTOUR_OBSERVED = new WeakSet();
let _MODAL_CARD_RO = null;

function _positionModalContourShell(card, shell) {
  const rect = card.getBoundingClientRect();
  if (rect.width < 20 || rect.height < 20) return false;
  shell.style.left = Math.round(rect.left) + "px";
  shell.style.top = Math.round(rect.top) + "px";
  shell.style.width = Math.round(rect.width) + "px";
  shell.style.height = Math.round(rect.height) + "px";
  const rad = getComputedStyle(card).borderRadius || "18px";
  shell.style.borderRadius = rad;
  const w = rect.width;
  const h = rect.height;
  let sx = 1;
  let sy = 1;
  let size;
  if (w >= h) {
    sx = Math.max(1, Math.min(3.2, Math.sqrt(w / h)));
    size = Math.ceil(Math.hypot(w / sx, h) + 6);
  } else {
    sy = Math.max(1, Math.min(3.2, Math.sqrt(h / w)));
    size = Math.ceil(Math.hypot(w, h / sy) + 6);
  }
  shell.style.setProperty("--contour-sx", sx.toFixed(3));
  shell.style.setProperty("--contour-sy", sy.toFixed(3));
  shell.style.setProperty("--contour-size", size + "px");
  return true;
}

function syncModalContourOverlays() {
  const lvl = CURRENT_CONTOUR_LEVEL;
  const wantGlow = lvl >= 1 && CURRENT_CONTOUR_BLUR > 0;
  document.querySelectorAll(".modal-backdrop").forEach((bd) => {
    const isOpen = bd.classList.contains("open");
    const card = bd.querySelector(":scope > .modal-card");
    let shell = bd.querySelector(":scope > .modal-contour-shell");
    if (lvl <= 0 || !isOpen || !card) {
      if (shell) shell.remove();
      return;
    }
    if (_MODAL_CARD_RO && !_MODAL_CONTOUR_OBSERVED.has(card)) {
      _MODAL_CONTOUR_OBSERVED.add(card);
      _MODAL_CARD_RO.observe(card);
    }
    if (!shell) {
      shell = document.createElement("span");
      shell.className = "modal-contour-shell";
      shell.setAttribute("aria-hidden", "true");
      bd.appendChild(shell);
    }
    if (!_positionModalContourShell(card, shell)) {
      shell.remove();
      return;
    }
    let addedMain = false;
    if (!shell.querySelector(":scope > .contour-fx")) {
      shell.appendChild(_createContourLayer(false));
      addedMain = true;
    }
    let addedGlow = false;
    const existingGlow = shell.querySelector(":scope > .contour-glow-wrap");
    if (wantGlow && !existingGlow) {
      shell.appendChild(_createContourLayer(true));
      addedGlow = true;
    } else if (!wantGlow && existingGlow) {
      existingGlow.remove();
    }
    if (addedMain || addedGlow) {
      _applyContourSpeedRate(shell);
      if (addedGlow && !addedMain) {
        _syncGlowPhaseWithMain(shell);
      }
    }
  });
}

function scheduleContourLayout() {
  if (CURRENT_CONTOUR_LEVEL <= 0) return;
  if (CONTOUR_LAYOUT_RAF) return;
  CONTOUR_LAYOUT_RAF = requestAnimationFrame(() => {
    CONTOUR_LAYOUT_RAF = null;
    syncContourOverlays();
  });
}

function applyContourVisuals(level, opacityPct, speedPct, blurPx, thicknessPx) {
  const lvl = Math.max(0, Math.min(4, Math.round(Number(level || 0))));
  const op = Math.max(10, Math.min(100, Math.round(Number(opacityPct ?? CURRENT_CONTOUR_OPACITY ?? 45))));
  const spd = Math.max(25, Math.min(250, Math.round(Number(speedPct ?? CURRENT_CONTOUR_SPEED ?? 100))));
  const blr = Math.max(0, Math.min(16, Math.round(Number(blurPx ?? CURRENT_CONTOUR_BLUR ?? 4))));
  const thk = Math.max(1, Math.min(5, Math.round(Number(thicknessPx ?? CURRENT_CONTOUR_THICKNESS ?? 2.0) * 2) / 2));

  CURRENT_CONTOUR_LEVEL = lvl;
  CURRENT_CONTOUR_OPACITY = op;
  CURRENT_CONTOUR_SPEED = spd;
  CURRENT_CONTOUR_BLUR = blr;
  CURRENT_CONTOUR_THICKNESS = thk;

  document.body.classList.remove("contour-l1", "contour-l2", "contour-l3", "contour-l4");
  if (lvl >= 1 && lvl <= 4) {
    document.body.classList.add("contour-l" + lvl);
  }
  const root = document.documentElement.style;
  root.setProperty("--contour-opacity", String(op / 100));
  root.setProperty("--contour-blur", blr + "px");
  root.setProperty("--contour-thick", thk + "px");

  if (lvl <= 0) {
    syncContourOverlays();
  } else {
    syncContourOverlays();
    _applyContourSpeedRate(document);
  }
}

document.addEventListener("visibilitychange", () => {
  document.body.classList.toggle("anim-paused", Boolean(document.hidden));
});
window.addEventListener("resize", () => {
  if (CURRENT_CONTOUR_LEVEL > 0) scheduleContourLayout();
}, { passive: true });

try {
  if (typeof ResizeObserver !== "undefined") {
    const _contourRO = new ResizeObserver(() => {
      if (CURRENT_CONTOUR_LEVEL > 0) scheduleContourLayout();
    });
    const _appRootEl = document.querySelector(".app-root");
    if (_appRootEl) _contourRO.observe(_appRootEl);
    const _shellEl = document.querySelector(".app-shell");
    if (_shellEl) _contourRO.observe(_shellEl);

    _MODAL_CARD_RO = new ResizeObserver(() => {
      if (CURRENT_CONTOUR_LEVEL > 0) scheduleContourLayout();
    });
  }
  if (typeof MutationObserver !== "undefined") {
    const _modalOpenMO = new MutationObserver(() => {
      if (CURRENT_CONTOUR_LEVEL > 0) {
        requestAnimationFrame(() => syncModalContourOverlays());
      } else {
        document.querySelectorAll(".modal-contour-shell").forEach((s) => s.remove());
      }
    });
    document.querySelectorAll(".modal-backdrop").forEach((bd) => {
      _modalOpenMO.observe(bd, { attributes: true, attributeFilter: ["class"] });
    });
  }
} catch (_) {}

function previewContourLevel(val) {
  const n = Math.max(0, Math.min(4, Math.round(Number(val))));
  document.getElementById("contourLevelVal").textContent = CONTOUR_LEVEL_LABELS[n] || "0 – Aus";
  applyContourVisuals(n, CURRENT_CONTOUR_OPACITY, CURRENT_CONTOUR_SPEED, CURRENT_CONTOUR_BLUR, CURRENT_CONTOUR_THICKNESS);
  updateBgAccBadges();
}

async function saveContourLevel(val) {
  const n = Math.max(0, Math.min(4, Math.round(Number(val))));
  const st = await pyCall("set_contour_level", n);
  renderState(st);
}

function previewContourOpacity(val) {
  const n = Math.max(10, Math.min(100, Math.round(Number(val))));
  CURRENT_CONTOUR_OPACITY = n;
  document.getElementById("contourOpacityVal").textContent = n + " %";
  document.documentElement.style.setProperty("--contour-opacity", String(n / 100));
  updateBgAccBadges();
}

async function saveContourOpacity(val) {
  const n = Math.max(10, Math.min(100, Math.round(Number(val))));
  const st = await pyCall("set_contour_opacity", n);
  renderState(st);
}

function previewContourSpeed(val) {
  const n = Math.max(25, Math.min(250, Math.round(Number(val))));
  CURRENT_CONTOUR_SPEED = n;
  document.getElementById("contourSpeedVal").textContent = n + " %";
  _applyContourSpeedRate(document);
}

async function saveContourSpeed(val) {
  const n = Math.max(25, Math.min(250, Math.round(Number(val))));
  const st = await pyCall("set_contour_speed", n);
  renderState(st);
}

function previewContourBlur(val) {
  const n = Math.max(0, Math.min(16, Math.round(Number(val))));
  const hadGlow = CURRENT_CONTOUR_BLUR > 0;
  CURRENT_CONTOUR_BLUR = n;
  document.getElementById("contourBlurVal").textContent = n + " px";
  document.documentElement.style.setProperty("--contour-blur", n + "px");
  if ((n > 0) !== hadGlow) {
    syncContourOverlays();
  }
}

async function saveContourBlur(val) {
  const n = Math.max(0, Math.min(16, Math.round(Number(val))));
  const st = await pyCall("set_contour_blur", n);
  renderState(st);
}

function previewContourThickness(val) {
  const n = Math.max(1, Math.min(5, Math.round(Number(val) * 2) / 2));
  CURRENT_CONTOUR_THICKNESS = n;
  document.getElementById("contourThickVal").textContent = n.toFixed(1).replace(".", ",") + " px";
  document.documentElement.style.setProperty("--contour-thick", n + "px");
}

async function saveContourThickness(val) {
  const n = Math.max(1, Math.min(5, Math.round(Number(val) * 2) / 2));
  const st = await pyCall("set_contour_thickness", n);
  renderState(st);
}

async function chooseBgImage() {
  const st = await pyCall("choose_bg_image");
  renderState(st);
  openBgModal();
}

async function clearBgImage() {
  const st = await pyCall("clear_bg_image");
  renderState(st);
  openBgModal();
}

function syncCustomPicker(which) {
  if (which === "bg") document.getElementById("custBgHex").value = document.getElementById("custBgPicker").value;
  if (which === "fg") document.getElementById("custFgHex").value = document.getElementById("custFgPicker").value;
  if (which === "acc") document.getElementById("custAccHex").value = document.getElementById("custAccPicker").value;
}

async function selectTheme(key) {
  const r = document.getElementById("th_" + key);
  if (r) r.checked = true;
  const st = await pyCall("set_theme", key);
  renderState(st);
}

async function applyCustomColors() {
  const bg = document.getElementById("custBgHex").value.trim();
  const fg = document.getElementById("custFgHex").value.trim();
  const acc = document.getElementById("custAccHex").value.trim();
  document.getElementById("th_custom").checked = true;
  const st = await pyCall("set_custom_colors", bg, fg, acc);
  renderState(st);
}

async function saveCurrentThemePreset() {
  const nameInp = document.getElementById("presetNameInput");
  const msgEl = document.getElementById("presetStatusMsg");
  const name = (nameInp ? nameInp.value : "").trim();
  if (!name) {
    if (msgEl) {
      msgEl.style.color = "#fbbf24";
      msgEl.textContent = "⚠ Bitte zuerst einen Namen eingeben.";
    }
    if (nameInp) nameInp.focus();
    return;
  }
  const bg = document.getElementById("custBgHex").value.trim();
  const fg = document.getElementById("custFgHex").value.trim();
  const acc = document.getElementById("custAccHex").value.trim();
  const res = await pyCall("save_theme_preset", name, bg, fg, acc);
  if (res && res.thumb_token && res.thumb_uri) {
    PRESET_THUMB_CACHE[res.thumb_token] = res.thumb_uri;
  }
  if (res && res.state) renderState(res.state);
  if (res && res.ok) {
    if (nameInp) nameInp.value = "";
    if (msgEl) {
      msgEl.style.color = "#4ade80";
      msgEl.textContent = res.message || `✅ Design '${name}' gespeichert.`;
    }
  } else if (msgEl) {
    msgEl.style.color = "#f87171";
    msgEl.textContent = (res && res.message) || "Fehler beim Speichern.";
  }
}

async function applyThemePreset(presetId) {
  const msgEl = document.getElementById("presetStatusMsg");
  const st = await pyCall("apply_theme_preset", presetId);
  if (st) renderState(st);
  if (msgEl) {
    msgEl.style.color = "var(--accent)";
    const found = ((STATE && STATE.saved_theme_presets) || []).find(x => x.id === presetId);
    msgEl.textContent = found ? `✨ Design '${found.name}' aktiviert.` : "";
  }
}

async function deleteThemePreset(presetId, ev) {
  if (ev) ev.stopPropagation();
  const msgEl = document.getElementById("presetStatusMsg");
  const st = await pyCall("delete_theme_preset", presetId);
  if (st) renderState(st);
  if (msgEl) {
    msgEl.style.color = "#fbbf24";
    msgEl.textContent = "🗑 Gespeichertes Design entfernt.";
  }
}

function openNotifModal() {
  const pend = (STATE && STATE.pending_checks) || [];
  const recent = ((STATE && STATE.recent_matches) || []).slice(-15).reverse();
  const box = document.getElementById("notifBody");

  let html = "";
  if (pend.length) {
    html += `<div style="font-weight:700; color:#fbbf24; margin-bottom:6px;">⚠ Unklare Spiele (${pend.length})</div>`;
    html += pend.map(item => `
      <div style="padding:8px 10px; border-radius:10px; background:var(--bg-sub); border:1px solid rgba(251,191,36,0.35); margin-bottom:8px;">
        <div style="color:var(--text-main);"><b>${escHtml(item.opponent || "Gegner")}</b> (${escHtml(item.date || "")} ${escHtml(item.time || "")}) – ${escHtml(item.reason || "Unklar")}</div>
        <div style="margin-top:6px; display:flex; gap:6px;">
          <button class="btn-green" onclick="resolvePending('${item.id}', 'WIN')">WIN</button>
          <button class="btn-danger" onclick="resolvePending('${item.id}', 'LOSS')">LOSS</button>
          <button onclick="resolvePending('${item.id}', 'IGNORE')">Ignorieren</button>
        </div>
      </div>
    `).join("");
  }

  html += `
    <div style="padding:10px 12px; border-radius:12px; background:var(--bg-sub); border:1px solid var(--border); margin-bottom:12px;">
      <div style="font-weight:700; color:var(--accent); margin-bottom:6px;">➕ Match manuell nachtragen (${STATE ? STATE.active_mode : "Unranked"})</div>
      <div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">
        <input type="text" id="manOppInput" placeholder="Gegnername (optional)" style="flex:1; min-width:140px;" />
        <select id="manReasonSel">
          <option value="Normal">Normal</option>
          <option value="Gegner Quit">Gegner Quit</option>
          <option value="Eigener Quit">Eigener Quit</option>
          <option value="Disconnect">Disconnect</option>
          <option value="Manuell">Manuell</option>
        </select>
        <button class="btn-green" onclick="addManualMatch('WIN')">+ WIN</button>
        <button class="btn-danger" onclick="addManualMatch('LOSS')">+ LOSS</button>
      </div>
    </div>
  `;

  html += `<div style="font-weight:700; color:var(--text-main); margin-bottom:6px;">✏ Letzte Matches jederzeit korrigieren</div>`;
  if (!recent.length) {
    html += `<div style="color:var(--text-muted); padding:6px 0;">Noch keine Matches im aktuellen Profil/Modus vorhanden.</div>`;
  } else {
    html += `<div style="max-height:260px; overflow-y:auto; display:flex; flex-direction:column; gap:6px;">`;
    recent.forEach(m => {
      const out = m.outcome || "OFFEN";
      const outCol = out === "WIN" ? "#22c55e" : (out === "LOSS" ? "#ef4444" : "#f59e0b");
      const midSafe = escJs(m.id || "");
      const reasons = ["Normal", "Gegner Quit", "Eigener Quit", "Disconnect", "Manuell korrigiert"];
      const rOpts = reasons.map(r => `<option value="${r}" ${m.reason === r ? "selected" : ""}>${r}</option>`).join("");
      html += `
        <div style="padding:8px 10px; border-radius:10px; background:var(--bg-sub); border:1px solid rgba(148,163,184,0.14); display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
          <div style="font-size:12px;">
            <span style="color:var(--text-muted);">${m.date || ""} ${(m.time || "").slice(0,5)}</span>
            <b style="color:${outCol}; margin:0 6px;">${out}</b>
            <span style="color:var(--text-main);">vs. <b>${escHtml(m.opponent || "Gegner")}</b></span>
          </div>
          <div style="display:flex; gap:5px; align-items:center;">
            <select id="rsn_${midSafe}" style="padding:4px 6px; font-size:11px;" onchange="correctMatch('${midSafe}', '${out}', this.value)">${rOpts}</select>
            <button class="btn-green" style="padding:4px 8px; font-size:11px;" onclick="correctMatch('${midSafe}', 'WIN', document.getElementById('rsn_${midSafe}').value)">WIN</button>
            <button class="btn-danger" style="padding:4px 8px; font-size:11px;" onclick="correctMatch('${midSafe}', 'LOSS', document.getElementById('rsn_${midSafe}').value)">LOSS</button>
            <button style="padding:4px 7px; font-size:11px;" title="Match löschen" onclick="deleteMatch('${midSafe}')">🗑</button>
          </div>
        </div>
      `;
    });
    html += `</div>`;
  }

  box.innerHTML = html;
  document.getElementById("notifModal").classList.add("open");
}

async function resolvePending(pid, decision) {
  const st = await pyCall("resolve_pending", pid, decision);
  renderState(st);
  openNotifModal();
}

async function addManualMatch(outcome) {
  const opp = (document.getElementById("manOppInput").value || "").trim() || "Gegner";
  const reason = document.getElementById("manReasonSel").value || "Normal";
  const st = await pyCall("add_manual_match", outcome, opp, reason);
  renderState(st);
  openNotifModal();
}

async function correctMatch(matchId, newOutcome, newReason) {
  const st = await pyCall("correct_match", matchId, newOutcome, newReason);
  renderState(st);
  openNotifModal();
}

async function deleteMatch(matchId) {
  if (!confirm("Dieses Match wirklich aus dem Verlauf entfernen?")) return;
  const st = await pyCall("delete_match", matchId);
  renderState(st);
  openNotifModal();
}

function openImportExportModal() {
  const ico = document.getElementById("ioHdrIco");
  const sub = document.getElementById("ioSubtitle");
  if (ico) ico.textContent = "💾";
  document.getElementById("ioTitle").textContent = "Import / Export & Mappings";
  if (sub) sub.textContent = "Match-Verlauf sichern, wiederherstellen oder Skin-/Farb-Listen teilen";
  document.getElementById("ioBody").innerHTML = `
    <div class="settings-sec-lbl">Match-Daten &amp; Backups</div>
    <div class="settings-grid">
      <button class="settings-tile" onclick="doExport('csv')">
        <span class="st-ico">📊</span>
        <span class="st-body">
          <span class="st-title">Matches als CSV exportieren</span>
          <span class="st-desc">Tabellen-Export für Excel &amp; Auswertungen</span>
        </span>
        <span class="st-arrow">›</span>
      </button>
      <button class="settings-tile" onclick="doExport('json')">
        <span class="st-ico">⬇</span>
        <span class="st-body">
          <span class="st-title">Komplettes Backup (JSON)</span>
          <span class="st-desc">Alle Profile, Matches &amp; Elo-Verläufe sichern</span>
        </span>
        <span class="st-arrow">›</span>
      </button>
      <button class="settings-tile" onclick="doImportJson()">
        <span class="st-ico">⬆</span>
        <span class="st-body">
          <span class="st-title">JSON-Backup importieren</span>
          <span class="st-desc">Gesicherten Stand wieder einspielen</span>
        </span>
        <span class="st-arrow">›</span>
      </button>
    </div>
    <div class="settings-sec-lbl spaced">Skin-, Farb- &amp; Stance-Mappings</div>
    <div class="settings-grid">
      <button class="settings-tile" onclick="doExportMappings()">
        <span class="st-ico">🎨</span>
        <span class="st-body">
          <span class="st-title">Mappings exportieren (JSON)</span>
          <span class="st-desc">Eigene Skin-, Farb- &amp; Stance-Namen sichern</span>
        </span>
        <span class="st-arrow">›</span>
      </button>
      <button class="settings-tile" onclick="doImportMappings()">
        <span class="st-ico">📥</span>
        <span class="st-body">
          <span class="st-title">Mapping-Liste importieren</span>
          <span class="st-desc">Vorhandene Skin-/Farb-Datei übernehmen</span>
        </span>
        <span class="st-arrow">›</span>
      </button>
    </div>
    <div id="ioMsg" style="color:var(--accent); font-weight:700; font-size:13px; min-height:18px; padding:2px 2px 0;"></div>
  `;
  document.getElementById("ioModal").classList.add("open");
}

async function doExportMappings() {
  const res = await pyCall("export_mappings_json");
  const el = document.getElementById("ioMsg");
  if (el && res) el.textContent = res.message || "";
}

async function doImportMappings() {
  const res = await pyCall("import_mappings_dialog");
  const el = document.getElementById("ioMsg");
  if (el && res) el.textContent = res.message || "";
}

async function doExport(fmt) {
  const res = await pyCall("export_data", fmt);
  const el = document.getElementById("ioMsg");
  if (el && res) el.textContent = res.message || "";
}

async function doImportJson() {
  const st = await pyCall("import_json_dialog");
  renderState(st);
  openImportExportModal();
}

function openApiModal() {
  const curId = (STATE && STATE.brawlhalla_id) || "";
  const ico = document.getElementById("ioHdrIco");
  const sub = document.getElementById("ioSubtitle");
  if (ico) ico.textContent = "🏆";
  document.getElementById("ioTitle").textContent = "Brawlhalla Live-Elo (API v1)";
  if (sub) sub.textContent = "Echte Ranked-1v1-Elo & Peak automatisch über deine Brawlhalla ID abrufen";
  document.getElementById("ioBody").innerHTML = `
    <div class="settings-pane">
      <div style="display:flex; align-items:center; justify-content:space-between; gap:8px;">
        <span class="settings-pane-title">Brawlhalla ID verbinden</span>
        <span class="rec-badge">Empfohlen</span>
      </div>
      <div style="font-size:13px; color:var(--text-muted); line-height:1.5;">
        <b>Kein API-Key nötig!</b> Deine Ranked-1v1-Elo, dein Rang &amp; dein Saison-Peak werden direkt über deine <b>Brawlhalla ID</b> abgerufen (findest du im Spiel im Inventar oder auf Corehalla).
      </div>
      <div style="display:flex; gap:8px; align-items:center;">
        <input type="text" id="apiIdInput" style="flex:1; padding:10px 12px; font-size:14px;" value="${curId}" placeholder="z. B. 4697805"
               onkeydown="if(event.key==='Enter') saveAndSyncApi()" />
        <button type="button" style="padding:10px 12px;" title="ID in Zwischenablage kopieren" onclick="copyIdText(document.getElementById('apiIdInput').value, this, event)">📋 Kopieren</button>
        <button class="btn-green" style="padding:10px 16px;" onclick="saveAndSyncApi()">🔄 Speichern &amp; Live-Elo</button>
      </div>
      <div id="ioMsg" style="color:var(--accent); font-weight:700; font-size:13px; min-height:18px;"></div>
    </div>
  `;
  document.getElementById("ioModal").classList.add("open");
}

async function saveAndSyncApi() {
  const bid = (document.getElementById("apiIdInput").value || "").trim();
  const el = document.getElementById("ioMsg");
  if (el) el.textContent = "⏳ Rufe Ranked-1v1-Elo von Brawlhalla API v1 ab...";
  const res = await pyCall("save_and_sync_api", bid, "");
  if (el && res) {
    el.style.color = res.ok ? "#4ade80" : "#f87171";
    el.textContent = res.message || "Fertig";
  }
  const st = await pyCall("get_state");
  renderState(st);
}

async function quickSyncElo() {
  const curId = (STATE && STATE.brawlhalla_id) || "";
  if (!curId) {
    openApiModal();
    return;
  }
  const res = await pyCall("sync_elo_now");
  const st = await pyCall("get_state");
  renderState(st);
  if (res && !res.ok) {
    alert(res.message || "Elo-Sync fehlgeschlagen.");
  }
}

async function openMatchDetail(matchId) {
  const det = await pyCall("get_match_detail", matchId);
  if (!det) return;
  renderMatchDetailObject(det);
}

async function openReplayFileDetail(filename) {
  const det = await pyCall("get_replay_file_detail", filename);
  if (!det) {
    alert("Replay konnte nicht gelesen werden.");
    return;
  }
  renderMatchDetailObject(det);
}

function renderMatchDetailObject(det) {
  CURRENT_DETAIL_MATCH = det;

  const out = det.outcome || "OFFEN";
  const outEl = document.getElementById("detOutcome");
  outEl.textContent = out;
  outEl.style.color = out === "WIN" ? "#22c55e" : (out === "LOSS" ? "#ef4444" : "#f59e0b");
  document.getElementById("detMode").textContent = `${det.mode || "Unranked"} 1v1`;
  document.getElementById("detMetaRight").textContent = `${det.date || ""} ${det.time || ""}  |  Map: ${det.map_name || "-"}`;

  const renderSide = (sideLabel, name, meta, isMe) => {
    const m = meta || {};
    const imgHtml = m.image_data_uri
      ? `<img src="${m.image_data_uri}" alt="${m.legend || ""}" />`
      : `<div style="font-size:11px; color:#94a3b8; padding:8px;">${m.legend || "Legende"}<br/>${m.skin || ""}</div>`;

    const hasSkinBtn = m.costume_id && Number(m.costume_id) > 0;
    const hasStanceBtn = m.hero_id && m.stance_id && Number(m.stance_id) > 0 && !m.stance_exact;

    return `
      <div class="player-card ${isMe ? "" : "opp"}">
        <div style="font-size:10px; font-weight:800; color:${isMe ? "#22c55e" : "#ef4444"};">${sideLabel}</div>
        <div style="font-size:15px; font-weight:800; margin-top:2px;">${escHtml(name || (isMe ? "Du" : "Gegner"))}</div>
        ${(() => {
          const cid = isMe
            ? ((m.acc_id && Number(m.acc_id) >= 1000) ? String(m.acc_id) : ((STATE && STATE.brawlhalla_id) || ""))
            : ((m.acc_id && Number(m.acc_id) >= 1000) ? String(m.acc_id) : ((det.opp_elo_info && det.opp_elo_info.brawlhalla_id) || ""));
          if (!cid) return "";
          const safeCid = String(cid).replace(/'/g, "\\'");
          return `<div style="margin-top:2px;"><span class="copy-id" style="font-size:10.5px; color:var(--text-muted);" title="Brawlhalla-ID kopieren" onclick="copyIdText('${safeCid}', this, event)">ID #${cid} 📋</span></div>`;
        })()}
        <div id="skinBox_${isMe ? 'my_meta' : 'opp_meta'}" class="skin-box">${imgHtml}</div>
        <div style="font-size:14px; font-weight:800;">${m.legend || "Unbekannt"}</div>
        <div style="font-size:12px; font-weight:700; color:var(--accent); margin-top:2px;">${m.skin || "Base Skin"}</div>
        <div style="font-size:11.5px; color:var(--text-muted); margin-top:6px;">Stance: <b>${m.stance || "Standard (Base)"}</b></div>
        <div style="font-size:11.5px; color:var(--text-muted); margin-top:4px; display:inline-flex; align-items:center; gap:6px;">
          <span style="display:inline-block; width:11px; height:11px; border-radius:50%; background:${m.color_hex || "#94a3b8"}; border:1px solid rgba(255,255,255,0.45);"></span>
          <span>Farbe: <b style="color:var(--text-main);">${m.color || "Standard"}</b></span>
        </div>
        ${isMe ? renderMyEloBadgeHtml(det.my_elo_info) : `<div id="oppEloBadge" style="width:100%;">${renderOppEloBadgeHtml(det.id, det.opp_elo_info)}</div>`}
        <div style="display:flex; gap:5px; margin-top:10px; width:100%; flex-wrap:wrap;">
          ${hasSkinBtn ? `<button style="flex:1; font-size:11px; padding:5px 6px;" onclick="renameSkinPrompt(${Number(m.costume_id)}, '${(m.legend || "").replace(/'/g, "\\'")}')">✏ Skin</button>` : ""}
          ${(m.color_id !== null && m.color_id !== undefined) ? `<button style="flex:1; font-size:11px; padding:5px 6px; color:${m.color_hex || "var(--accent)"};" onclick="openColorEditModal(${Number(m.color_id)}, '${(m.color || "").replace(/'/g, "\\'")}', '${m.color_hex || "#38bdf8"}')">✏ Farbe</button>` : ""}
          ${hasStanceBtn ? `<button style="flex:1; font-size:11px; padding:5px 6px; color:var(--accent);" onclick="renameStancePrompt(${Number(m.hero_id)}, ${Number(m.stance_id)}, '${(m.legend || "").replace(/'/g, "\\'")}')">✏ Stance</button>` : ""}
        </div>
      </div>
    `;
  };

  const sm = det.stocks_me, so = det.stocks_opp;
  const stockMain = (sm !== null && sm !== undefined && so !== null && so !== undefined) ? `${sm} : ${so}` : out;
  const stockSub = (sm === 3 && so === 0) ? "🔥 3-STOCK!" : ((sm === 0 && so === 3) ? "💀 3-Stocked" : "Verbleibende Stocks");
  const dur = Number(det.duration_sec || 0);
  const durStr = dur > 0 ? `${Math.floor(dur / 60)}:${String(dur % 60).padStart(2, "0")} Min` : "-";

  const kos = (det.ko_events || []).slice(0, 8).map(ev => {
    const t = Math.round(Number(ev.time_sec || 0));
    const mm = `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
    const isOppKo = ev.victim === "opp";
    return `<div style="color:${isOppKo ? "#86efac" : "#fca5a5"};">${mm} ${isOppKo ? "🏆 Gegner KO" : "💀 Eigener Stock weg"}</div>`;
  }).join("");

  const centerHtml = `
    <div class="vs-center">
      <div style="font-size:13px; font-weight:800; color:var(--text-muted);">VS</div>
      <div style="font-size:28px; font-weight:900; color:${outEl.style.color}; margin:2px 0;">${stockMain}</div>
      <div style="font-size:10.5px; font-weight:700; color:var(--text-muted);">${stockSub}</div>
      <div class="stat-kv"><span>Karte</span><b>${escHtml(det.map_name || "-")}</b></div>
      <div class="stat-kv"><span>Dauer</span><b>${durStr}</b></div>
      <div class="stat-kv"><span>Status</span><b>${det.reason || "Normal"}</b></div>
      <div class="stat-kv"><span>Elo</span><b>${det.elo || "-"}</b></div>
      ${kos ? `<div class="ko-list">${kos}</div>` : ""}
    </div>
  `;

  document.getElementById("detContent").innerHTML =
    renderSide("DU", det.profile || STATE.active_profile, det.my_meta, true) +
    centerHtml +
    renderSide("GEGNER", det.opponent || "Gegner", det.opp_meta, false);

  document.getElementById("detailModal").classList.add("open");
}

let EDITING_COLOR_ID = null;
const COLOR_QUICK_PRESETS = [
  ["Skyforged", "#60a5fa"],
  ["Goldforged", "#facc15"],
  ["Schwarz", "#18181b"],
  ["Weiß", "#f8fafc"],
  ["Gala", "#f1f5f9"],
  ["Home Team", "#e11d48"],
  ["Haunting", "#c084fc"],
  ["Heatwave", "#fb923c"],
  ["Charged OG", "#84cc16"],
  ["Soul Fire", "#2dd4bf"],
  ["Synthwave", "#e879f9"],
  ["Coat of Lions", "#fbbf24"],
  ["Community Colors", "#38bdf8"],
  ["Esports v1", "#38bdf8"],
  ["Esports v2", "#fb923c"],
  ["Esports v3", "#a855f7"],
  ["Esports v4", "#f59e0b"],
  ["Esports v5", "#ef4444"],
  ["Raven's Honor", "#a78bfa"],
  ["Bifrost", "#c084fc"]
];

function openColorEditModal(colorId, curName, curHex) {
  EDITING_COLOR_ID = Number(colorId);
  document.getElementById("colorEditTitle").textContent = `🎨 Farbe zuordnen (ID #${EDITING_COLOR_ID})`;
  const isPlaceholder = !curName || curName.startsWith("Farbe #");
  document.getElementById("editColorName").value = isPlaceholder ? "" : curName;
  const safeHex = /^#[0-9a-fA-F]{6}$/.test(curHex || "") ? curHex : "#38bdf8";
  document.getElementById("editColorHex").value = safeHex;
  document.getElementById("editColorPicker").value = safeHex;

  const pills = document.getElementById("colorPresetPills");
  pills.innerHTML = COLOR_QUICK_PRESETS.map(([n, h]) => `
    <button style="padding:4px 8px; font-size:11px; display:inline-flex; align-items:center; gap:5px;"
            onclick="pickColorPreset('${n.replace(/'/g, "\\'")}', '${h}')">
      <span style="display:inline-block; width:9px; height:9px; border-radius:50%; background:${h}; border:1px solid rgba(255,255,255,0.4);"></span>
      ${n}
    </button>
  `).join("");

  document.getElementById("colorEditModal").classList.add("open");
}

function pickColorPreset(name, hex) {
  document.getElementById("editColorName").value = name;
  document.getElementById("editColorHex").value = hex;
  document.getElementById("editColorPicker").value = hex;
}

async function saveColorEdit() {
  if (EDITING_COLOR_ID === null) return;
  const name = (document.getElementById("editColorName").value || "").trim();
  const hex = (document.getElementById("editColorHex").value || "#38bdf8").trim();
  if (!name) return;
  await pyCall("save_color_name_api", EDITING_COLOR_ID, name, hex);
  closeModal("colorEditModal");
  if (CURRENT_DETAIL_MATCH) { if (String(CURRENT_DETAIL_MATCH.id || "").startsWith("preview_") && CURRENT_DETAIL_MATCH.replay) openReplayFileDetail(CURRENT_DETAIL_MATCH.replay); else openMatchDetail(CURRENT_DETAIL_MATCH.id); }
}

async function renameSkinPrompt(costumeId, legendName) {
  const newName = prompt(`Englischer Skin-Name für ${legendName} (ID #${costumeId}):`);
  if (!newName || !newName.trim()) return;
  await pyCall("save_skin_name_api", costumeId, newName.trim());
  if (CURRENT_DETAIL_MATCH) { if (String(CURRENT_DETAIL_MATCH.id || "").startsWith("preview_") && CURRENT_DETAIL_MATCH.replay) openReplayFileDetail(CURRENT_DETAIL_MATCH.replay); else openMatchDetail(CURRENT_DETAIL_MATCH.id); }
}

async function renameStancePrompt(heroId, stanceId, legendName) {
  const choices = [
    "Angriff (+STR)",
    "Geschick (+DEX)",
    "Verteidigung (+DEF)",
    "Tempo (+SPD)",
    "Super Angriff (+2 STR)",
    "Super Geschick (+2 DEX)",
    "Super Verteidigung (+2 DEF)",
    "Super Tempo (+2 SPD)",
    "Challenge Stance (-2 Alle)"
  ];
  const choice = prompt(`${legendName} – Stance-Slot #${stanceId} wählen:\n` + choices.map((c, i) => `${i+1}. ${c}`).join("\n"), "Verteidigung (+DEF)");
  if (!choice || !choice.trim()) return;
  const idx = parseInt(choice.trim(), 10);
  const finalLabel = (!isNaN(idx) && idx >= 1 && idx <= choices.length) ? choices[idx - 1] : choice.trim();
  await pyCall("save_stance_name_api", heroId, stanceId, finalLabel);
  if (CURRENT_DETAIL_MATCH) { if (String(CURRENT_DETAIL_MATCH.id || "").startsWith("preview_") && CURRENT_DETAIL_MATCH.replay) openReplayFileDetail(CURRENT_DETAIL_MATCH.replay); else openMatchDetail(CURRENT_DETAIL_MATCH.id); }
}

let ACC_VIEW = "overview";
let ACC_MODE = "All";
let ACC_LAST_DATA = null;
let WEAPON_SORT = { key: "", dir: -1 };

function setAccView(view) {
  ACC_VIEW = view === "weapons" ? "weapons" : "overview";
  openAccountStatsModal(ACC_MODE);
}

async function openAccountStatsModal(modeFilter) {
  const mf = modeFilter || "All";
  ACC_MODE = mf;
  [["overview", "accViewOverview"], ["weapons", "accViewWeapons"]].forEach(([v, id]) => {
    const b = document.getElementById(id);
    if (b) b.className = "acc-view-btn" + (v === ACC_VIEW ? " active" : "");
  });
  ["All", "Unranked", "Ranked", "Custom"].forEach(k => {
    const b = document.getElementById("accFilt" + k);
    if (b) b.className = "acc-filter-btn" + (k === mf ? " active" : "");
  });
  const data = await pyCall("get_account_stats", mf);
  const body = document.getElementById("accStatsBody");
  if (!data || !data.profile) {
    body.innerHTML = `<div style="color:var(--text-muted); padding:10px;">Bitte zuerst ein Profil anlegen oder auswählen.</div>`;
    document.getElementById("accountStatsModal").classList.add("open");
    return;
  }

  document.getElementById("accStatsTitle").textContent = `📊 Account-Stats – ${data.profile}`;
  const accSubEl = document.getElementById("accStatsSub");
  const baseSub = mf === "All" ? "Gesamter Account (Unranked + Ranked + Custom)" : `${mf} 1v1`;
  const myBid = (STATE && STATE.brawlhalla_id) ? String(STATE.brawlhalla_id).trim() : "";
  if (myBid) {
    const safeMyBid = myBid.replace(/'/g, "\\'");
    accSubEl.innerHTML = `${baseSub} &nbsp;<span class="copy-id" style="color:var(--accent); font-weight:700;" title="Brawlhalla-ID kopieren" onclick="copyIdText('${safeMyBid}', this, event)">ID #${myBid} 📋</span>`;
  } else {
    accSubEl.textContent = baseSub;
  }

  ACC_LAST_DATA = data;
  if (ACC_VIEW === "weapons") {
    body.innerHTML = renderWeaponsView(data);
    document.getElementById("accountStatsModal").classList.add("open");
    return;
  }

  const netSign = data.netto > 0 ? "+" : "";
  const wrCol = data.winrate >= 55 ? "#22c55e" : (data.winrate >= 45 ? "#f59e0b" : "#ef4444");

  const topLegendsHtml = (data.top_legends || []).length
    ? data.top_legends.map((lg, i) => `
        <div class="acc-row">
          <span><b>#${i + 1} ${lg.name}</b> <span style="color:var(--text-muted);">(${lg.games} Spiele)</span></span>
          <span style="font-weight:700; color:${lg.winrate >= 50 ? "#22c55e" : "#fca5a5"};">${lg.wins}W / ${lg.losses}L (${lg.winrate.toFixed(1)} %)</span>
        </div>
      `).join("")
    : `<div style="color:var(--text-muted); font-size:12px;">Noch keine Legenden-Daten aus Replays vorhanden.</div>`;

  const topMapsHtml = (data.top_maps || []).length
    ? data.top_maps.map(mp => `
        <div class="acc-row">
          <span><b>${mp.name}</b> <span style="color:var(--text-muted);">(${mp.games} Spiele)</span></span>
          <span style="font-weight:700; color:${mp.winrate >= 50 ? "#22c55e" : "#fca5a5"};">${mp.winrate.toFixed(1)} %</span>
        </div>
      `).join("")
    : `<div style="color:var(--text-muted); font-size:12px;">Noch keine Map-Daten vorhanden.</div>`;

  const curStreakTxt = data.current_streak_count > 0
    ? `${data.current_streak_count}× ${data.current_streak_type}`
    : "Keine Serie";
  const curStreakCol = data.current_streak_type === "WIN" ? "#22c55e" : (data.current_streak_type === "LOSS" ? "#ef4444" : "var(--text-muted)");

  const avgDur = Number(data.avg_duration_sec || 0);
  const avgDurStr = avgDur > 0 ? `${Math.floor(avgDur / 60)}:${String(avgDur % 60).padStart(2, "0")} Min` : "-";

  body.innerHTML = `
    <div class="acc-stats-grid">
      <div class="acc-box">
        <div class="acc-box-title">🏆 Gesamt W/L &amp; Winrate</div>
        <div style="display:flex; align-items:baseline; justify-content:space-between;">
          <div style="font-size:28px; font-weight:900; color:${wrCol};">${data.winrate.toFixed(1)} %</div>
          <div style="font-size:13px; font-weight:700; color:var(--text-muted);">${data.total_matches} Spiele (${netSign}${data.netto})</div>
        </div>
        <div class="acc-row" style="margin-top:6px;">
          <span style="color:#22c55e; font-weight:700;">Wins: ${data.wins}</span>
          <span style="color:#ef4444; font-weight:700;">Losses: ${data.losses}</span>
        </div>
      </div>

      <div class="acc-box">
        <div class="acc-box-title">🎯 Stock-Siege (Dominanz)</div>
        <div class="stock-pills">
          <div class="stock-pill">
            <div class="sp-lbl">🔥 3:0</div>
            <div class="sp-val" style="color:#22c55e;">${data.stock_3_0}</div>
          </div>
          <div class="stock-pill">
            <div class="sp-lbl">💪 2:0</div>
            <div class="sp-val" style="color:#38bdf8;">${data.stock_2_0}</div>
          </div>
          <div class="stock-pill">
            <div class="sp-lbl">⚡ 1:0</div>
            <div class="sp-val" style="color:#f59e0b;">${data.stock_1_0}</div>
          </div>
        </div>
        <div style="font-size:11px; color:var(--text-muted); margin-top:7px; text-align:right;">
          Selbst 0:3 kassiert: <b style="color:#fca5a5;">${data.stock_0_3}×</b>
        </div>
      </div>

      <div class="acc-box">
        <div class="acc-box-title">⚔️ Meistgespielte Helden (Main)</div>
        ${topLegendsHtml}
      </div>

      <div class="acc-box">
        <div class="acc-box-title">🔥 Win-Streak &amp; Match-Tempo</div>
        <div class="acc-row">
          <span>Längste Win-Streak</span>
          <b style="color:#22c55e;">🔥 ${data.best_win_streak} Wins in Folge</b>
        </div>
        <div class="acc-row">
          <span>Aktuelle Serie</span>
          <b style="color:${curStreakCol};">${curStreakTxt}</b>
        </div>
        <div class="acc-row">
          <span>Ø Match-Dauer</span>
          <b style="color:var(--accent);">⏱ ${avgDurStr}</b>
        </div>
        <div class="acc-row">
          <span>Gegner zum Quit gebracht</span>
          <b style="color:#c084fc;">🚪 ${data.opp_quits}×</b>
        </div>
      </div>

      <div class="acc-box full">
        <div class="acc-box-title">🗺 Beste Maps (Winrate pro Arena)</div>
        ${topMapsHtml}
      </div>
    </div>
  `;
  document.getElementById("accountStatsModal").classList.add("open");
}

// ================= WAFFEN-STATISTIK (v0.81) =================
// ================= CLAN-RANG & CLAN-XP (v0.84) =================
// Rang -> [Icon, deutscher Name, Akzentfarbe, helle Farbe]
const CLAN_RANKS_DE = {
  leader:  ["👑", "Anführer", "#facc15", "#fef08a"],
  officer: ["⭐", "Offizier", "#38bdf8", "#bae6fd"],
  member:  ["🛡", "Mitglied", "#c084fc", "#e9d5ff"],
  recruit: ["🌱", "Rekrut",   "#4ade80", "#bbf7d0"]
};
function fmtNumDe(n) { return Number(n || 0).toLocaleString("de-DE"); }
function fmtShortNum(n) {
  const v = Number(n || 0);
  if (v >= 1000000) return (v / 1000000).toLocaleString("de-DE", { maximumFractionDigits: 1 }) + " Mio.";
  if (v >= 1000) return (v / 1000).toLocaleString("de-DE", { maximumFractionDigits: 1 }) + "k";
  return String(v);
}
function _clanRankInfo(rank) {
  const r = CLAN_RANKS_DE[String(rank || "").toLowerCase()];
  return r ? { icon: r[0], label: r[1], color: r[2], light: r[3] } : (rank ? { icon: "🛡", label: String(rank), color: "#c084fc", light: "#e9d5ff" } : null);
}
function _clanDurationDE(joinTs) {
  if (!joinTs) return "";
  const days = Math.max(0, Math.floor((Date.now() / 1000 - joinTs) / 86400));
  const y = Math.floor(days / 365), m = Math.floor((days % 365) / 30.4);
  if (y > 0) return `${y} ${y === 1 ? "Jahr" : "Jahre"}${m > 0 ? ` ${m} Mon.` : ""}`;
  if (m > 0) return `${m} ${m === 1 ? "Monat" : "Monate"}`;
  return `${days} ${days === 1 ? "Tag" : "Tage"}`;
}
function renderClanBadges(p) {
  const d = p.clan_details || {};
  const rk = _clanRankInfo(d.rank);
  const accent = rk ? rk.color : "#c084fc";
  const rankPill = rk
    ? `<span class="clan-rank" style="--clan-rank:${accent};">${rk.icon} ${escHtml(rk.label)}</span>`
    : "";
  const clan = `<span class="clan-chip" data-clan-tip="1" style="--clan-acc:${accent};">
      <span class="clan-ico">🛡</span><span class="clan-name">${escHtml(p.clan_name)}</span>${rankPill}
    </span>`;
  const xp = d.personal_xp
    ? `<span class="clan-chip clan-xp" data-clan-tip="1" style="--clan-acc:#c084fc;">
        <span class="clan-xp-lbl">Clan-XP</span><b>${fmtShortNum(d.personal_xp)}</b>${d.personal_xp_this_week ? `<span class="clan-week">▲ ${fmtShortNum(d.personal_xp_this_week)}</span>` : ""}
      </span>`
    : "";
  return clan + xp;
}
function _showClanTooltip(anchorEl, p) {
  const tip = document.getElementById("rankBadgeTooltip");
  if (!tip || !p || !p.clan_name) return;
  const d = p.clan_details || {};
  const rk = _clanRankInfo(d.rank);
  const accent = rk ? rk.color : "#c084fc";
  const since = d.join_date ? new Date(d.join_date * 1000).toLocaleDateString("de-DE") : "";
  const ladder = ["recruit", "member", "officer", "leader"];
  const lvl = ladder.indexOf(String(d.rank || "").toLowerCase()) + 1;
  const row = (lbl, val) => `<div class="ct-row"><span>${lbl}</span><b>${val}</b></div>`;
  tip.style.borderColor = accent;
  tip.innerHTML = `
    <div style="display:flex; align-items:center; justify-content:space-between; gap:12px;">
      <span style="font-size:14px; font-weight:900; color:#e9d5ff;">🛡 ${escHtml(p.clan_name)}</span>
      ${rk ? `<span style="font-size:12.5px; font-weight:800; color:${rk.light};">${rk.icon} ${escHtml(rk.label)}</span>` : ""}
    </div>
    ${lvl > 0 ? `<div class="rt-bars-row">${ladder.map((r, i) => `<span class="rt-bar-seg" title="${CLAN_RANKS_DE[r][1]}" style="${i < lvl ? `background:linear-gradient(180deg, ${CLAN_RANKS_DE[r][3]}, ${CLAN_RANKS_DE[r][2]}); border-color:${CLAN_RANKS_DE[r][2]}; box-shadow:0 0 8px ${CLAN_RANKS_DE[r][2]}88;` : ""}"></span>`).join("")}</div>
      <div style="display:flex; justify-content:space-between; font-size:9.5px; color:#64748b; margin-top:2px;"><span>Rekrut</span><span>Anführer</span></div>` : ""}
    ${d.personal_xp ? row("Clan-XP", fmtNumDe(d.personal_xp)) : ""}
    ${d.personal_xp_this_week ? row("Diese Woche", `<span style="color:#86efac;">+${fmtNumDe(d.personal_xp_this_week)}</span>`) : ""}
    ${since ? row("Im Clan seit", `${since} <span style="color:#94a3b8; font-weight:600;">(${_clanDurationDE(d.join_date)})</span>`) : ""}
    ${!d.personal_xp && !rk ? `<div style="margin-top:5px; font-size:10.5px; color:#94a3b8;">Rang und Clan-XP werden beim nächsten Laden des Profils ergänzt.</div>` : ""}
  `;
  tip.classList.add("visible");
  _positionRankBadgeTooltip(anchorEl);
}
function _bindClanTooltips(p) {
  document.querySelectorAll('[data-clan-tip="1"]').forEach(el => {
    if (el.dataset.clanBound) return;
    el.dataset.clanBound = "1";
    el.addEventListener("mouseenter", () => _showClanTooltip(el, p));
    el.addEventListener("mousemove", () => {
      const tip = document.getElementById("rankBadgeTooltip");
      if (tip && tip.classList.contains("visible")) _positionRankBadgeTooltip(el);
    });
    el.addEventListener("mouseleave", () => _hideRankBadgeTooltip());
  });
}

function fmtHeldTime(sec) {
  const s = Number(sec || 0);
  if (s <= 0) return "–";
  const h = Math.floor(s / 3600);
  const m = Math.round((s % 3600) / 60);
  return h > 0 ? `${h} h ${String(m).padStart(2, "0")} min` : `${m} min`;
}
function wrColor(wr, games) {
  if (!games) return "var(--text-muted)";
  return wr >= 55 ? "#22c55e" : (wr >= 45 ? "#f59e0b" : "#ef4444");
}
function sortWeapons(key) {
  if (WEAPON_SORT.key === key) WEAPON_SORT.dir *= -1;
  else WEAPON_SORT = { key, dir: -1 };
  const body = document.getElementById("accStatsBody");
  if (body && ACC_LAST_DATA) body.innerHTML = renderWeaponsView(ACC_LAST_DATA);
}
async function refreshWeaponApi(bid) {
  const btn = document.getElementById("weaponApiBtn");
  if (btn) { btn.disabled = true; btn.textContent = "⏳ Lade API-Werte..."; }
  const res = await pyCall("load_player_profile_by_id", bid, true);
  if (!res || res.status !== "profile") {
    const msg = (res && res.message) ? res.message : "API-Werte konnten nicht geladen werden.";
    if (btn) { btn.disabled = false; btn.textContent = "🔄 Erneut versuchen"; }
    const info = document.getElementById("weaponApiInfo");
    if (info) info.innerHTML = `<span style="color:#fca5a5;">${escHtml(msg)}</span>`;
    return;
  }
  openAccountStatsModal(ACC_MODE);
}
function renderWeaponsView(data) {
  const w = data.weapons || {};
  let rows = (w.rows || []).slice();
  const hl = w.highlights || {};
  const modeTxt = ACC_MODE === "All" ? "alle Modi" : `${ACC_MODE} 1v1`;

  if (!rows.length) {
    return `<div class="acc-box" style="color:var(--text-muted); font-size:12.5px; line-height:1.5;">
      Noch keine Waffen-Daten vorhanden. Sobald Replays mit erkannter Legende im Tracker sind, erscheinen hier deine Waffen.
      ${w.brawlhalla_id ? `<div style="margin-top:10px;"><button id="weaponApiBtn" onclick="refreshWeaponApi('${escJs(w.brawlhalla_id)}')">🔄 API-Werte laden</button></div>` : ""}
    </div>`;
  }

  if (WEAPON_SORT.key) {
    const k = WEAPON_SORT.key, d = WEAPON_SORT.dir;
    rows.sort((a, b) => (k === "name" ? String(a.name).localeCompare(String(b.name)) : (Number(a[k] || 0) - Number(b[k] || 0))) * d);
  }

  const byName = {};
  rows.forEach(r => { byName[r.name] = r; });
  const card = (icon, label, wname, valueHtml, hint) => {
    const r = wname ? byName[wname] : null;
    return `<div class="weapon-hl">
      <div class="weapon-hl-lbl">${icon} ${label}</div>
      <div class="weapon-hl-name">${r ? escHtml(r.name) : "–"}</div>
      <div class="weapon-hl-val">${r ? valueHtml(r) : `<span style="color:var(--text-muted);">${hint}</span>`}</div>
    </div>`;
  };
  const hlHtml = `<div class="weapon-hl-grid">
    ${card("❤️", "Lieblingswaffe", hl.most_played, r => w.has_api ? `${fmtHeldTime(r.time_held_sec)} in der Hand (${r.time_share.toFixed(1)} %)` : `${r.games} Matches (${r.pick_share.toFixed(1)} %)`, "Noch keine Daten")}
    ${card("🏆", "Beste Winrate", hl.best_winrate, r => `<span style="color:${wrColor(r.winrate, r.games)};">${r.winrate.toFixed(1)} %</span> in ${r.wins + r.losses} Matches`, "Ab 5 Matches pro Waffe")}
    ${card("💥", "Höchster Schaden/Min", hl.most_dangerous, r => `${r.dmg_per_min.toFixed(0)} Schaden/Min · ${r.kos_per_hour.toFixed(0)} KOs/h`, "Braucht API-Werte (ab 10 Min Haltezeit)")}
  </div>`;

  let apiInfo = "";
  const bid = w.brawlhalla_id || "";
  const btn = bid ? `<button id="weaponApiBtn" style="font-size:11px; padding:4px 9px;" onclick="refreshWeaponApi('${escJs(bid)}')">🔄 API-Werte aktualisieren</button>` : "";
  if (!bid) {
    apiInfo = `Für Haltezeit, Schaden und KOs pro Waffe bitte im Profil deine Brawlhalla-ID hinterlegen.`;
  } else if (w.has_api) {
    const dt = w.api_cached_at ? new Date(w.api_cached_at * 1000).toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" }) : "?";
    apiInfo = `Haltezeit, Schaden &amp; KOs: Brawlhalla-API, gesamter Account (alle Modi), Stand ${dt}.`;
  } else if (w.api_has_fields === false) {
    apiInfo = `Die Brawlhalla-API liefert für deinen Account gerade keine Waffenwerte – angezeigt werden nur deine Replay-Werte.`;
  } else {
    apiInfo = `Noch keine API-Werte geladen – Haltezeit, Schaden und KOs erscheinen nach dem ersten Abruf.`;
  }

  const th = (key, label, title) => {
    const arrow = WEAPON_SORT.key === key ? (WEAPON_SORT.dir < 0 ? " ▼" : " ▲") : "";
    return `<th title="${title}" onclick="sortWeapons('${key}')">${label}${arrow}</th>`;
  };
  const maxShare = Math.max(1, ...rows.map(r => w.has_api ? r.time_share : r.pick_share));
  const tableRows = rows.map(r => {
    const share = w.has_api ? r.time_share : r.pick_share;
    const trend = (w.trend_days && r.trend_time_sec > 0) ? `<div class="weapon-sub">+${fmtHeldTime(r.trend_time_sec)} in ${w.trend_days} T.</div>` : "";
    const legs = (r.top_legends || []).length ? `<div class="weapon-sub">${r.top_legends.map(escHtml).join(", ")}</div>` : "";
    return `<tr>
      <td><b>${escHtml(r.name)}</b>${legs}
        <div class="weapon-bar"><span style="width:${(share / maxShare * 100).toFixed(1)}%;"></span></div></td>
      <td>${r.games || "–"}${r.games ? `<div class="weapon-sub">${r.pick_share.toFixed(1)} %</div>` : ""}</td>
      <td style="color:${wrColor(r.winrate, r.wins + r.losses)}; font-weight:800;">${(r.wins + r.losses) ? r.winrate.toFixed(1) + " %" : "–"}
        ${(r.recent_games >= 5 && (r.wins + r.losses) > r.recent_games) ? `<div class="weapon-sub">letzte ${r.recent_games}: ${r.recent_winrate.toFixed(0)} %</div>` : ""}</td>
      <td>${r.games ? r.kos_per_game.toFixed(2) + " / " + r.falls_per_game.toFixed(2) : "–"}</td>
      <td>${r.api ? fmtHeldTime(r.time_held_sec) + `<div class="weapon-sub">${r.time_share.toFixed(1)} %</div>` + trend : "–"}</td>
      <td>${r.api && r.dmg_per_min > 0 ? r.dmg_per_min.toFixed(0) : "–"}</td>
      <td>${r.api && r.kos_per_hour > 0 ? r.kos_per_hour.toFixed(0) : "–"}</td>
    </tr>`;
  }).join("");

  const pairHtml = (w.pairs || []).length
    ? w.pairs.map(p => `<div class="acc-row"><span><b>${escHtml(p.name)}</b> <span style="color:var(--text-muted);">(${p.games})</span></span>
        <b style="color:${wrColor(p.winrate, p.wins + p.losses)};">${(p.wins + p.losses) ? p.winrate.toFixed(1) + " %" : "–"}</b></div>`).join("")
    : `<div style="color:var(--text-muted); font-size:12px;">Noch keine Daten.</div>`;
  const vsList = (w.vs || []).filter(v => (v.wins + v.losses) >= 3);
  const vsHtml = vsList.length
    ? vsList.slice(0, 6).map(v => `<div class="acc-row"><span>Gegen <b>${escHtml(v.name)}</b> <span style="color:var(--text-muted);">(${v.wins + v.losses})</span></span>
        <b style="color:${wrColor(v.winrate, v.wins + v.losses)};">${v.winrate.toFixed(1)} %</b></div>`).join("")
    : `<div style="color:var(--text-muted); font-size:12px;">Ab 3 Matches gegen eine Waffe.</div>`;

  const unmapped = (w.unmapped_legends || []).length
    ? `<div class="weapon-note">⚠️ Waffen unbekannt für: ${w.unmapped_legends.map(escHtml).join(", ")} – werden nach dem nächsten Legenden-Abgleich mit der API ergänzt.</div>` : "";

  return `
    ${hlHtml}
    <div class="weapon-api-bar"><span id="weaponApiInfo">${apiInfo}</span>${btn}</div>
    <div class="acc-box full" style="padding:8px 10px; overflow-x:auto;">
      <table class="weapon-table">
        <thead><tr>
          ${th("name", "Waffe", "Nach Name sortieren")}
          ${th("games", "Matches", `Matches mit dieser Waffe im Kit (${modeTxt})`)}
          ${th("winrate", "Winrate", "Siege / (Siege + Niederlagen) – nur Replays")}
          ${th("kos_per_game", "Ø KOs / Falls", "Durchschnitt pro Match laut Replay")}
          ${th("time_held_sec", "Haltezeit", "Wie lange du die Waffe in der Hand hattest (API)")}
          ${th("dmg_per_min", "Schaden/Min", "Schaden pro Minute in der Hand (API)")}
          ${th("kos_per_hour", "KOs/h", "KOs pro Stunde in der Hand (API)")}
        </tr></thead>
        <tbody>${tableRows}</tbody>
      </table>
    </div>
    <div class="acc-stats-grid" style="margin-top:12px;">
      <div class="acc-box"><div class="acc-box-title">🤝 Deine Waffen-Kombos</div>${pairHtml}</div>
      <div class="acc-box"><div class="acc-box-title">🛡 Gegen diese Waffen (schwächste zuerst)</div>${vsHtml}</div>
    </div>
    ${unmapped}
    <div class="weapon-note">Matches &amp; Winrate stammen aus deinen Replays (${modeTxt}). Ein Match zählt für beide Waffen deiner Legende, weil das Replay nicht verrät, welche Waffe du wie lange gehalten hast – dafür gibt es Haltezeit, Schaden und KOs aus der API.</div>
  `;
}

let OBS_INFO = null;

function pingObsPreviewFrame() {
  const fr = document.getElementById("obsPreviewFrame");
  if (fr && fr.contentWindow) {
    try { fr.contentWindow.postMessage("obs_refresh", "*"); } catch {}
  }
}

async function openObsModal() {
  const info = await pyCall("get_obs_info");
  renderObsModal(info, true);
  document.getElementById("obsModal").classList.add("open");
}

function renderObsModal(info, forceRebuildIframe=false) {
  if (!info) return;
  OBS_INFO = info;
  const badge = document.getElementById("obsStatusBadge");
  if (badge) {
    badge.textContent = info.running ? `🟢 Aktiv (Port ${info.port})` : "⚪ Aus";
    badge.style.color = info.running ? "#4ade80" : "var(--text-muted)";
  }

  const existingFrame = document.getElementById("obsPreviewFrame");
  const canPatchInPlace = !forceRebuildIframe && existingFrame && info.running && existingFrame.dataset.url === info.url;
  if (canPatchInPlace) {
    const wEl = document.getElementById("obsLiveW");
    const lEl = document.getElementById("obsLiveL");
    const eEl = document.getElementById("obsLiveElo");
    const subElo = document.getElementById("obsEloSubTxt");
    const bgLbl = document.getElementById("obsBgFileLbl");
    if (wEl) wEl.textContent = String(info.wins ?? 0);
    if (lEl) lEl.textContent = String(info.losses ?? 0);
    if (eEl) {
      const ed = Number(info.elo_delta ?? 0);
      eEl.textContent = ed > 0 ? `+${ed}` : (ed < 0 ? String(ed) : "±0");
      eEl.style.color = ed > 0 ? "#4ade80" : (ed < 0 ? "#f87171" : "#e2e8f0");
    }
    if (subElo) {
      subElo.textContent = info.cur_elo > 0
        ? `Start-Elo: ${info.baseline_elo || "-"} → Aktuell: ${info.cur_elo}`
        : "Tipp: Ranked-Elo synchronisiert automatisch (oder über +/- anpassbar)";
    }
    if (bgLbl) bgLbl.textContent = info.bg_name || "Integriertes Brawlhalla-Design";
    pingObsPreviewFrame();
    return;
  }

  const presets = info.presets || {};
  const presetOpts = Object.entries(presets).map(([k, lbl]) =>
    `<option value="${k}" ${k === info.preset ? "selected" : ""}>${lbl}</option>`
  ).join("");

  const modeOpts = [
    ["ranked_unranked", "Unranked + Ranked 1v1 (Empfohlen)"],
    ["ranked", "Nur Ranked 1v1"],
    ["unranked", "Nur Unranked 1v1"],
    ["all", "Alle inkl. Custom 1v1"]
  ].map(([k, lbl]) => `<option value="${k}" ${k === info.mode_filter ? "selected" : ""}>${lbl}</option>`).join("");

  const ed = Number(info.elo_delta ?? 0);
  const edStr = ed > 0 ? `+${ed}` : (ed < 0 ? String(ed) : "±0");
  const edCol = ed > 0 ? "#4ade80" : (ed < 0 ? "#f87171" : "#e2e8f0");
  const safeUrl = String(info.url || "").replace(/'/g, "\\'");

  const previewHtml = info.running
    ? `<div class="obs-preview-stage">
         <iframe id="obsPreviewFrame" class="obs-preview-frame" data-url="${info.url}" src="${info.url}" allowtransparency="true"></iframe>
       </div>`
    : `<div class="obs-preview-stage" style="color:var(--text-muted); font-size:12px; padding:16px; text-align:center;">
         OBS-Server ist pausiert. Klicke unten auf <b>„▶ OBS-Server starten“</b>, um die Live-Vorschau &amp; Browserquelle zu aktivieren.
       </div>`;

  const conflictBanner = info.port_conflict && info.port_conflict_msg
    ? `<div style="background:rgba(245,158,11,0.16); border:1px solid rgba(251,191,36,0.6); border-radius:12px; padding:10px 12px; color:#fde68a; font-size:11.5px; line-height:1.45; display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap;">
         <span style="flex:1; min-width:220px;">⚠ <b>Port-Konflikt erkannt:</b> ${escHtml(info.port_conflict_msg)}</span>
         <button class="btn-amber" style="padding:5px 10px; font-size:11.5px;" onclick="obsReclaimPort()">🔄 Port ${info.preferred_port || 5055} übernehmen</button>
       </div>`
    : "";

  document.getElementById("obsModalBody").innerHTML = `
    ${conflictBanner}
    ${previewHtml}

    <div class="obs-section">
      <div class="obs-sec-title">🔗 OBS Browserquelle (einmalig in OBS einfügen)</div>
      <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
        <input type="text" id="obsUrlInput" readonly value="${info.url || ""}"
               style="flex:1; min-width:210px; font-family:Consolas,monospace; color:#c084fc;" />
        <button class="btn-green" onclick="copyObsUrl('${safeUrl}', this, event)">📋 Link kopieren</button>
        <button class="${info.running ? "btn-danger" : "btn-green"}" onclick="toggleObsServer(${info.running ? "false" : "true"})">
          ${info.running ? "⏹ Stopp" : "▶ Starten"}
        </button>
      </div>
      <div style="font-size:11px; color:var(--text-muted); margin-top:7px; line-height:1.45;">
        In OBS Studio: <b>Quellen → + → Browser</b> → URL einfügen → Breite <b>340</b>, Höhe <b>180</b> → OK.
        Kein Extra-Fenster nötig – echte Transparenz &amp; automatische Live-Updates nach jedem Match!
      </div>
    </div>

    <div class="obs-section">
      <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-bottom:8px;">
        <div class="obs-sec-title" style="margin-bottom:0;">🎮 Stream-Session (Auto-Tracking + Feinkorrektur)</div>
        <div style="display:flex; gap:6px; align-items:center;">
          <button style="color:#facc15; padding:4px 9px; font-size:11px;" onclick="obsSyncEloNow()" title="Aktuelle Ranked-1v1-Elo abrufen">🔄 Elo syncen</button>
          <button id="obsResetBtn" class="btn-amber" style="padding:4px 10px; font-size:11.5px;" onclick="obsResetSession()">↺ Session Reset (0W / 0L / ±0)</button>
        </div>
      </div>

      <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:9px; flex-wrap:wrap;">
        <span style="font-size:11.5px; color:var(--text-muted);">Welche Matches zählen automatisch?</span>
        <select onchange="obsUpdateSetting('obs_mode_filter', this.value)">${modeOpts}</select>
      </div>

      <div class="obs-step-grid">
        <div class="obs-step-card">
          <div style="font-size:11px; color:var(--text-muted); font-weight:700;">Wins (Session)</div>
          <div id="obsLiveW" style="font-size:20px; font-weight:900; color:#4ade80; margin-top:2px;">${info.wins ?? 0}</div>
          <div class="obs-step-btns">
            <button onclick="obsAdjust('wins', -1)">−</button>
            <button onclick="obsAdjust('wins', 1)">+</button>
          </div>
        </div>
        <div class="obs-step-card">
          <div style="font-size:11px; color:var(--text-muted); font-weight:700;">Losses (Session)</div>
          <div id="obsLiveL" style="font-size:20px; font-weight:900; color:#f87171; margin-top:2px;">${info.losses ?? 0}</div>
          <div class="obs-step-btns">
            <button onclick="obsAdjust('losses', -1)">−</button>
            <button onclick="obsAdjust('losses', 1)">+</button>
          </div>
        </div>
        <div class="obs-step-card">
          <div style="font-size:11px; color:var(--text-muted); font-weight:700;">Elo-Bilanz</div>
          <div id="obsLiveElo" style="font-size:20px; font-weight:900; color:${edCol}; margin-top:2px;">${edStr}</div>
          <div class="obs-step-btns">
            <button onclick="obsAdjust('elo', -5)" title="-5 Elo">−5</button>
            <button onclick="obsAdjust('elo', -1)" title="-1 Elo">−</button>
            <button onclick="obsAdjust('elo', 1)" title="+1 Elo">+</button>
            <button onclick="obsAdjust('elo', 5)" title="+5 Elo">+5</button>
          </div>
        </div>
      </div>
      <div id="obsEloSubTxt" style="font-size:11px; color:var(--text-muted); margin-top:7px; text-align:center;">
        ${info.cur_elo > 0 ? `Start-Elo: ${info.baseline_elo || "-"} → Aktuell: ${info.cur_elo}` : "Tipp: Ranked-Elo synchronisiert automatisch (oder über +/- anpassbar)"}
      </div>
    </div>

    <div class="obs-section">
      <div class="obs-sec-title">🎨 Overlay-Design &amp; Hintergrundbild</div>
      <div style="display:grid; grid-template-columns: 1fr 1fr; gap:10px; align-items:center;">
        <div>
          <div style="font-size:11px; color:var(--text-muted); margin-bottom:4px;">Design-Stil (Preset):</div>
          <select style="width:100%;" onchange="obsUpdateSetting('obs_preset', this.value)">${presetOpts}</select>
        </div>
        <div>
          <div style="font-size:11px; color:var(--text-muted); margin-bottom:4px;">Eigenes Hintergrundbild:</div>
          <div style="display:flex; gap:5px; align-items:center;">
            <button style="flex:1;" onclick="obsChooseBgImage()">🖼 Bild wählen</button>
            <button class="btn-danger" onclick="obsClearBgImage()" title="Eigenes Bild entfernen">✕</button>
          </div>
          <div id="obsBgFileLbl" style="font-size:10.5px; color:var(--text-muted); margin-top:3px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">
            ${info.bg_name || "Integriertes Brawlhalla-Design"}
          </div>
        </div>
      </div>

      <div style="display:grid; grid-template-columns: 1fr 1fr; gap:10px; margin-top:10px;">
        <div>
          <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-muted);">
            <span>Abdunklung (Lesbarkeit):</span><b id="obsDimVal" style="color:var(--text-main);">${info.bg_dim ?? 44} %</b>
          </div>
          <input type="range" min="0" max="90" value="${info.bg_dim ?? 44}" style="width:100%; accent-color:#c084fc; cursor:pointer;"
                 oninput="document.getElementById('obsDimVal').textContent=this.value+' %'"
                 onchange="obsUpdateSetting('obs_bg_dim', Number(this.value))" />
        </div>
        <div>
          <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-muted);">
            <span>Bild-Unschärfe (Blur):</span><b id="obsBlurVal" style="color:var(--text-main);">${info.bg_blur ?? 2} px</b>
          </div>
          <input type="range" min="0" max="18" value="${info.bg_blur ?? 2}" style="width:100%; accent-color:#c084fc; cursor:pointer;"
                 oninput="document.getElementById('obsBlurVal').textContent=this.value+' px'"
                 onchange="obsUpdateSetting('obs_bg_blur', Number(this.value))" />
        </div>
        <div>
          <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-muted);">
            <span>Karten-Deckkraft:</span><b id="obsOpVal" style="color:var(--text-main);">${info.card_opacity ?? 96} %</b>
          </div>
          <input type="range" min="35" max="100" value="${info.card_opacity ?? 96}" style="width:100%; accent-color:#c084fc; cursor:pointer;"
                 oninput="document.getElementById('obsOpVal').textContent=this.value+' %'"
                 onchange="obsUpdateSetting('obs_card_opacity', Number(this.value))" />
        </div>
        <div>
          <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-muted);">
            <span>Rahmen-Glow:</span><b id="obsGlowVal" style="color:var(--text-main);">${info.glow_strength ?? 70} %</b>
          </div>
          <input type="range" min="0" max="100" value="${info.glow_strength ?? 70}" style="width:100%; accent-color:#c084fc; cursor:pointer;"
                 oninput="document.getElementById('obsGlowVal').textContent=this.value+' %'"
                 onchange="obsUpdateSetting('obs_glow_strength', Number(this.value))" />
        </div>
      </div>

      <div style="display:flex; gap:14px; flex-wrap:wrap; margin-top:10px;">
        <label class="chk-wrap" style="color:var(--text-main);">
          <input type="checkbox" ${info.show_elo ? "checked" : ""} onchange="obsUpdateSetting('obs_show_elo', this.checked)" />
          Elo-Zeile anzeigen
        </label>
        <label class="chk-wrap" style="color:var(--text-main);">
          <input type="checkbox" ${info.animate ? "checked" : ""} onchange="obsUpdateSetting('obs_animate', this.checked)" />
          Animation bei neuem Match
        </label>
      </div>
    </div>

    ${renderObsWeaponSection(info)}
  `;
}

function renderObsWeaponSection(info) {
  const mode = info.weapon_mode || "rotate";
  const secs = Number(info.rotate_seconds || 8);
  const opt = (val, icon, title, sub) => `
    <button class="obs-wmode-btn ${mode === val ? "active" : ""}" onclick="obsSetWeaponMode('${val}', this)">
      <span class="obs-wmode-ico">${icon}</span>
      <span class="obs-wmode-txt"><b>${title}</b><small>${sub}</small></span>
    </button>`;
  const wl = (info.weapons || []);
  const scopeTxt = info.weapons_scope === "session" ? "dieser Session" : "insgesamt (noch kein Match in dieser Session)";
  const preview = wl.length
    ? wl.map(w => `${escHtml(w.name)} ${w.wins}-${w.losses}`).join(" · ")
    : "Noch keine Waffen-Daten – erscheint nach dem ersten Match mit erkannter Legende.";
  const wUrl = String(info.weapons_url || "").replace(/'/g, "\\'");
  return `
    <div class="obs-section">
      <div class="obs-sec-title">⚔️ Waffen im Overlay</div>
      <div class="obs-wmode-grid">
        ${opt("rotate", "🔄", "Rotation", "W/L → Waffe → Top 3")}
        ${opt("line", "📌", "Feste Zeile", "Waffe unter der Elo")}
        ${opt("off", "⛔", "Aus", "Nur W/L + Elo")}
      </div>
      <div id="obsRotateRow" style="margin-top:10px; ${mode === "rotate" ? "" : "display:none;"}">
        <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-muted);">
          <span>Wechsel alle:</span><b id="obsRotVal" style="color:var(--text-main);">${secs} s</b>
        </div>
        <input type="range" min="4" max="30" value="${secs}" style="width:100%; accent-color:#c084fc; cursor:pointer;"
               oninput="document.getElementById('obsRotVal').textContent=this.value+' s'"
               onchange="obsUpdateSetting('obs_rotate_seconds', Number(this.value))" />
      </div>
      <div style="font-size:11px; color:var(--text-muted); margin-top:8px; line-height:1.45;">
        Aktuell ${scopeTxt}: <b style="color:var(--text-main);">${preview}</b>
      </div>
      <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap; margin-top:10px;">
        <span style="font-size:11px; color:var(--text-muted);">Eigene Waffen-Karte als zweite Browserquelle:</span>
        <input type="text" readonly value="${escHtml(info.weapons_url || "")}" style="flex:1; min-width:200px; font-family:Consolas,monospace; color:#c084fc;" />
        <button onclick="copyObsUrl('${wUrl}', this, event)">📋 Kopieren</button>
      </div>
    </div>`;
}

async function obsSetWeaponMode(mode, btn) {
  document.querySelectorAll(".obs-wmode-btn").forEach(b => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  const row = document.getElementById("obsRotateRow");
  if (row) row.style.display = mode === "rotate" ? "" : "none";
  const info = await pyCall("obs_update_setting", "obs_weapon_mode", mode);
  if (info) OBS_INFO = info;
  pingObsPreviewFrame();
}

async function copyObsUrl(urlStr, el, ev) {
  if (ev) { ev.stopPropagation(); ev.preventDefault(); }
  let ok = false;
  try {
    const r = await pyCall("copy_to_clipboard", urlStr);
    if (r && r.ok) ok = true;
  } catch {}
  if (!ok && navigator.clipboard && navigator.clipboard.writeText) {
    try { await navigator.clipboard.writeText(urlStr); ok = true; } catch {}
  }
  if (!ok) ok = _fallbackCopyExec(urlStr);
  const t = document.getElementById("copyToast");
  if (t) {
    t.textContent = ok ? `📋 OBS-URL kopiert: ${urlStr}` : urlStr;
    t.classList.add("show");
    clearTimeout(_COPY_TOAST_TMR);
    _COPY_TOAST_TMR = setTimeout(() => t.classList.remove("show"), 1900);
  }
}

async function toggleObsServer(enable) {
  const info = await pyCall("set_obs_enabled", !!enable);
  renderObsModal(info, true);
  const d = document.getElementById("obsDotNew");
  if (d && info) d.className = "srv-dot" + (info.running ? " on" : "");
}

async function obsResetSession() {
  const info = await pyCall("obs_reset_session");
  renderObsModal(info, false);
  pingObsPreviewFrame();
  setTimeout(pingObsPreviewFrame, 250);
  const btn = document.getElementById("obsResetBtn");
  if (btn) {
    btn.textContent = "✅ Session zurückgesetzt!";
    setTimeout(() => {
      const b2 = document.getElementById("obsResetBtn");
      if (b2) b2.textContent = "↺ Session Reset (0W / 0L / ±0)";
    }, 1400);
  }
}

async function obsReclaimPort() {
  const info = await pyCall("obs_reclaim_port");
  renderObsModal(info, true);
}

async function obsAdjust(field, delta) {
  const info = await pyCall("obs_adjust_manual", field, Number(delta));
  renderObsModal(info, false);
}

async function obsUpdateSetting(key, val) {
  const info = await pyCall("obs_update_setting", key, val);
  renderObsModal(info, false);
}

async function obsChooseBgImage() {
  const info = await pyCall("obs_choose_bg_image");
  renderObsModal(info, false);
}

async function obsClearBgImage() {
  const info = await pyCall("obs_clear_bg_image");
  renderObsModal(info, false);
}

async function obsSyncEloNow() {
  const res = await pyCall("sync_elo_now");
  const st = await pyCall("get_state");
  renderState(st);
  const info = await pyCall("get_obs_info");
  renderObsModal(info, false);
  if (res && !res.ok && res.message) {
    alert(res.message);
  }
}


async function openChangelogModal() {
  const res = await pyCall("get_changelog");
  const entries = (res && res.entries) || [];
  const box = document.getElementById("changelogBody");
  if (!entries.length) {
    box.innerHTML = `<div style="color:var(--text-muted); font-size:12px;">Keine Patchnotes vorhanden.</div>`;
  } else {
    box.innerHTML = entries.map((item, idx) => `
      <div class="cl-item ${idx === 0 ? "current" : ""}">
        <div class="cl-hdr">
          <span class="cl-ver">${item.version || ""}</span>
          ${item.tag ? `<span class="cl-tag">${item.tag}</span>` : ""}
        </div>
        <ul class="cl-ul">
          ${(item.changes || []).map(ch => `<li>${ch}</li>`).join("")}
        </ul>
      </div>
    `).join("");
  }
  document.getElementById("changelogModal").classList.add("open");
}

window.addEventListener("resize", () => renderCharts());
function updateDetailSkinImage(matchId, sideKey, dataUri) {
  if (!CURRENT_DETAIL_MATCH || CURRENT_DETAIL_MATCH.id !== matchId || !dataUri) return;
  const el = document.getElementById("skinBox_" + sideKey);
  if (el) {
    el.innerHTML = `<img src="${dataUri}" alt="Skin" />`;
  }
}

function renderMyEloBadgeHtml(info) {
  if (!info || !info.rating || Number(info.rating) <= 0) {
    return `<div class="elo-badge muted">Unranked</div>`;
  }
  const tierTxt = info.tier ? ` · ${info.tier}` : "";
  const peakTxt = info.peak_rating ? `Peak: ${info.peak_rating}` : "";
  return `
    <div class="elo-badge">
      <div style="font-weight:800; color:#facc15;">🏆 ${info.rating} Elo${tierTxt}</div>
      ${peakTxt ? `<div style="font-size:10px; color:var(--text-muted); margin-top:1px;">${peakTxt} (Ranked 1v1)</div>` : ""}
    </div>
  `;
}

function renderOppEloBadgeHtml(matchId, info) {
  const safeId = String(matchId || "").replace(/'/g, "\\'");
  if (!info || info.status === "loading") {
    return `<div class="elo-badge muted">⏳ Lade Gegner-Elo (Ranked 1v1)...</div>`;
  }
  if (info.status === "found" && Number(info.rating || 0) > 0) {
    const tierTxt = info.tier ? ` · ${info.tier}` : "";
    const metaParts = [];
    if (info.peak_rating) metaParts.push(`Peak: ${info.peak_rating}`);
    if (info.region) metaParts.push(info.region);
    if (info.source) metaParts.push(info.ambiguous ? `${info.source}*` : info.source);
    return `
      <div class="elo-badge">
        <div style="display:flex; align-items:center; justify-content:center; gap:6px;">
          <span style="font-weight:800; color:#facc15;">🏆 ${info.rating} Elo${tierTxt}</span>
          <button style="padding:1px 5px; font-size:10px; border-radius:6px;" title="Gegner-Elo neu abrufen" onclick="refreshOppEloNow('${safeId}')">🔄</button> <button style="padding:1px 6px; font-size:10px; border-radius:6px; color:var(--accent);" title="Komplettes Spieler-Profil im Such-Reiter öffnen" onclick="jumpToPlayerSearch('${escJs(info.brawlhalla_id || (CURRENT_DETAIL_MATCH && CURRENT_DETAIL_MATCH.opponent) || '')}')">🔍 Profil</button>
        </div>
        <div style="font-size:10px; color:var(--text-muted); margin-top:2px;">${metaParts.join(" · ")}</div>
      </div>
    `;
  }
  const oppTargetQuery = (
    (info && info.brawlhalla_id)
    || (CURRENT_DETAIL_MATCH && CURRENT_DETAIL_MATCH.opp_meta && CURRENT_DETAIL_MATCH.opp_meta.acc_id && Number(CURRENT_DETAIL_MATCH.opp_meta.acc_id) >= 1000 ? String(CURRENT_DETAIL_MATCH.opp_meta.acc_id) : "")
    || (CURRENT_DETAIL_MATCH && CURRENT_DETAIL_MATCH.opponent)
    || ""
  );
  const isErr = Boolean(info && info.status === "error");
  const statusLabel = isErr ? escHtml(info.message || "API nicht erreichbar") : "Unranked";
  const lblCol = isErr ? "#fbbf24" : "var(--text-muted)";
  const profileBtn = oppTargetQuery
    ? `<button style="padding:1px 6px; font-size:10px; border-radius:6px; color:var(--accent);" title="Komplettes Spieler-Profil (Level, Spiele, Legenden & H2H) im Such-Reiter öffnen" onclick="jumpToPlayerSearch('${escJs(oppTargetQuery)}')">🔍 Profil</button>`
    : "";
  return `
    <div class="elo-badge muted" style="display:flex; align-items:center; justify-content:center; gap:6px; flex-wrap:wrap;">
      <span style="font-weight:700; color:${lblCol};">${statusLabel}</span>
      <button style="padding:1px 5px; font-size:10px; border-radius:6px;" title="Gegner-Elo frisch prüfen" onclick="refreshOppEloNow('${safeId}')">🔄</button>
      ${profileBtn}
    </div>
  `;
}

function updateDetailOpponentElo(matchId, info) {
  if (!CURRENT_DETAIL_MATCH || CURRENT_DETAIL_MATCH.id !== matchId) return;
  CURRENT_DETAIL_MATCH.opp_elo_info = info;
  const el = document.getElementById("oppEloBadge");
  if (el) {
    el.innerHTML = renderOppEloBadgeHtml(matchId, info);
  }
}

async function refreshOppEloNow(matchId) {
  const el = document.getElementById("oppEloBadge");
  if (el) el.innerHTML = renderOppEloBadgeHtml(matchId, { status: "loading" });
  const res = await pyCall("refresh_opponent_elo", matchId);
  if (res) updateDetailOpponentElo(matchId, res);
}

let APP_INITIALIZED = false;
let BOOT_IN_FLIGHT = false;
let BOOT_ATTEMPTS = 0;

async function bootstrapApp() {
  if (APP_INITIALIZED || BOOT_IN_FLIGHT) return;
  if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.get_state) {
    if (BOOT_ATTEMPTS < 40) {
      BOOT_ATTEMPTS += 1;
      setTimeout(bootstrapApp, 150);
    }
    return;
  }
  BOOT_IN_FLIGHT = true;
  try {
    const st = await pyCall("get_state");
    if (st) {
      APP_INITIALIZED = true;
      renderState(st);
    } else if (BOOT_ATTEMPTS < 40) {
      BOOT_ATTEMPTS += 1;
      setTimeout(bootstrapApp, 150);
    }
  } catch (err) {
    if (BOOT_ATTEMPTS < 40) {
      BOOT_ATTEMPTS += 1;
      setTimeout(bootstrapApp, 200);
    }
  } finally {
    BOOT_IN_FLIGHT = false;
  }
}

// ================= ALTE MATCHES ÜBERNEHMEN (v0.85) =================
let HIST_SEL = "";
let HIST_POLL = null;
let HIST_OFFER_KEY = "";      // für welche Profil-Liste schon gefragt wurde
let HIST_INFLIGHT = false;

function _otherModalOpen() {
  return ["firstRunSetupModal", "profileModal", "rankedSetupModal", "changelogModal"].some(id => {
    const el = document.getElementById(id);
    return el && el.classList.contains("open");
  });
}
async function maybeOfferHistoryImport() {
  const profs = ((STATE && STATE.profiles) || []).map(p => (typeof p === "string" ? p : (p && p.name) || "")).filter(Boolean);
  if (!profs.length) return;                         // erst nach dem Anlegen des Profils fragen
  const key = profs.slice().sort().join("|");
  if (key === HIST_OFFER_KEY || HIST_INFLIGHT) return;
  if (_otherModalOpen()) { setTimeout(maybeOfferHistoryImport, 1500); return; }
  const modal = document.getElementById("historyImportModal");
  if (modal && modal.classList.contains("open")) return;
  HIST_INFLIGHT = true;
  try {
    const info = await pyCall("get_history_import_info");
    if (!info) return;                               // Backend noch nicht bereit -> beim nächsten Durchlauf erneut
    HIST_OFFER_KEY = key;
    if ((info.pending || info.running) && !_otherModalOpen()) renderHistoryImport(info);
  } finally {
    HIST_INFLIGHT = false;
  }
}
async function openHistoryImport(manual) {
  const body = document.getElementById("historyImportBody");
  if (body) body.innerHTML = `<div style="padding:18px; color:var(--text-muted); font-size:12.5px;">⏳ Suche Replays...</div>`;
  document.getElementById("historyImportModal").classList.add("open");
  const info = await pyCall("get_history_import_info");
  renderHistoryImport(info, manual);
}
function renderHistoryImport(info, manual) {
  const modal = document.getElementById("historyImportModal");
  const body = document.getElementById("historyImportBody");
  if (!modal || !body || !info) return;
  modal.classList.add("open");
  if (info.running) { renderHistoryProgress(info.progress || {}); startHistoryPoll(); return; }
  const restNote = (info.ignored_count || info.unidentified_count)
    ? `<div class="hist-note">Nicht mitgezählt: ${info.ignored_count ? `${info.ignored_count} Replays ohne 1v1 (z. B. 2v2, Brawlball, Zuschauen)` : ""}${info.ignored_count && info.unidentified_count ? " und " : ""}${info.unidentified_count ? `${info.unidentified_count} Replays ohne dich` : ""}.</div>`
    : "";
  if (!info.total && info.profile_ready) {
    body.innerHTML = `<div class="hist-text">Alle 1v1-Matches aus deinem Ordner sind bereits im Tracker. 👍</div>${restNote}
      <div class="hist-actions"><button onclick="closeHistoryImport(true)">Schließen</button></div>`;
    return;
  }
  const opts = (info.options || []).filter(o => o.count > 0);
  if (!HIST_SEL || !opts.some(o => o.key === HIST_SEL)) HIST_SEL = (opts.find(o => o.key === "30d") || opts[0] || {}).key || "";
  const warn = info.profile_ready ? "" : `<div class="hist-warn"><div>⚠️ In deinen neuesten Replays wurde kein Spieler deiner Profile gefunden.</div><div>Prüfe, ob dein Profil genau deinen Ingame-Namen hat, oder trage im Profil deine Brawlhalla-ID ein – dann erkennt der Tracker dich auch bei anderer Schreibweise.</div></div>`;
  body.innerHTML = `
    <div class="hist-text">${manual ? "" : "Willkommen! "}${info.total
      ? `Im Replay-Ordner liegen <b>${info.total}</b> 1v1-Matches von Patch ${escHtml(info.newest_patch || "?")}, die noch nicht im Tracker sind. Welche sollen übernommen werden?`
      : `Im Replay-Ordner liegen 1v1-Replays, in denen der Tracker dich noch nicht erkennt.`}</div>
    <div class="hist-opts">
      ${opts.map(o => `<button class="hist-opt ${o.key === HIST_SEL ? "active" : ""}" onclick="HIST_SEL='${o.key}'; document.querySelectorAll('.hist-opt').forEach(b=>b.classList.remove('active')); this.classList.add('active');">
        <span>${escHtml(o.label)}</span><b>${o.count}</b></button>`).join("")}
    </div>
    ${warn}
    ${restNote}
    <div class="hist-note">Replays älterer Spielversionen werden übersprungen, weil sie nicht zuverlässig gelesen werden können. Bereits gespeicherte Matches werden nicht doppelt übernommen.</div>
    <div class="hist-actions">
      ${manual ? `<button onclick="closeHistoryImport(false)">Abbrechen</button>`
               : `<button onclick="closeHistoryImport(true)" title="Nicht mehr automatisch fragen – geht später über das Replay-Fenster">Nein, danke</button>
                  <button onclick="closeHistoryImport(false)" title="Beim nächsten Start erneut fragen">Später</button>`}
      <button class="hist-go" ${info.profile_ready && info.total ? "" : "disabled"} onclick="runHistoryImport()">📥 Importieren</button>
    </div>`;
}
async function runHistoryImport() {
  if (!HIST_SEL) return;
  const res = await pyCall("start_history_import", HIST_SEL);
  if (!res || !res.ok) {
    document.getElementById("historyImportBody").insertAdjacentHTML("beforeend", `<div class="hist-warn">${escHtml((res && res.message) || "Import konnte nicht gestartet werden.")}</div>`);
    return;
  }
  renderHistoryProgress({ running: true, total: res.total, done: 0, imported: 0, skipped: 0, unidentified: 0, errors: 0 });
  startHistoryPoll();
}
function startHistoryPoll() {
  clearInterval(HIST_POLL);
  HIST_POLL = setInterval(async () => {
    const p = await pyCall("get_history_import_progress");
    if (!p) return;
    renderHistoryProgress(p);
    if (!p.running) {
      clearInterval(HIST_POLL);
      const st = await pyCall("get_state");
      if (st) renderState(st);
    }
  }, 500);
}
function renderHistoryProgress(p) {
  const body = document.getElementById("historyImportBody");
  if (!body) return;
  const pct = p.total ? Math.round((p.done || 0) / p.total * 100) : 0;
  const notMe = p.unidentified ? ` · ${p.unidentified} ohne dich` : "";
  const extra = (p.skipped || 0) + (p.errors || 0);
  body.innerHTML = `
    <div class="hist-text">${p.running ? "⏳ Übernehme deine alten Matches..." : "✅ Fertig!"}</div>
    <div class="hist-bar"><span style="width:${pct}%"></span></div>
    <div class="hist-stats"><span>${p.done || 0} / ${p.total || 0}</span><span><b style="color:#4ade80;">${p.imported || 0}</b> übernommen${notMe}${extra ? ` · ${extra} übersprungen` : ""}</span></div>
    ${p.running ? "" : `<div class="hist-note">${p.unidentified ? "„Ohne dich“ sind Replays, in denen keiner deiner Profil-Namen vorkommt (z. B. von einem anderen Account). " : ""}Du findest die Matches jetzt in deiner Historie und den Statistiken.</div>
      <div class="hist-actions"><button class="hist-go" onclick="closeHistoryImport(false)">Schließen</button></div>`}`;
}
async function closeHistoryImport(dismiss) {
  const p = await pyCall("get_history_import_progress");
  if (p && p.running) return; // während des Imports offen lassen
  if (dismiss) await pyCall("dismiss_history_import");
  closeModal("historyImportModal");
}

window.addEventListener("pywebviewready", bootstrapApp);
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bootstrapApp);
} else {
  setTimeout(bootstrapApp, 50);
}