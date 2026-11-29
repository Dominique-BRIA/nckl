/* NCKL — modèle de l'apprenant (lot 4).
 *
 * Trois règles de conception, reprises du journal des décisions :
 *
 * 1. Les événements de progression sont en AJOUT SEUL (décision D15). On
 *    n'écrase jamais un état : on empile des faits datés. Le paquet de
 *    connaissances, lui, reste en lecture seule. Il n'y a donc jamais de
 *    fusion à arbitrer, et la synchronisation est un simple envoi.
 * 2. Le transfert est DISCRET (décision D7) : maîtriser une notion donne une
 *    avance « déjà rencontré » sur ses analogues, jamais la maîtrise elle-même.
 *    Tant qu'il n'y a pas de données d'apprenants, prétendre mesurer finement
 *    serait inventer.
 * 3. Rien n'est proposé dont les prérequis ne sont pas acquis.
 */
(function () {
  "use strict";

  var D = window.NCKL_DATA || {};
  var KEY = "nckl.events.v1";
  var LEVELS = ["à découvrir", "rencontré", "acquis", "solide"];
  var INTERVALS = [0, 1, 3, 10]; // jours avant de revoir, par niveau

  /* --------------------------------------------------------- journal */
  function load() {
    try { return JSON.parse(localStorage.getItem(KEY) || "[]"); }
    catch (e) { return []; }
  }
  function save(evts) {
    try { localStorage.setItem(KEY, JSON.stringify(evts)); } catch (e) { /* plein ou privé */ }
  }

  var events = load();

  /** Ajoute un fait daté. Aucun événement n'est jamais modifié ni supprimé. */
  function record(ev) {
    ev.t = Date.now();
    events.push(ev);
    save(events);
    invalidate();
    return ev;
  }

  /* --------------------------------------------------------- maîtrise */
  var _cache = null;
  function invalidate() { _cache = null; }

  /** Maîtrise propre : ce que l'apprenant a montré sur CETTE notion. */
  function own() {
    if (_cache) return _cache;
    var per = {};
    events.forEach(function (e) {
      if (e.type !== "answer" || !e.notions) return;
      e.notions.forEach(function (n) {
        var s = per[n] || (per[n] = { ok: 0, ko: 0, streak: 0, last: 0, days: {} });
        s.last = Math.max(s.last, e.t);
        s.days[new Date(e.t).toISOString().slice(0, 10)] = 1;
        if (e.ok) { s.ok++; s.streak++; } else { s.ko++; s.streak = 0; }
      });
    });
    Object.keys(per).forEach(function (n) {
      var s = per[n];
      s.jours = Object.keys(s.days).length;
      // Niveau 3 exige d'avoir réussi un autre jour : une notion revue le
      // lendemain vaut mieux que cinq réussites d'affilée le même soir.
      s.level = s.streak >= 2 && s.jours >= 2 && s.ok >= 3 ? 3
        : s.streak >= 2 ? 2
          : (s.ok + s.ko) > 0 ? 1 : 0;
    });
    _cache = per;
    return per;
  }

  /* --------------------------------------------------------- transfert */
  // Index des analogies, dans les deux sens.
  var analog = {};
  (D.aligns || []).forEach(function (a) {
    if (a.kind !== "analogous") return;
    (analog[a.left] = analog[a.left] || []).push({ id: a.right, via: a.via });
    (analog[a.right] = analog[a.right] || []).push({ id: a.left, via: a.via });
  });

  /**
   * Maîtrise effective = la sienne, relevée au niveau 1 si une notion analogue
   * est acquise. Discret, et jamais au-delà de « rencontré » : c'est une avance,
   * pas un acquis. La provenance est conservée pour pouvoir la montrer.
   */
  function effective(id) {
    var per = own();
    var mine = (per[id] && per[id].level) || 0;
    var from = null;
    if (mine < 1) {
      var links = analog[id] || [];
      for (var i = 0; i < links.length; i++) {
        var o = per[links[i].id];
        if (o && o.level >= 2) { from = links[i]; break; }
      }
    }
    return { level: from ? 1 : mine, own: mine, transferFrom: from };
  }

  /* --------------------------------------------------------- prérequis */
  var before = {};
  (D.prereqs || []).forEach(function (p) {
    (before[p.after] = before[p.after] || []).push(p.before);
  });

  function ready(id) {
    var reqs = before[id] || [];
    for (var i = 0; i < reqs.length; i++) {
      if (effective(reqs[i]).level < 2) return false;
    }
    return true;
  }

  function blockedBy(id) {
    return (before[id] || []).filter(function (r) { return effective(r).level < 2; });
  }

  /* --------------------------------------------------------- révisions */
  function dueAt(id) {
    var s = own()[id];
    if (!s || !s.last) return 0;
    var lvl = Math.max(1, s.level);
    return s.last + INTERVALS[lvl] * 86400000;
  }

  /**
   * File de révision : d'abord ce qui est dû, puis ce qui n'a jamais été vu et
   * dont les prérequis sont acquis. Jamais une notion bloquée.
   */
  function queue(ids) {
    var now = Date.now();
    var pool = (ids || (D.notions || []).map(function (n) { return n.id; }));
    var due = [], fresh = [];
    pool.forEach(function (id) {
      if (!ready(id)) return;
      var e = effective(id);
      if (e.own === 0) fresh.push(id);
      else if (dueAt(id) <= now && e.own < 3) due.push(id);
    });
    due.sort(function (a, b) { return dueAt(a) - dueAt(b); });
    return due.concat(fresh);
  }

  /* --------------------------------------------------------- synthèse */
  function summary() {
    var per = own();
    var counts = [0, 0, 0, 0];
    var transferred = 0;
    (D.notions || []).forEach(function (n) {
      var e = effective(n.id);
      counts[e.level]++;
      if (e.transferFrom) transferred++;
    });
    var answers = events.filter(function (e) { return e.type === "answer"; });
    var ok = answers.filter(function (e) { return e.ok; }).length;
    return {
      notions: (D.notions || []).length,
      counts: counts,
      transferred: transferred,
      answers: answers.length,
      ok: ok,
      taux: answers.length ? Math.round((100 * ok) / answers.length) : null,
      events: events.length,
      depuis: events.length ? events[0].t : null
    };
  }

  /* --------------------------------------------------------- transport */
  /** Export : le journal entier, tel quel. C'est ce qu'un serveur recevrait. */
  function exportJson() {
    return JSON.stringify({ version: 1, pack: D.pack || null, events: events }, null, 1);
  }

  /** Import : fusion par ajout seul, dédoublonnée. Aucun conflit possible. */
  function importJson(text) {
    var data = JSON.parse(text);
    var incoming = (data && data.events) || [];
    var seen = {};
    events.forEach(function (e) { seen[e.t + "|" + (e.ex || "")] = 1; });
    var added = 0;
    incoming.forEach(function (e) {
      var k = e.t + "|" + (e.ex || "");
      if (!seen[k]) { seen[k] = 1; events.push(e); added++; }
    });
    events.sort(function (a, b) { return a.t - b.t; });
    save(events);
    invalidate();
    return added;
  }

  function reset() {
    events = [];
    save(events);
    invalidate();
  }

  /* --------------------------------------------------------- affichage */
  function meterHtml(id) {
    var e = effective(id);
    var out = '<span class="mastery" role="img" aria-label="' + LEVELS[e.level] + '">';
    for (var i = 1; i <= 3; i++) {
      out += '<i class="' + (i <= e.level ? "on" + i : "") + '"></i>';
    }
    return out + "</span>";
  }

  function paintMeters(root) {
    (root || document).querySelectorAll("[data-mastery]").forEach(function (el) {
      var id = el.getAttribute("data-mastery");
      var e = effective(id);
      el.innerHTML = meterHtml(id) + ' <span class="small muted">' + LEVELS[e.level]
        + (e.transferFrom
          ? " — avance par analogie depuis « "
          + ((D.names || {})[e.transferFrom.id] || e.transferFrom.id) + " »"
          : "") + "</span>";
    });
  }

  window.NCKLProgress = {
    LEVELS: LEVELS,
    record: record,
    own: own,
    effective: effective,
    ready: ready,
    blockedBy: blockedBy,
    queue: queue,
    summary: summary,
    exportJson: exportJson,
    importJson: importJson,
    reset: reset,
    meterHtml: meterHtml,
    paintMeters: paintMeters,
    all: function () { return events.slice(); }
  };

  if (document.readyState !== "loading") paintMeters();
  else document.addEventListener("DOMContentLoaded", function () { paintMeters(); });
})();
