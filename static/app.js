/* ============================================================
   Namoz — backend integration layer (loaded after the main app)
   - Auth (register/login) and profile
   - Server-side prayer times, qibla, Ramadan calendar
   - Content sync from the content API (DB overrides inline seed)
   - Tracker + tasbih sync for logged-in users
   - Nearby mosques and live gold price
   The app still works fully offline using the inline data.
   ============================================================ */
(function () {
  "use strict";

  const AUTH_KEY = "namoz-auth";
  const API_BASE = "";
  const $ = (sel, root = document) => root.querySelector(sel);

  const NEXT_PRAYER_LABELS = {
    uz: { fajr: "Bomdod", dhuhr: "Peshin", asr: "Asr", maghrib: "Shom", isha: "Xufton" },
    ru: { fajr: "Фаджр", dhuhr: "Зухр", asr: "Аср", maghrib: "Магриб", isha: "Иша" },
    en: { fajr: "Fajr", dhuhr: "Dhuhr", asr: "Asr", maghrib: "Maghrib", isha: "Isha" },
  };

  const state = {
    token: null,
    user: null,
    online: false,
    contentLoaded: false,
    modal: null,
  };

  /* ---------------------------------------------------------- helpers */
  function loadAuth() {
    try {
      const raw = localStorage.getItem(AUTH_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (parsed && parsed.token) {
        state.token = parsed.token;
        state.user = parsed.user || null;
      }
    } catch (e) {
      /* ignore */
    }
  }

  function saveAuth() {
    try {
      if (state.token) {
        localStorage.setItem(
          AUTH_KEY,
          JSON.stringify({ token: state.token, user: state.user })
        );
      } else {
        localStorage.removeItem(AUTH_KEY);
      }
    } catch (e) {
      /* ignore */
    }
  }

  async function apiFetch(path, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    if (options.body && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    if (state.token) headers["Authorization"] = "Bearer " + state.token;
    const response = await fetch(API_BASE + path, Object.assign({}, options, { headers }));
    let data = null;
    const text = await response.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch (e) {
        data = text;
      }
    }
    if (!response.ok) {
      const detail =
        data && typeof data === "object" && data.detail
          ? typeof data.detail === "string"
            ? data.detail
            : JSON.stringify(data.detail)
          : "So'rov muvaffaqiyatsiz (" + response.status + ")";
      const error = new Error(detail);
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function toast(message) {
    let el = $("#apiToast");
    if (!el) {
      el = document.createElement("div");
      el.id = "apiToast";
      el.className = "api-toast";
      document.body.appendChild(el);
    }
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => el.classList.remove("show"), 2600);
  }

  function todayISO() {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    return now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" + pad(now.getDate());
  }

  function localTrackerKey() {
    return "namoz-tracker-" + new Date().toDateString();
  }

  function readLocalTracker() {
    try {
      return JSON.parse(localStorage.getItem(localTrackerKey())) || {};
    } catch (e) {
      return {};
    }
  }

  function writeLocalTracker(data) {
    try {
      localStorage.setItem(localTrackerKey(), JSON.stringify(data));
    } catch (e) {
      /* ignore */
    }
  }

  function currentLangSafe() {
    try {
      return typeof currentLang === "string" ? currentLang : "uz";
    } catch (e) {
      return "uz";
    }
  }

  /* ---------------------------------------------------------- header UI */
  function buildHeader() {
    const actions = $(".app-header-actions");
    if (!actions) return;

    const badge = document.createElement("span");
    badge.id = "apiStatusBadge";
    badge.className = "api-badge offline";
    badge.title = "Server bilan aloqa";
    badge.textContent = "offline";
    actions.insertBefore(badge, actions.firstChild);

    const btn = document.createElement("button");
    btn.id = "apiUserBtn";
    btn.type = "button";
    btn.className = "api-user-btn";
    btn.addEventListener("click", () => {
      if (state.user) openProfile();
      else openAuth("login");
    });
    actions.insertBefore(btn, actions.firstChild.nextSibling);
    updateUserButton();
  }

  function updateUserButton() {
    const btn = $("#apiUserBtn");
    if (!btn) return;
    if (state.user) {
      const name = state.user.name || state.user.email || "Profil";
      btn.textContent = "👤 " + name;
      btn.title = state.user.email || "Profil";
    } else {
      btn.textContent = "Войти";
      btn.title = "Войти или зарегистрироваться";
    }
  }

  function setOnline(online) {
    state.online = online;
    const badge = $("#apiStatusBadge");
    if (!badge) return;
    badge.className = "api-badge " + (online ? "online" : "offline");
    badge.textContent = online ? "server" : "offline";
    badge.title = online
      ? "Сервер подключён — данные синхронизируются"
        : "Сервер недоступен — приложение работает локально";
  }

  async function checkHealth() {
    try {
      const data = await apiFetch("/api/health");
      setOnline(data && data.status === "ok");
    } catch (e) {
      setOnline(false);
    }
  }

  /* ---------------------------------------------------------- modal */
  function closeModal() {
    if (state.modal) {
      state.modal.remove();
      state.modal = null;
    }
  }

  function modalShell(title, subtitle) {
    closeModal();
    const overlay = document.createElement("div");
    overlay.className = "api-modal-overlay";
    overlay.addEventListener("click", (event) => {
      if (event.target === overlay) closeModal();
    });
    const box = document.createElement("div");
    box.className = "api-modal";
    box.innerHTML =
      '<h2></h2><p class="api-sub"></p><p class="api-error"></p><div class="api-body"></div>';
    box.querySelector("h2").textContent = title;
    box.querySelector(".api-sub").textContent = subtitle || "";
    overlay.appendChild(box);
    document.body.appendChild(overlay);
    state.modal = overlay;
    return box;
  }

  function setError(box, message) {
    const el = box.querySelector(".api-error");
    if (el) el.textContent = message || "";
  }

  function openAuth(mode) {
    const box = modalShell(
      mode === "register" ? "Регистрация" : "Вход",
      "Данные отслеживания и тасбиха синхронизируются на всех ваших устройствах."
    );
    const body = box.querySelector(".api-body");
    body.innerHTML = `
      <form class="api-form" novalidate>
        ${mode === "register" ? '<label>Ism</label><input name="name" autocomplete="name" maxlength="120" placeholder="Ismingiz">' : ""}
        <label>Email</label>
        <input name="email" type="email" autocomplete="email" required placeholder="siz@example.com">
        <label>Parol</label>
        <input name="password" type="password" autocomplete="${mode === "register" ? "new-password" : "current-password"}" required minlength="6" placeholder="Kamida 6 belgi">
        <button class="api-primary" type="submit">${mode === "register" ? "Зарегистрироваться" : "Войти"}</button>
      </form>
      <div class="api-switch">
        ${mode === "register" ? "Уже есть аккаунт?" : "Нет аккаунта?"}
        <button type="button" data-switch="${mode === "register" ? "login" : "register"}">
          ${mode === "register" ? "Войти" : "Регистрация"}
        </button>
      </div>
      <p class="api-hint">Parol serverda PBKDF2 bilan xavfsiz saqlanadi.</p>`;

    body.querySelector("[data-switch]").addEventListener("click", (event) => {
      openAuth(event.currentTarget.dataset.switch);
    });

    const form = body.querySelector("form");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      setError(box, "");
      const submit = form.querySelector("button[type=submit]");
      const fields = new FormData(form);
      const payload = {
        email: String(fields.get("email") || "").trim(),
        password: String(fields.get("password") || ""),
      };
      if (mode === "register") payload.name = String(fields.get("name") || "").trim();
      if (!payload.email || !payload.password) {
        setError(box, "Email va parolni kiriting.");
        return;
      }
      submit.disabled = true;
      try {
        const data = await apiFetch(
          mode === "register" ? "/api/auth/register" : "/api/auth/login",
          { method: "POST", body: JSON.stringify(payload) }
        );
        state.token = data.access_token;
        state.user = data.user;
        saveAuth();
        updateUserButton();
        closeModal();
        toast(mode === "register" ? "Аккаунт создан. Добро пожаловать!" : "Добро пожаловать!");
        await afterLogin();
      } catch (error) {
        setError(box, error.message);
      } finally {
        submit.disabled = false;
      }
    });
  }

  async function openProfile() {
    const box = modalShell(
      state.user.name || "Profil",
      state.user.email + (state.user.is_admin ? " · administrator" : "")
    );
    const body = box.querySelector(".api-body");
    body.innerHTML = `
      <div class="api-stats" id="apiProfileStats">
        <div class="api-stat"><b>—</b><span>30 kun</span></div>
        <div class="api-stat"><b>—</b><span>Bajarilgan</span></div>
        <div class="api-stat"><b>—</b><span>Streak</span></div>
      </div>
      <div class="api-row" style="margin-bottom:10px">
        <button class="api-ghost" type="button" id="apiSyncTracker">Kuzatuvni sinxronlash</button>
        <button class="api-ghost" type="button" id="apiCloseProfile">Yopish</button>
      </div>
      ${state.user.is_admin ? '<a class="api-primary" style="display:block;text-align:center;text-decoration:none;margin-bottom:10px" href="/admin">Admin panel</a>' : ""}
      <button class="api-ghost" type="button" id="apiLogout" style="width:100%">Выйти</button>
      <p class="api-hint">Kuzatuv bugungi namozlarni, tasbeh esa zikrlar sonini serverga saqlaydi.</p>`;

    body.querySelector("#apiCloseProfile").addEventListener("click", closeModal);
    body.querySelector("#apiLogout").addEventListener("click", () => {
      state.token = null;
      state.user = null;
      saveAuth();
      updateUserButton();
      closeModal();
      toast("Вы вышли из аккаунта.");
    });
    body.querySelector("#apiSyncTracker").addEventListener("click", async () => {
      await Promise.allSettled([pullTracker(), pullTasbeh()]);
      toast("Serverdan ma'lumotlar olindi.");
      await loadProfileStats();
    });

    await loadProfileStats();
  }

  async function loadProfileStats() {
    const wrap = $("#apiProfileStats");
    if (!wrap || !state.token) return;
    try {
      const stats = await apiFetch("/api/tracker/stats?days=30");
      const cells = wrap.querySelectorAll(".api-stat b");
      if (cells.length === 3) {
        cells[0].textContent = stats.completion_rate + "%";
        cells[1].textContent = stats.completed_prayers + "/" + stats.total_prayers;
        cells[2].textContent = stats.current_streak + " kun";
      }
    } catch (e) {
      /* ignore */
    }
  }

  /* ---------------------------------------------------------- tracker sync */
  async function pullTracker() {
    if (!state.token) return;
    const data = await apiFetch("/api/tracker?date=" + todayISO());
    const local = readLocalTracker();
    ["fajr", "dhuhr", "asr", "maghrib", "isha"].forEach((key) => {
      if (typeof data[key] === "boolean") local[key] = data[key];
    });
    writeLocalTracker(local);
    if (typeof renderTracker === "function") renderTracker();
  }

  async function pushTracker() {
    if (!state.token) return;
    const data = readLocalTracker();
    await apiFetch("/api/tracker/" + todayISO(), {
      method: "PUT",
      body: JSON.stringify({
        fajr: !!data.fajr,
        dhuhr: !!data.dhuhr,
        asr: !!data.asr,
        maghrib: !!data.maghrib,
        isha: !!data.isha,
      }),
    });
  }

  function installTrackerSync() {
    document.addEventListener("change", (event) => {
      const target = event.target;
      if (!target || !target.matches) return;
      if (!target.matches("#trackerCard input[type=checkbox][data-p]")) return;
      pushTracker().catch((error) => {
        if (error.status === 401) toast("Войдите в аккаунт, чтобы сохранить прогресс на сервере.");
      });
    });
  }

  /* ---------------------------------------------------------- tasbih sync */
  async function pullTasbeh() {
    if (!state.token) return;
    const data = await apiFetch("/api/tasbeh?date=" + todayISO());
    if (typeof data.count === "number") {
      try {
        tasbehCount = data.count;
        tasbehTarget = data.target || 33;
      } catch (e) {
        return;
      }
      const countEl = $("#tasbehCount");
      if (countEl) countEl.textContent = String(tasbehCount);
      if (typeof updateTasbehGoalLabel === "function") updateTasbehGoalLabel();
    }
  }

  async function pushTasbeh() {
    if (!state.token) return;
    let count = 0;
    let target = 33;
    try {
      count = typeof tasbehCount === "number" ? tasbehCount : 0;
      target = typeof tasbehTarget === "number" ? tasbehTarget : 33;
    } catch (e) {
      return;
    }
    await apiFetch("/api/tasbeh?date=" + todayISO(), {
      method: "PUT",
      body: JSON.stringify({ count, target }),
    });
  }

  function installTasbehSync() {
    document.addEventListener("click", (event) => {
      const target = event.target;
      if (!target || !target.closest) return;
      const hit =
        target.closest("#tasbehBtn") ||
        target.closest("#tasbehReset") ||
        target.closest(".chip-btn[data-target]");
      if (!hit) return;
      setTimeout(() => {
        pushTasbeh().catch(() => {});
      }, 30);
    });
  }

  async function afterLogin() {
    await Promise.allSettled([pullTracker(), pullTasbeh()]);
  }

  /* ---------------------------------------------------------- content sync */
  const KIND_TO_GLOBAL = {
    prayer: "prayers",
    wudu_step: "wuduStepsData",
    prayer_step: "prayerStepsData",
    gusl: "guslData",
    qazo: "qazoData",
    break_bad: "breakBadData",
    break_ok: "breakOkData",
    lugat: "lugatData",
    farz_group: "farzGroups",
    asma: "asmaData",
    surah: "surahData",
    dua: "duas",
    faq: "faqData",
  };

  function globalArray(name) {
    switch (name) {
      case "prayers": return typeof prayers !== "undefined" ? prayers : null;
      case "wuduStepsData": return typeof wuduStepsData !== "undefined" ? wuduStepsData : null;
      case "prayerStepsData": return typeof prayerStepsData !== "undefined" ? prayerStepsData : null;
      case "guslData": return typeof guslData !== "undefined" ? guslData : null;
      case "qazoData": return typeof qazoData !== "undefined" ? qazoData : null;
      case "breakBadData": return typeof breakBadData !== "undefined" ? breakBadData : null;
      case "breakOkData": return typeof breakOkData !== "undefined" ? breakOkData : null;
      case "lugatData": return typeof lugatData !== "undefined" ? lugatData : null;
      case "farzGroups": return typeof farzGroups !== "undefined" ? farzGroups : null;
      case "asmaData": return typeof asmaData !== "undefined" ? asmaData : null;
      case "surahData": return typeof surahData !== "undefined" ? surahData : null;
      case "duas": return typeof duas !== "undefined" ? duas : null;
      case "faqData": return typeof faqData !== "undefined" ? faqData : null;
      default: return null;
    }
  }

  function replaceGlobalArray(name, items) {
    if (!Array.isArray(items) || items.length === 0) return false;
    try {
      const current = globalArray(name);
      if (!Array.isArray(current)) return false;
      current.splice(0, current.length, ...items);
      return true;
    } catch (e) {
      document.documentElement.dataset.contentError = name + ": " + e.message;
      return false;
    }
  }

  async function syncContent() {
    if (state.contentLoaded) return;
    try {
      const data = await apiFetch("/api/content");
      const grouped = (data && data.content) || {};
      let changed = 0;
      Object.keys(KIND_TO_GLOBAL).forEach((kind) => {
        if (replaceGlobalArray(KIND_TO_GLOBAL[kind], grouped[kind])) changed += 1;
      });
      document.documentElement.dataset.contentKinds = Object.keys(grouped).join(",");
      document.documentElement.dataset.contentChanged = String(changed);
      state.contentLoaded = true;
      if (changed > 0) {
        if (typeof renderAllDynamic === "function") renderAllDynamic();
        if (typeof applyStaticTranslations === "function") applyStaticTranslations();
      }
    } catch (e) {
      document.documentElement.dataset.contentError = String(e && e.message);
      /* offline — inline content stays */
    }
  }

  /* ---------------------------------------------------------- prayer times */
  function readTimesContext() {
    try {
      if (typeof userLat !== "number" || typeof userLng !== "number") return null;
      return {
        lat: userLat,
        lng: userLng,
        tz: typeof getTz === "function" ? getTz() : -(new Date().getTimezoneOffset()) / 60,
        method: typeof getMethod === "function" ? getMethod() : "MWL",
        asr: typeof getAsrFactor === "function" ? getAsrFactor() : 2,
      };
    } catch (e) {
      return null;
    }
  }

  async function syncServerTimes() {
    const ctx = readTimesContext();
    if (!ctx) return;
    try {
      const params = new URLSearchParams({
        latitude: String(ctx.lat),
        longitude: String(ctx.lng),
        tz: String(ctx.tz),
        method: String(ctx.method),
        asr: String(ctx.asr),
      });
      const data = await apiFetch("/api/prayer-times?" + params.toString());
      if (!data || !data.times) return;
      lastTimes = {
        fajr: data.times.fajr,
        sunrise: data.times.sunrise,
        dhuhr: data.times.dhuhr,
        asr: data.times.asr,
        maghrib: data.times.maghrib,
        isha: data.times.isha,
        highLatitudeUsed: !!data.high_latitude,
      };
      if (typeof renderTimesGrid === "function") renderTimesGrid();
      const status = $("#locStatus");
      if (status) {
        const base = status.textContent.replace(/ · server.*$/, "");
        const lang = currentLangSafe();
        const labels = NEXT_PRAYER_LABELS[lang] || NEXT_PRAYER_LABELS.uz;
        const next = data.next_prayer
          ? " · " + (lang === "ru" ? "следующий" : lang === "en" ? "next" : "keyingi") +
            ": " + (labels[data.next_prayer] || data.next_prayer)
          : "";
        status.textContent = base + " · server ✓" + next;
      }
    } catch (e) {
      /* fall back to local calculation */
    }
  }

  function installPrayerTimesSync() {
    if (typeof window.recalcTimes === "function") {
      const original = window.recalcTimes;
      window.recalcTimes = function () {
        const result = original.apply(this, arguments);
        syncServerTimes();
        return result;
      };
    }
  }

  /* ---------------------------------------------------------- qibla */
  function installQibla() {
    const btn = $("#qiblaBtn");
    if (!btn || !navigator.geolocation) return;
    btn.addEventListener("click", () => {
      navigator.geolocation.getCurrentPosition(async (pos) => {
        try {
          const data = await apiFetch(
            "/api/qibla?latitude=" +
              pos.coords.latitude +
              "&longitude=" +
              pos.coords.longitude
          );
          const status = $("#qiblaStatus");
          if (status && data) {
            status.textContent =
              (status.textContent || "") + " · Ka'ba: " + data.distance_km.toLocaleString() + " km";
          }
        } catch (e) {
          /* ignore */
        }
      });
    });
  }

  /* ---------------------------------------------------------- Ramadan */
  function installRamadan() {
    const btn = $("#ramazonBtn");
    if (!btn) return;
    btn.addEventListener("click", () => {
      const ctx = readTimesContext();
      if (!ctx) return;
      const params = new URLSearchParams({
        latitude: String(ctx.lat),
        longitude: String(ctx.lng),
        tz: String(ctx.tz),
        method: String(ctx.method),
        asr: String(ctx.asr),
      });
      apiFetch("/api/ramadan?" + params.toString())
        .then((data) => {
          if (!data || !data.days || !data.days.length) return;
          const lang = currentLangSafe();
          const months = {
            uz: ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"],
            ru: ["Января", "Февраля", "Марта", "Апреля", "Мая", "Июня", "Июля", "Августа", "Сентября", "Октября", "Ноября", "Декабря"],
            en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
          };
          const monthNames = months[lang] || months.uz;
          const rows = data.days
            .map((day) => {
              const parts = day.gregorian_date.split("-").map(Number);
              return (
                "<tr><td>" +
                day.day +
                "</td><td>" +
                parts[2] +
                " " +
                monthNames[parts[1] - 1] +
                "</td><td>" +
                day.sahar +
                "</td><td>" +
                day.iftar +
                "</td></tr>"
              );
            })
            .join("");
          const tbody = $("#ramazonTbody");
          if (tbody) tbody.innerHTML = rows;
          const wrap = $("#ramazonTableWrap");
          if (wrap) wrap.style.display = "block";
          const status = $("#ramazonStatus");
          if (status) status.textContent += " · server ✓";
        })
        .catch(() => {});
    });
  }

  /* ---------------------------------------------------------- mosques */
  function installMosques() {
    const btn = $("#mosqueBtn");
    const status = $("#mosqueStatus");
    if (!btn || !status || !navigator.geolocation) return;

    let list = $("#apiMosqueList");
    if (!list) {
      list = document.createElement("ul");
      list.id = "apiMosqueList";
      list.className = "api-mosque-list";
      status.insertAdjacentElement("afterend", list);
    }

    btn.addEventListener("click", () => {
      navigator.geolocation.getCurrentPosition(async (pos) => {
        try {
          const data = await apiFetch(
            "/api/mosques?latitude=" +
              pos.coords.latitude +
              "&longitude=" +
              pos.coords.longitude +
              "&radius_km=3&limit=8"
          );
          list.innerHTML = "";
          if (!data || !data.mosques || !data.mosques.length) return;
          data.mosques.forEach((mosque) => {
            const li = document.createElement("li");
            const name = document.createElement("span");
            name.textContent = mosque.name;
            const link = document.createElement("a");
            link.href = "https://www.google.com/maps/search/?api=1&query=" + mosque.latitude + "," + mosque.longitude;
            link.target = "_blank";
            link.rel = "noopener";
            link.textContent = mosque.distance_km.toLocaleString() + " km ↗";
            li.appendChild(name);
            li.appendChild(link);
            list.appendChild(li);
          });
        } catch (e) {
          /* keep Google Maps fallback from the main app */
        }
      });
    });
  }

  /* ---------------------------------------------------------- gold price */
  async function fillGoldPrice() {
    const input = $("#goldPrice");
    if (!input) return;
    try {
      const data = await apiFetch("/api/gold-price");
      if (!data || !(data.price_per_gram_uzs > 0)) return;
      if (!input.value) {
        input.value = String(Math.round(data.price_per_gram_uzs));
        input.dispatchEvent(new Event("input", { bubbles: true }));
      }
      let hint = $("#apiGoldHint");
      if (!hint) {
        hint = document.createElement("p");
        hint.id = "apiGoldHint";
        hint.className = "api-hint";
        hint.style.margin = "-4px 0 12px";
        input.insertAdjacentElement("afterend", hint);
      }
      const when = data.updated_at ? new Date(data.updated_at).toLocaleString() : "";
      hint.textContent =
        "Serverdan: 1 g oltin = " +
        Math.round(data.price_per_gram_uzs).toLocaleString() +
        " so'm" +
        (when ? " (" + when + ")" : "") +
        (data.source ? " · " + data.source : "");
    } catch (e) {
      /* offline */
    }
  }

  /* ---------------------------------------------------------- boot */
  async function boot() {
    loadAuth();
    buildHeader();
    installTrackerSync();
    installTasbehSync();
    installPrayerTimesSync();
    installQibla();
    installRamadan();
    installMosques();

    await checkHealth();
    if (!state.online) return;

    await syncContent();
    fillGoldPrice();

    if (state.token) {
      try {
        const me = await apiFetch("/api/auth/me");
        state.user = me;
        saveAuth();
        updateUserButton();
        await afterLogin();
      } catch (error) {
        if (error.status === 401) {
          state.token = null;
          state.user = null;
          saveAuth();
          updateUserButton();
        }
      }
    }

    setInterval(checkHealth, 60000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
