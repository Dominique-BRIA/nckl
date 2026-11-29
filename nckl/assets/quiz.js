/* NCKL — déroulement des exercices (lot 3 côté écran).
 * Les questions viennent de exercices.js, engendrées depuis le graphe.
 * Chaque réponse est un fait daté empilé par progress.js.
 */
(function () {
  "use strict";

  var D = window.NCKL_DATA || {};
  var EX = window.NCKL_EXERCISES || [];
  var P = window.NCKLProgress;

  function byId(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  /** Choisit les questions : d'abord les notions à revoir, puis les nouvelles. */
  function pick(count, filter) {
    var order = P.queue();
    var rank = {};
    order.forEach(function (id, i) { rank[id] = i; });
    var pool = EX.filter(function (q) {
      if (filter && !filter(q)) return false;
      // jamais une question dont une notion reste bloquée par ses prérequis
      return q.notions.every(function (n) { return P.ready(n); });
    });
    pool.sort(function (a, b) {
      var ra = Math.min.apply(null, a.notions.map(function (n) {
        return rank[n] === undefined ? 9999 : rank[n];
      }));
      var rb = Math.min.apply(null, b.notions.map(function (n) {
        return rank[n] === undefined ? 9999 : rank[n];
      }));
      if (ra !== rb) return ra - rb;
      return a.id < b.id ? -1 : 1;
    });
    return pool.slice(0, count);
  }

  function notionLink(id) {
    var a = el("a", null, (D.names || {})[id] || id);
    a.href = D.base + "n/" + id + ".html";
    return a;
  }

  function renderOne(q, onDone) {
    var box = el("div", "exo");
    box.setAttribute("data-exo", q.id);
    var kind = el("div", "small muted", q.kind);
    box.appendChild(kind);
    box.appendChild(el("p", "q", q.prompt));
    if (q.hint) box.appendChild(el("p", "why", q.hint));

    var choices = el("div", "choices");
    var answered = false;
    q.choices.forEach(function (c) {
      var b = el("button", "choice", c.text);
      b.type = "button";
      b.addEventListener("click", function () {
        if (answered) return;
        answered = true;
        var all = choices.querySelectorAll("button");
        for (var i = 0; i < all.length; i++) all[i].disabled = true;
        q.choices.forEach(function (cc, j) {
          if (cc.correct) all[j].classList.add("right");
        });
        if (!c.correct) b.classList.add("wrong");

        P.record({ type: "answer", ex: q.id, kind: q.kind, notions: q.notions, ok: !!c.correct });

        var v = el("p", "verdict");
        var strong = el("b", null, c.correct ? "Juste." : "Faux.");
        v.appendChild(strong);
        v.appendChild(document.createTextNode(" " + (q.why || "")));
        box.appendChild(v);

        if (q.notions.length) {
          var row = el("p", "why");
          row.appendChild(document.createTextNode("Revoir : "));
          q.notions.forEach(function (n, i) {
            if (i) row.appendChild(document.createTextNode(", "));
            row.appendChild(notionLink(n));
          });
          box.appendChild(row);
        }
        // Contrôle explicite : on peut reprendre la question. Le cours insiste
        // sur la tolérance au changement de décision — « éviter les
        // perturbations associées à la difficulté de corriger ». La nouvelle
        // tentative est enregistrée comme telle : on ne réécrit pas le passé.
        var again = el("p", "again");
        var rb = el("button", "ghost", "Reprendre cette question");
        rb.type = "button";
        rb.addEventListener("click", function () {
          var frais = renderOne(q, onDone);
          box.replaceWith(frais);
          var first = frais.querySelector("button.choice");
          if (first) first.focus();
        });
        again.appendChild(rb);
        box.appendChild(again);

        P.paintMeters();
        if (onDone) onDone(!!c.correct);
      });
      choices.appendChild(b);
    });
    box.appendChild(choices);
    return box;
  }

  function startSession(host, count, filter) {
    host.innerHTML = "";
    var questions = pick(count, filter);
    if (!questions.length) {
      var n = el("div", "notice gap");
      n.textContent = "Aucune question disponible : toutes les notions accessibles demandent "
        + "des prérequis qui ne sont pas encore acquis, ou le corpus n'en propose pas pour ce filtre.";
      host.appendChild(n);
      return;
    }
    var done = 0, good = 0;
    var score = el("div", "sub");
    score.textContent = questions.length + " question(s).";
    host.appendChild(score);
    questions.forEach(function (q) {
      var compte = {};
      host.appendChild(renderOne(q, function (ok) {
        if (compte[q.id]) return;   // une reprise ne regonfle pas le score affiché
        compte[q.id] = 1;
        done++;
        if (ok) good++;
        score.textContent = done + " / " + questions.length + " — " + good + " juste(s).";
        if (done === questions.length) {
          var end = el("div", "notice");
          end.textContent = "Série terminée : " + good + " sur " + questions.length + ".";
          host.appendChild(end);
        }
      }));
    });
  }

  window.NCKLQuiz = { pick: pick, renderOne: renderOne, start: startSession };

  document.addEventListener("DOMContentLoaded", function () {
    var host = byId("quiz");
    if (!host) return;
    var kindSel = byId("quiz-kind");
    var countSel = byId("quiz-count");
    var go = byId("quiz-go");

    function run() {
      var k = kindSel ? kindSel.value : "";
      var c = countSel ? parseInt(countSel.value, 10) : 10;
      startSession(host, c, k ? function (q) { return q.kind === k; } : null);
    }
    if (go) go.addEventListener("click", run);
    run();

    // Exercices d'une seule notion, sur sa fiche.
    var one = byId("quiz-notion");
    if (one) {
      var id = one.getAttribute("data-notion");
      startSession(one, 5, function (q) { return q.notions.indexOf(id) >= 0; });
    }
  });
})();
