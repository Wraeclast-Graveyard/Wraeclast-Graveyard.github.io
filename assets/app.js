/* Wraeclast Graveyard — front end. Loads data/graves.json + data/lexicon.json and renders. */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  let DATA = { bosses: [], attacks: [] }, LEX = {};
  const picked = { shape: new Set(), where: new Set(), answer: new Set(), damage: new Set(), danger: new Set() };
  const FILTER_ROWS = [
    ["shape", "Shape"], ["where", "Where it hits"], ["answer", "The answer"], ["damage", "Damage"], ["danger", "Danger"],
  ];

  const bossOf = id => DATA.bosses.find(b => b.id === id) || { name: "Unknown", id };
  const dangerOf = id => (LEX.danger || []).find(d => d.id === id) || { icon: "", label: id };
  const statusOf = id => (LEX.status || []).find(d => d.id === id) || { icon: "", label: id };

  async function load() {
    const bust = "?v=" + Date.now();
    const [g, l] = await Promise.all([fetch("data/graves.json" + bust), fetch("data/lexicon.json" + bust)]);
    DATA = await g.json(); LEX = await l.json();
    buildFilters();
    route();
  }

  /* ---------- filters ---------- */
  function buildFilters() {
    const box = $("#filters");
    box.innerHTML = FILTER_ROWS.map(([key, label]) => {
      const opts = (LEX[key] || []).map(o => typeof o === "string" ? { id: o, label: o } : { id: o.id, label: `${o.icon} ${o.label}` });
      return `<div class="frow"><span>${label}</span>${opts.map(o =>
        `<button class="chip" data-f="${key}" data-v="${esc(o.id)}">${esc(o.label)}</button>`).join("")}</div>`;
    }).join("") + `<div class="frow"><button class="clear" id="clear" hidden>Clear the séance ✕</button></div>`;
    box.addEventListener("click", e => {
      const c = e.target.closest(".chip");
      if (c) {
        const set = picked[c.dataset.f];
        set.has(c.dataset.v) ? set.delete(c.dataset.v) : set.add(c.dataset.v);
        c.classList.toggle("on");
        onSearch();
      }
      if (e.target.id === "clear") {
        Object.values(picked).forEach(s => s.clear());
        $("#q").value = "";
        box.querySelectorAll(".chip.on").forEach(c => c.classList.remove("on"));
        onSearch();
      }
    });
  }

  const searching = () => $("#q").value.trim() || Object.values(picked).some(s => s.size);

  function matches(a) {
    for (const [key] of FILTER_ROWS) {
      const set = picked[key]; if (!set.size) continue;
      const vals = Array.isArray(a[key]) ? a[key] : [a[key]];
      if (!vals.some(v => set.has(v))) return false;
    }
    const q = $("#q").value.trim().toLowerCase();
    if (!q) return true;
    const hay = [a.name, ...(a.aka || []), a.tell, a.epitaph, a.shape, a.where, a.damage, ...(a.cues || []),
      ...(a.answer || []), bossOf(a.boss).name, bossOf(a.boss).where].join(" ").toLowerCase();
    return q.split(/\s+/).every(w => hay.includes(w));
  }

  /* ---------- rendering ---------- */
  function stoneHTML(a) {
    const d = dangerOf(a.danger), s = statusOf(a.status);
    const marks = [a.shape, a.where, ...(a.cues || [])].filter(Boolean).map(m => `<span class="mark">${esc(m)}</span>`).join("")
      + (a.damage ? `<span class="mark dmg-${esc(a.damage)}">${esc(a.damage)}</span>` : "");
    return `<article class="stone" data-id="${esc(a.id)}" tabindex="0">
      <div class="crown">
        <svg class="crown-svg" aria-hidden="true"><use href="#crown" width="100%" height="100%"/></svg>
        <svg class="skull" viewBox="0 0 100 100" aria-hidden="true"><use href="#skull"/></svg>
        <h3 class="engraved">${esc(a.name)}</h3>
      </div>
      <div class="slab"><div class="plate">
        <div class="boss engraved">${esc(bossOf(a.boss).name)}</div>
        <span class="status" title="${esc(s.label)}">${s.icon}</span>
        <span class="danger ${esc(a.danger)}" title="${esc(d.label)}: ${esc(d.note || "")}">${d.icon}</span>
        <div class="window">
          <video muted loop playsinline preload="none" poster="${esc(a.poster || "")}" src="${esc(a.clip)}"></video>
          <div class="play">▶</div>
        </div>
        <div class="answer"><small>Answer</small>${esc((a.answer || []).join(" / "))}</div>
        <p class="tell">${esc(a.tell)}</p>
        <div class="marks">${marks}</div>
        ${a.epitaph ? `<p class="epitaph">${esc(a.epitaph)}</p>` : ""}
      </div></div>
      <div class="plinth"><span class="gem"></span></div>
    </article>`;
  }

  function plot(list, emptyMsg) {
    return list.length ? `<div class="plot">${list.map(stoneHTML).join("")}</div>`
      : `<p class="empty">${emptyMsg}</p>`;
  }

  const byFresh = (a, b) => (b.added || "").localeCompare(a.added || "");

  function viewFresh() {
    const list = DATA.attacks.filter(matches).sort(byFresh);
    const s = searching();
    return `<h2>${s ? "The Séance Answers" : "Fresh Graves"}</h2>
      <p class="sub">${s ? `${list.length} grave${list.length === 1 ? "" : "s"} match what you saw.` : "The newest tells, freshly dug."}</p>
      ${plot(list, "No grave matches. Perhaps you are the first to fall to it.")}`;
  }

  function viewGraves() {
    return `<h2>The Graves</h2><p class="sub">Every boss that has put an Exile in the ground.</p>
      <div class="crypts">${DATA.bosses.map(b => {
        const n = DATA.attacks.filter(a => a.boss === b.id).length;
        return `<a class="crypt" href="#grave/${esc(b.id)}"><span class="count">${n} tell${n === 1 ? "" : "s"}</span>
          <h3>${esc(b.name)}</h3><div class="where">${esc(b.where || "")}</div>${b.arena ? `<p>${esc(b.arena)}</p>` : ""}</a>`;
      }).join("")}</div>`;
  }

  function viewGrave(id) {
    const b = bossOf(id);
    const list = DATA.attacks.filter(a => a.boss === id).filter(matches);
    return `<a class="back" href="#graves">← The Graves</a>
      <h2>${esc(b.name)}</h2><p class="sub">${esc(b.where || "")}</p>
      ${b.arena ? `<p class="arena">${esc(b.arena)}</p>` : ""}
      ${plot(list, "No tells recorded for this grave yet.")}`;
  }

  function route() {
    const h = location.hash.replace(/^#/, "");
    let html, on = "fresh";
    if (h.startsWith("grave/")) { html = viewGrave(decodeURIComponent(h.slice(6))); on = "graves"; }
    else if (h === "graves" && !searching()) { html = viewGraves(); on = "graves"; }
    else html = viewFresh();
    document.querySelectorAll(".paths a").forEach(a => a.classList.toggle("on", a.dataset.route === on));
    $("#view").innerHTML = html;
    if (h.startsWith("attack/")) openVigil(decodeURIComponent(h.slice(7)));
  }

  function onSearch() {
    $("#clear").hidden = !searching();
    const h = location.hash;
    if (h === "#graves") history.replaceState(null, "", location.pathname);
    route();
  }

  /* ---------- hover-to-play ---------- */
  document.addEventListener("mouseover", e => {
    const st = e.target.closest(".stone"); if (!st) return;
    const v = $("video", st); if (v && v.paused) v.play().catch(() => {});
  });
  document.addEventListener("mouseout", e => {
    const st = e.target.closest(".stone"); if (!st || st.contains(e.relatedTarget)) return;
    const v = $("video", st); if (v) { v.pause(); v.currentTime = 0; }
  });

  /* ---------- vigil (detail view) ---------- */
  let prevHash = "";
  function openVigil(id) {
    const a = DATA.attacks.find(x => x.id === id); if (!a) return;
    const d = dangerOf(a.danger), s = statusOf(a.status), b = bossOf(a.boss);
    const row = (k, v) => v ? `<dt>${k}</dt><dd>${v}</dd>` : "";
    $("#vigil-body").innerHTML = `
      <div class="boss"><a href="#grave/${esc(b.id)}" data-close>${esc(b.name)}</a></div>
      <h3 id="vigil-title">${esc(a.name)}</h3>
      <video controls autoplay muted loop playsinline poster="${esc(a.poster || "")}" src="${esc(a.clip)}"></video>
      <div class="speeds">Study the tell: ${[0.25, 0.5, 1].map(r => `<button data-rate="${r}" class="${r === 1 ? "on" : ""}">${r}×</button>`).join("")}</div>
      <dl class="ledger">
        ${row("The answer", `<strong style="color:var(--ember)">${esc((a.answer || []).join(" / "))}</strong>`)}
        ${row("The tell", esc(a.tell))}
        ${row("Warning", esc(a.warning))}
        ${row("Shape", esc(a.shape))}
        ${row("Where it hits", esc(a.where))}
        ${row("Cues", esc((a.cues || []).join(", ")))}
        ${row("Damage", esc(a.damage))}
        ${row("Danger", `${d.icon} ${esc(d.label)} — ${esc(d.note || "")}`)}
        ${row("Also known as", esc((a.aka || []).join(", ")))}
        ${row("Status", `${s.icon} ${esc(s.label)}`)}
        ${row("Epitaph", a.epitaph ? `<em>${esc(a.epitaph)}</em>` : "")}
      </dl>`;
    $("#vigil").hidden = false;
  }
  function closeVigil() {
    $("#vigil").hidden = true;
    const v = $("#vigil video"); if (v) v.pause();
    if (location.hash.startsWith("#attack/")) { history.replaceState(null, "", location.pathname + location.search + (prevHash || "")); route(); }
  }
  document.addEventListener("click", e => {
    const st = e.target.closest(".stone");
    if (st) { prevHash = location.hash.startsWith("#attack/") ? "" : location.hash; location.hash = "attack/" + st.dataset.id; return; }
    if (e.target.closest("[data-close]")) {
      if (e.target.closest("a")) { $("#vigil").hidden = true; return; } // let the boss link navigate
      e.preventDefault(); closeVigil(); return;
    }
    const r = e.target.closest("[data-rate]");
    if (r) {
      $("#vigil video").playbackRate = +r.dataset.rate;
      document.querySelectorAll("[data-rate]").forEach(x => x.classList.toggle("on", x === r));
    }
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !$("#vigil").hidden) closeVigil();
    if (e.key === "Enter" && e.target.classList?.contains("stone")) { prevHash = location.hash; location.hash = "attack/" + e.target.dataset.id; }
  });

  $("#q").addEventListener("input", onSearch);
  window.addEventListener("hashchange", () => { if (!location.hash.startsWith("#attack/")) $("#vigil").hidden = true; route(); });
  load().catch(err => { $("#view").innerHTML = `<p class="empty">The graveyard could not be read (${esc(err.message)}).</p>`; });
})();
