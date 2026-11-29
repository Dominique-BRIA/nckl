/* NCKL — navigation, recherche et thème. Aucune dépendance, aucun module :
 * le site doit s'ouvrir aussi bien depuis un serveur que par double-clic sur
 * le disque, et `fetch` comme les modules ES sont bloqués sur file://.
 * Les données arrivent donc par data.js, qui pose window.NCKL_DATA.
 */
(function () {
  "use strict";

  var D = window.NCKL_DATA || { notions: [], labels: {}, base: "" };

  /* ----------------------------------------------------------------- thème */
  var KEY_THEME = "nckl.theme";
  function applyTheme(t) {
    if (t === "light" || t === "dark") document.documentElement.setAttribute("data-theme", t);
    else document.documentElement.removeAttribute("data-theme");
  }
  try { applyTheme(localStorage.getItem(KEY_THEME)); } catch (e) { /* mode privé */ }

  /* Souplesse : trois tailles de texte. « L'outil doit s'adapter à l'homme et
     non l'inverse. » */
  var KEY_SIZE = "nckl.size";
  var SIZES = ["", "grand", "tres-grand"];
  var SIZE_LABELS = { "": "Texte normal", "grand": "Texte grand",
                      "tres-grand": "Texte très grand" };

  function applySize(v) {
    if (v) document.documentElement.setAttribute("data-size", v);
    else document.documentElement.removeAttribute("data-size");
    var b = document.getElementById("size-btn");
    if (b) b.title = SIZE_LABELS[v || ""];
  }
  try { applySize(localStorage.getItem(KEY_SIZE)); } catch (e) { /* mode privé */ }

  function cycleSize() {
    var cur = document.documentElement.getAttribute("data-size") || "";
    var next = SIZES[(SIZES.indexOf(cur) + 1) % SIZES.length];
    applySize(next);
    try { next ? localStorage.setItem(KEY_SIZE, next) : localStorage.removeItem(KEY_SIZE); }
    catch (e) { /* ignore */ }
  }
  window.ncklCycleSize = cycleSize;

  function cycleTheme() {
    var cur = document.documentElement.getAttribute("data-theme");
    var next = cur === "dark" ? "light" : cur === "light" ? "" : "dark";
    applyTheme(next);
    try { next ? localStorage.setItem(KEY_THEME, next) : localStorage.removeItem(KEY_THEME); }
    catch (e) { /* ignore */ }
    // Concision : le menu ne reste pas ouvert par-dessus le contenu.
    var menu = document.querySelector("details.menu");
    if (menu) {
      document.querySelectorAll(".mainnav a").forEach(function (a) {
        a.addEventListener("click", function () { menu.open = false; });
      });
      document.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape" && menu.open) {
          menu.open = false;
          var sm = menu.querySelector("summary");
          if (sm) sm.focus();
        }
      });
    }
    var sb = document.getElementById("size-btn");
    if (sb) sb.addEventListener("click", cycleSize);
    libelleTheme();
  }

  /* Concision : un mot sur le bouton, la phrase entière dans l'infobulle.
     Sur un téléphone, « Thème du système » mangeait un tiers de la barre. */
  function libelleTheme() {
    var b = document.getElementById("theme-btn");
    if (!b) return;
    var cur = document.documentElement.getAttribute("data-theme") || "";
    var court = { dark: "Sombre", light: "Clair" }[cur] || "Auto";
    var long = { dark: "Thème sombre", light: "Thème clair" }[cur] || "Thème du système";
    b.textContent = court;
    b.title = long + " — cliquer pour changer";
    b.setAttribute("aria-label", long);
  }
  window.ncklCycleTheme = cycleTheme;

  /* ------------------------------------------------------------- recherche */
  function norm(s) {
    return (s || "").toString().normalize("NFD").replace(/[̀-ͯ]/g, "")
      .toLowerCase().replace(/[\s\-_']+/g, " ").trim();
  }

  // Index plat : une entrée par libellé (nom ou alias). Un libellé partagé par
  // plusieurs notions est une ambiguïté : on la signale, on ne tranche pas.
  var entries = [];
  var byLabel = {};
  (D.notions || []).forEach(function (n) {
    var labels = [n.name].concat(n.aliases || []);
    labels.forEach(function (lab) {
      var k = norm(lab);
      (byLabel[k] = byLabel[k] || []).push(n);
      entries.push({ k: k, label: lab, n: n, isAlias: lab !== n.name });
    });
  });

  function search(q, limit) {
    var nq = norm(q);
    if (!nq) return [];
    var starts = [], has = [];
    for (var i = 0; i < entries.length; i++) {
      var e = entries[i];
      var p = e.k.indexOf(nq);
      if (p === 0) starts.push(e);
      else if (p > 0) has.push(e);
    }
    var all = starts.concat(has), seen = {}, out = [];
    for (var j = 0; j < all.length && out.length < (limit || 12); j++) {
      var key = all[j].n.id + "|" + all[j].k;
      if (seen[key]) continue;
      seen[key] = 1;
      out.push(all[j]);
    }
    return out;
  }
  window.ncklSearch = search;

  function mountSearch(root) {
    var input = root.querySelector("input");
    var list = root.querySelector(".search-results");
    if (!input || !list) return;
    var idx = -1;

    function render(items, q) {
      list.innerHTML = "";
      idx = -1;
      // Gestion des erreurs : un résultat vide dit quoi faire, il ne reste pas
      // muet. Guidage : on annonce combien de notions répondent.
      if (q && !items.length) {
        var none = document.createElement("div");
        none.className = "none";
        none.textContent = "Aucune notion ne porte ce nom. Essayez un mot plus court, "
          + "ou un autre de ses noms : beaucoup de notions en ont plusieurs.";
        list.appendChild(none);
        return;
      }
      if (items.length) {
        var c = document.createElement("div");
        c.className = "count";
        c.textContent = items.length > 1
          ? items.length + " notions trouvées" : "1 notion trouvée";
        list.appendChild(c);
      }
      items.forEach(function (e) {
        var a = document.createElement("a");
        a.href = D.base + "n/" + e.n.id + ".html";
        var amb = byLabel[e.k].length > 1;
        a.innerHTML = "";
        var strong = document.createElement("span");
        strong.textContent = e.n.name;
        a.appendChild(strong);
        var meta = document.createElement("span");
        meta.className = "small muted";
        meta.textContent = " · " + (D.labels[e.n.family] || e.n.domain)
          + (e.isAlias ? ' — appelé aussi « ' + e.label + ' »' : "");
        a.appendChild(meta);
        if (amb) {
          var w = document.createElement("div");
          w.className = "amb";
          w.textContent = "« " + e.label + " » désigne aussi "
            + byLabel[e.k].filter(function (x) { return x.id !== e.n.id; })
              .map(function (x) { return x.name; }).join(", ");
          a.appendChild(w);
        }
        list.appendChild(a);
      });
    }

    input.addEventListener("input", function () {
      render(search(input.value), input.value.trim());
    });
    input.addEventListener("keydown", function (ev) {
      var items = list.querySelectorAll("a");
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        if (!items.length) return;
        if (idx >= 0) items[idx].classList.remove("on");
        idx = (idx + (ev.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
        items[idx].classList.add("on");
        items[idx].scrollIntoView({ block: "nearest" });
      } else if (ev.key === "Enter") {
        if (idx >= 0 && items[idx]) { ev.preventDefault(); items[idx].click(); }
      } else if (ev.key === "Escape") {
        input.value = ""; render([], ""); input.blur();
      }
    });
    document.addEventListener("click", function (ev) {
      if (!root.contains(ev.target)) render([], "");
    });
  }

  /* ------------------------------------------------ nouvelle version du corpus */
  // Lot 7 : l'appareil demande le manifeste du paquet et compare les numéros.
  // Il ne télécharge rien de lui-même et ne bloque rien : il propose de
  // recharger, et l'apprenant décide. La progression, tenue à part et en ajout
  // seul, survit au remplacement.
  function checkForUpdate() {
    fetch(D.base + "pack.json", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (m) {
        if (!m || !m.version || !D.pack || m.version === D.pack) return;
        var bar = document.createElement("div");
        bar.className = "notice";
        bar.textContent = "Une version plus récente du corpus est publiée ("
          + m.version + ", " + (m.notions || "?") + " notions). ";
        var b = document.createElement("button");
        b.className = "primary";
        b.type = "button";
        b.textContent = "Recharger";
        b.addEventListener("click", function () {
          if ("serviceWorker" in navigator && navigator.serviceWorker.controller) {
            navigator.serviceWorker.getRegistrations().then(function (rs) {
              return Promise.all(rs.map(function (r) { return r.unregister(); }));
            }).then(function () { location.reload(); });
          } else {
            location.reload();
          }
        });
        bar.appendChild(b);
        var main = document.querySelector("main.wrap");
        if (main) main.insertBefore(bar, main.firstChild);
      })
      .catch(function () { /* hors ligne : on ne dit rien */ });
  }

  /* ------------------------------------------------------------- démarrage */
  function ready(fn) {
    if (document.readyState !== "loading") fn();
    else document.addEventListener("DOMContentLoaded", fn);
  }

  ready(function () {
    var s = document.querySelector(".search");
    if (s) mountSearch(s);
    var b = document.getElementById("theme-btn");
    if (b) {
      b.addEventListener("click", cycleTheme);
      libelleTheme();
    }
    // Raccourci : « / » place le curseur dans la recherche.
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "/" && document.activeElement.tagName !== "INPUT") {
        var i = document.querySelector(".search input");
        if (i) { ev.preventDefault(); i.focus(); }
      }
    });
    // Hors ligne : on n'enregistre le service worker que servi en http(s).
    if ("serviceWorker" in navigator && location.protocol.indexOf("http") === 0) {
      navigator.serviceWorker.register(D.base + "sw.js").catch(function () { });
      checkForUpdate();
    }
  });
})();
