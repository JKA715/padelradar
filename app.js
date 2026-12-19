(() => {
  "use strict";
  const PREFS_KEY = "padelradar_prefs_v1";
  const SAVED_KEY = "padelradar_saved_v1";
  const PAGE_SIZE = 60;
  const CATEGORIES = ["Alla", "Turnering", "Americano", "Mexicano", "Vinnarbana", "Liga", "Öppet spel", "Träning / Event"];
  const DATE_FILTERS = [
    { id: "all", label: "Alla datum" },
    { id: "today", label: "Idag" },
    { id: "tomorrow", label: "Imorgon" },
    { id: "weekend", label: "I helgen" },
    { id: "7d", label: "7 dagar" },
    { id: "30d", label: "30 dagar" },
  ];
  const SOURCES = ["Alla", "MATCHi", "RankedIn", "Playtomic", "Court22"];

  let allEvents = [];
  let updatedAt = null;
  let filteredEvents = [];
  let renderLimit = PAGE_SIZE;

  const state = {
    search: "", category: "Alla", dateFilter: "all", source: "Alla", savedOnly: false,
    regions: [], cities: [], gpsActive: false, userLat: null, userLng: null, radiusKm: 50, sortBy: "date"
  };
  let savedIds = new Set();

  const el = {
    statusSubtitle: document.getElementById("statusSubtitle"),
    refreshBtn: document.getElementById("refreshBtn"),
    nearMeBtn: document.getElementById("nearMeBtn"),
    nearMeLabel: document.getElementById("nearMeLabel"),
    areaPickerBtn: document.getElementById("areaPickerBtn"),
    areaPickerLabel: document.getElementById("areaPickerLabel"),
    resetAreaBtn: document.getElementById("resetAreaBtn"),
    gpsControls: document.getElementById("gpsControls"),
    radiusPills: document.getElementById("radiusPills"),
    geoFeedback: document.getElementById("geoFeedback"),
    searchInput: document.getElementById("searchInput"),
    clearSearchBtn: document.getElementById("clearSearchBtn"),
    categoryChips: document.getElementById("categoryChips"),
    dateChips: document.getElementById("dateChips"),
    sourceChips: document.getElementById("sourceChips"),
    resultsCount: document.getElementById("resultsCount"),
    clearAllFiltersBtn: document.getElementById("clearAllFiltersBtn"),
    eventsFeed: document.getElementById("eventsFeed"),
    loadMoreWrap: document.getElementById("loadMoreWrap"),
    loadMoreBtn: document.getElementById("loadMoreBtn"),
    areaModal: document.getElementById("areaModal"),
    closeAreaModalBtn: document.getElementById("closeAreaModalBtn"),
    areaSearchInput: document.getElementById("areaSearchInput"),
    clearAreasModalBtn: document.getElementById("clearAreasModalBtn"),
    regionGrid: document.getElementById("regionGrid"),
    cityGrid: document.getElementById("cityGrid"),
    applyAreasBtn: document.getElementById("applyAreasBtn"),
  };

  function loadPrefs() {
    try {
      const p = JSON.parse(localStorage.getItem(PREFS_KEY) || "null");
      if (p) {
        if (Array.isArray(p.regions)) state.regions = p.regions;
        if (Array.isArray(p.cities)) state.cities = p.cities;
        if (typeof p.radiusKm === "number") state.radiusKm = p.radiusKm;
        if (p.sortBy === "date" || p.sortBy === "distance") state.sortBy = p.sortBy;
      }
    } catch (_) {}
    try {
      const arr = JSON.parse(localStorage.getItem(SAVED_KEY) || "null");
      if (Array.isArray(arr)) savedIds = new Set(arr);
    } catch (_) {}
  }
  function savePrefs() {
    try { localStorage.setItem(PREFS_KEY, JSON.stringify({ regions: state.regions, cities: state.cities, radiusKm: state.radiusKm, sortBy: state.sortBy })); } catch (_) {}
  }
  function saveBookmarks() {
    try { localStorage.setItem(SAVED_KEY, JSON.stringify([...savedIds])); } catch (_) {}
  }
  function haversineKm(lat1, lng1, lat2, lng2) {
    const R = 6371, toRad = (d) => (d * Math.PI) / 180;
    const dLat = toRad(lat2 - lat1), dLng = toRad(lng2 - lng1);
    const a = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
    return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }
  function formatKm(km) { return km < 10 ? km.toFixed(1).replace(".", ",") + " km" : Math.round(km) + " km"; }
  function esc(str) { return String(str ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function swedishDateKey(d) {
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }
  function formatDayHeader(dateKey) {
    const now = new Date(), todayKey = swedishDateKey(now);
    const tom = new Date(now); tom.setDate(now.getDate() + 1);
    const tomorrowKey = swedishDateKey(tom);
    const parts = dateKey.split("-").map(Number);
    const dt = new Date(parts[0], parts[1] - 1, parts[2]);
    const label = dt.toLocaleDateString("sv-SE", { weekday: "long", day: "numeric", month: "short" });
    if (dateKey === todayKey) return "Idag – " + label;
    if (dateKey === tomorrowKey) return "Imorgon – " + label;
    return label;
  }
  function formatTimeRange(startIso, endIso) {
    const s = new Date(startIso), opts = { hour: "2-digit", minute: "2-digit", hour12: false };
    const startTxt = s.toLocaleTimeString("sv-SE", opts);
    if (!endIso) return startTxt;
    const e = new Date(endIso), endTxt = e.toLocaleTimeString("sv-SE", opts);
    if (swedishDateKey(s) !== swedishDateKey(e)) {
      return startTxt + " – " + e.toLocaleDateString("sv-SE", { day: "numeric", month: "short" }) + " " + endTxt;
    }
    return startTxt + "–" + endTxt;
  }
  function formatUpdated(iso) {
    if (!iso) return "";
    return new Date(iso).toLocaleString("sv-SE", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
  }
  function matchesDateFilter(evDate) {
    if (state.dateFilter === "all") return true;
    const now = new Date();
    const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const startEv = new Date(evDate.getFullYear(), evDate.getMonth(), evDate.getDate());
    const diff = Math.round((startEv - startToday) / 86400000);
    if (state.dateFilter === "today") return diff === 0;
    if (state.dateFilter === "tomorrow") return diff === 1;
    if (state.dateFilter === "7d") return diff >= 0 && diff <= 7;
    if (state.dateFilter === "30d") return diff >= 0 && diff <= 30;
    if (state.dateFilter === "weekend") {
      const dow = evDate.getDay();
      return diff >= 0 && diff <= 6 && (dow === 5 || dow === 6 || dow === 0);
    }
    return true;
  }
  function applyFilters() {
    const q = state.search.trim().toLowerCase();
    const hasAreas = state.regions.length > 0 || state.cities.length > 0;
    filteredEvents = [];
    for (const ev of allEvents) {
      let distKm = null;
      if (state.gpsActive && state.userLat != null && ev.lat != null && ev.lng != null) {
        distKm = haversineKm(state.userLat, state.userLng, ev.lat, ev.lng);
      }
      if (state.savedOnly && !savedIds.has(ev.id)) continue;
      if (state.source !== "Alla" && ev.source !== state.source) continue;
      if (state.category !== "Alla" && ev.category !== state.category) continue;
      if (!matchesDateFilter(ev._date)) continue;
      if (state.gpsActive) {
        if (distKm == null || distKm > state.radiusKm) continue;
      } else if (hasAreas) {
        const regOk = state.regions.length > 0 && state.regions.includes(ev.region);
        const cityOk = state.cities.length > 0 && state.cities.includes(ev.city);
        if (!regOk && !cityOk) continue;
      }
      if (q && !ev._search.includes(q)) continue;
      filteredEvents.push(distKm != null ? Object.assign({}, ev, { _distKm: distKm }) : ev);
    }
    if (state.gpsActive && state.sortBy === "distance") {
      filteredEvents.sort((a, b) => (a._distKm ?? 99999) - (b._distKm ?? 99999) || a._ts - b._ts);
    } else {
      filteredEvents.sort((a, b) => a._ts - b._ts || (a._distKm ?? 99999) - (b._distKm ?? 99999));
    }
    renderLimit = PAGE_SIZE;
    updateHeaderAndControls();
    renderChips();
    renderFeed();
  }
  function updateHeaderAndControls() {
    const updTxt = updatedAt ? " · Uppdaterad " + formatUpdated(updatedAt) : "";
    el.statusSubtitle.textContent = allEvents.length + " svenska event" + updTxt;
    const totalAreas = state.regions.length + state.cities.length;
    if (state.gpsActive) {
      el.areaPickerLabel.textContent = "Inom " + state.radiusKm + " km";
      el.areaPickerBtn.classList.remove("has-selection");
    } else if (totalAreas === 0) {
      el.areaPickerLabel.textContent = "Hela Sverige";
      el.areaPickerBtn.classList.remove("has-selection");
    } else {
      const names = state.regions.concat(state.cities);
      el.areaPickerLabel.textContent = names.length <= 2 ? names.join(", ") : names[0] + ", " + names[1] + " +" + (names.length - 2);
      el.areaPickerBtn.classList.add("has-selection");
    }
    el.nearMeBtn.classList.toggle("active", state.gpsActive);
    el.nearMeLabel.textContent = state.gpsActive ? "Nära mig (" + state.radiusKm + " km)" : "Nära mig";
    el.gpsControls.classList.toggle("hidden", !state.gpsActive);
    el.resetAreaBtn.classList.toggle("hidden", !state.gpsActive && totalAreas === 0);
    el.radiusPills.querySelectorAll(".pill-sm").forEach((b) => b.classList.toggle("active", Number(b.dataset.radius) === state.radiusKm));
    document.querySelectorAll(".sort-btn").forEach((b) => b.classList.toggle("active", b.dataset.sort === state.sortBy));
    el.resultsCount.textContent = filteredEvents.length + " event";
    const anyFilter = state.search.trim() !== "" || state.category !== "Alla" || state.dateFilter !== "all" || state.source !== "Alla" || state.savedOnly;
    el.clearAllFiltersBtn.classList.toggle("hidden", !anyFilter);
  }
  function renderChips() {
    el.categoryChips.innerHTML = CATEGORIES.map((c) => '<button type="button" class="chip ' + (state.category === c ? "active" : "") + '" data-cat="' + esc(c) + '">' + esc(c) + "</button>").join("");
    el.dateChips.innerHTML = DATE_FILTERS.map((df) => '<button type="button" class="chip ' + (state.dateFilter === df.id ? "active" : "") + '" data-date="' + df.id + '">' + esc(df.label) + "</button>").join("");
    const srcCounts = { Alla: allEvents.length };
    for (const ev of allEvents) srcCounts[ev.source] = (srcCounts[ev.source] || 0) + 1;
    const srcHtml = SOURCES.map((s) => '<button type="button" class="chip ' + (!state.savedOnly && state.source === s ? "active" : "") + '" data-src="' + s + '">' + s + ' <span class="chip-count">' + (srcCounts[s] || 0) + "</span></button>").join("");
    const savedHtml = '<button type="button" class="chip saved-chip ' + (state.savedOnly ? "active" : "") + '" data-saved="1">⭐ Sparade <span class="chip-count">' + savedIds.size + "</span></button>";
    el.sourceChips.innerHTML = srcHtml + savedHtml;
  }
  function renderCard(ev) {
    const srcClass = "badge-src-" + ev.source.toLowerCase();
    const isSaved = savedIds.has(ev.id);
    const distBadge = ev._distKm != null ? '<span class="badge badge-dist">📍 ' + esc(formatKm(ev._distKm)) + "</span>" : "";
    const locParts = [ev.city, ev.region].filter((v, i, a) => v && a.indexOf(v) === i);
    const locTxt = locParts.length ? " · " + esc(locParts.join(", ")) : "";
    const pills = ['<span class="meta-pill">🕒 ' + esc(formatTimeRange(ev.start, ev.end)) + "</span>"];
    if (state.gpsActive && state.sortBy === "distance") pills.push('<span class="meta-pill">📅 ' + esc(formatDayHeader(ev._dateKey)) + "</span>");
    if (ev.level) pills.push('<span class="meta-pill">🎯 Nivå ' + esc(ev.level) + "</span>");
    if (ev.spotsTotal != null && ev.spotsTaken != null) {
      const left = Math.max(0, ev.spotsTotal - ev.spotsTaken);
      pills.push(left === 0 ? '<span class="meta-pill full">Fullbokad (' + ev.spotsTaken + "/" + ev.spotsTotal + ")</span>" : '<span class="meta-pill open">' + left + " platser kvar (" + ev.spotsTaken + "/" + ev.spotsTotal + ")</span>");
    } else if (ev.status) {
      const cls = ev.status.toLowerCase().includes("öppen") ? "open" : "";
      pills.push('<span class="meta-pill ' + cls + '">' + esc(ev.status) + "</span>");
    }
    if (ev.price) pills.push('<span class="meta-pill">💳 ' + esc(ev.price) + "</span>");
    return '<article class="event-card"><div class="card-top"><div class="badges"><span class="badge ' + srcClass + '">' + esc(ev.source) + '</span><span class="badge badge-cat">' + esc(ev.category) + "</span>" + distBadge + '</div><button type="button" class="star-btn ' + (isSaved ? "saved" : "") + '" data-star="' + esc(ev.id) + '" aria-label="Spara event">' + (isSaved ? "★" : "☆") + '</button></div><h3 class="event-title">' + esc(ev.title) + '</h3><p class="event-club"><strong>' + esc(ev.club) + "</strong>" + locTxt + '</p><div class="meta-pills">' + pills.join("") + '</div><div class="card-actions"><a class="cta-link" href="' + esc(ev.url) + '" target="_blank" rel="noopener noreferrer">Öppna i ' + esc(ev.source) + " ↗</a></div></article>";
  }
  function renderFeed() {
    if (filteredEvents.length === 0) {
      el.eventsFeed.innerHTML = '<div class="empty-state"><p><strong>Inga event matchade dina filter.</strong></p><p>Prova att öka radien, välja fler områden eller rensa filtren.</p></div>';
      el.loadMoreWrap.classList.add("hidden");
      return;
    }
    const slice = filteredEvents.slice(0, renderLimit);
    let html = "";
    if (state.gpsActive && state.sortBy === "distance") {
      html = '<div class="day-group">' + slice.map(renderCard).join("") + "</div>";
    } else {
      const groups = new Map();
      for (const ev of slice) {
        if (!groups.has(ev._dateKey)) groups.set(ev._dateKey, []);
        groups.get(ev._dateKey).push(ev);
      }
      for (const [dk, evs] of groups.entries()) {
        html += '<div class="day-group"><h2 class="day-heading">' + esc(formatDayHeader(dk)) + "</h2>" + evs.map(renderCard).join("") + "</div>";
      }
    }
    el.eventsFeed.innerHTML = html;
    const rem = filteredEvents.length - slice.length;
    el.loadMoreWrap.classList.toggle("hidden", rem <= 0);
    if (rem > 0) el.loadMoreBtn.textContent = "Visa fler event (" + rem + " kvar)";
  }
  function renderAreaModal() {
    const q = el.areaSearchInput.value.trim().toLowerCase();
    const regCounts = new Map(), cityCounts = new Map();
    for (const ev of allEvents) {
      if (ev.region) regCounts.set(ev.region, (regCounts.get(ev.region) || 0) + 1);
      if (ev.city) cityCounts.set(ev.city, (cityCounts.get(ev.city) || 0) + 1);
    }
    const regs = [...regCounts.entries()].filter(([r]) => !q || r.toLowerCase().includes(q)).sort((a, b) => b[1] - a[1]);
    el.regionGrid.innerHTML = regs.map(([r, c]) => '<button type="button" class="area-option ' + (state.regions.includes(r) ? "selected" : "") + '" data-region="' + esc(r) + '"><span>' + esc(r) + '</span><span class="cnt">' + c + "</span></button>").join("");
    const cities = [...cityCounts.entries()].filter(([c]) => !q || c.toLowerCase().includes(q)).sort((a, b) => b[1] - a[1]).slice(0, q ? 60 : 40);
    el.cityGrid.innerHTML = cities.map(([c, cnt]) => '<button type="button" class="area-option ' + (state.cities.includes(c) ? "selected" : "") + '" data-city="' + esc(c) + '"><span>' + esc(c) + '</span><span class="cnt">' + cnt + "</span></button>").join("");
    const selTotal = state.regions.length + state.cities.length;
    el.applyAreasBtn.textContent = selTotal > 0 ? "Visa valda områden (" + selTotal + ")" : "Visa hela Sverige";
  }
  function setGeoFeedback(msg, isErr) {
    if (!msg) { el.geoFeedback.classList.add("hidden"); el.geoFeedback.textContent = ""; return; }
    el.geoFeedback.textContent = msg;
    el.geoFeedback.classList.toggle("error", !!isErr);
    el.geoFeedback.classList.remove("hidden");
  }
  function toggleNearMe() {
    if (state.gpsActive) { state.gpsActive = false; setGeoFeedback(""); applyFilters(); return; }
    if (!navigator.geolocation) { setGeoFeedback("Din webbläsare saknar stöd för platsdelning (GPS). Välj län eller stad istället.", true); return; }
    el.nearMeLabel.textContent = "Hämtar position…";
    setGeoFeedback("Begär din position…");
    navigator.geolocation.getCurrentPosition(
      (pos) => { state.userLat = pos.coords.latitude; state.userLng = pos.coords.longitude; state.gpsActive = true; setGeoFeedback(""); applyFilters(); },
      (err) => {
        el.nearMeLabel.textContent = "Nära mig";
        let msg = "Kunde inte hämta din position. Välj län eller stad manuellt istället.";
        if (err && err.code === 1) msg = "Platsåtkomst nekades. Tillåt plats i webbläsaren eller välj områden manuellt.";
        else if (err && err.code === 3) msg = "Tidsgränsen för GPS gick ut. Försök igen eller välj områden manuellt.";
        setGeoFeedback(msg, true);
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 }
    );
  }
  async function loadEvents(bust) {
    el.refreshBtn.classList.add("spinning");
    try {
      const url = bust ? "./data/events.json?t=" + Date.now() : "./data/events.json";
      const res = await fetch(url, { cache: bust ? "no-store" : "default" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json();
      updatedAt = data.updatedAt || null;
      const cutoff = Date.now() - 2 * 3600 * 1000;
      allEvents = (data.events || []).map((ev) => {
        const dt = new Date(ev.start);
        return Object.assign({}, ev, { _date: dt, _ts: dt.getTime(), _dateKey: swedishDateKey(dt), _search: (ev.title + " " + ev.club + " " + ev.city + " " + ev.region + " " + ev.category + " " + ev.source).toLowerCase() });
      }).filter((ev) => !Number.isNaN(ev._ts) && ev._ts >= cutoff);
      applyFilters();
    } catch (_) {
      el.statusSubtitle.textContent = "Kunde inte ladda event";
      el.eventsFeed.innerHTML = '<div class="empty-state"><p><strong>Kunde inte hämta eventlistan just nu.</strong></p><p>Kontrollera din uppkoppling och tryck på uppdatera.</p></div>';
    } finally { el.refreshBtn.classList.remove("spinning"); }
  }
  function bindEvents() {
    el.refreshBtn.addEventListener("click", () => loadEvents(true));
    el.nearMeBtn.addEventListener("click", toggleNearMe);
    el.areaPickerBtn.addEventListener("click", () => { el.areaSearchInput.value = ""; renderAreaModal(); el.areaModal.classList.remove("hidden"); });
    el.closeAreaModalBtn.addEventListener("click", () => el.areaModal.classList.add("hidden"));
    el.applyAreasBtn.addEventListener("click", () => { state.gpsActive = false; setGeoFeedback(""); savePrefs(); el.areaModal.classList.add("hidden"); applyFilters(); });
    el.areaModal.addEventListener("click", (e) => { if (e.target === el.areaModal) el.areaModal.classList.add("hidden"); });
    el.resetAreaBtn.addEventListener("click", () => { state.gpsActive = false; state.regions = []; state.cities = []; setGeoFeedback(""); savePrefs(); applyFilters(); });
    el.clearAreasModalBtn.addEventListener("click", () => { state.regions = []; state.cities = []; savePrefs(); renderAreaModal(); });
    el.areaSearchInput.addEventListener("input", renderAreaModal);
    el.regionGrid.addEventListener("click", (e) => {
      const b = e.target.closest("[data-region]"); if (!b) return;
      const r = b.dataset.region, i = state.regions.indexOf(r);
      if (i >= 0) state.regions.splice(i, 1); else state.regions.push(r);
      renderAreaModal();
    });
    el.cityGrid.addEventListener("click", (e) => {
      const b = e.target.closest("[data-city]"); if (!b) return;
      const c = b.dataset.city, i = state.cities.indexOf(c);
      if (i >= 0) state.cities.splice(i, 1); else state.cities.push(c);
      renderAreaModal();
    });
    el.radiusPills.addEventListener("click", (e) => { const b = e.target.closest("[data-radius]"); if (!b) return; state.radiusKm = Number(b.dataset.radius); savePrefs(); applyFilters(); });
    document.querySelector(".sort-toggle").addEventListener("click", (e) => { const b = e.target.closest("[data-sort]"); if (!b) return; state.sortBy = b.dataset.sort; savePrefs(); applyFilters(); });
    el.searchInput.addEventListener("input", () => { state.search = el.searchInput.value; el.clearSearchBtn.classList.toggle("hidden", state.search.length === 0); applyFilters(); });
    el.clearSearchBtn.addEventListener("click", () => { state.search = ""; el.searchInput.value = ""; el.clearSearchBtn.classList.add("hidden"); applyFilters(); });
    el.categoryChips.addEventListener("click", (e) => { const b = e.target.closest("[data-cat]"); if (!b) return; state.category = b.dataset.cat; applyFilters(); });
    el.dateChips.addEventListener("click", (e) => { const b = e.target.closest("[data-date]"); if (!b) return; state.dateFilter = b.dataset.date; applyFilters(); });
    el.sourceChips.addEventListener("click", (e) => {
      const sb = e.target.closest("[data-saved]");
      if (sb) { state.savedOnly = !state.savedOnly; applyFilters(); return; }
      const b = e.target.closest("[data-src]"); if (!b) return;
      state.savedOnly = false; state.source = b.dataset.src; applyFilters();
    });
    el.clearAllFiltersBtn.addEventListener("click", () => {
      state.search = ""; el.searchInput.value = ""; el.clearSearchBtn.classList.add("hidden");
      state.category = "Alla"; state.dateFilter = "all"; state.source = "Alla"; state.savedOnly = false; applyFilters();
    });
    el.eventsFeed.addEventListener("click", (e) => {
      const st = e.target.closest("[data-star]"); if (!st) return;
      const id = st.dataset.star;
      if (savedIds.has(id)) savedIds.delete(id); else savedIds.add(id);
      saveBookmarks();
      if (state.savedOnly) applyFilters();
      else { st.classList.toggle("saved", savedIds.has(id)); st.textContent = savedIds.has(id) ? "★" : "☆"; renderChips(); }
    });
    el.loadMoreBtn.addEventListener("click", () => { renderLimit += PAGE_SIZE; renderFeed(); });
  }
  if ("serviceWorker" in navigator) { window.addEventListener("load", () => navigator.serviceWorker.register("./sw.js").catch(() => {})); }
  loadPrefs();
  bindEvents();
  loadEvents(false);
})();
