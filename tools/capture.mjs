/* Captures d'écran du site, en vraie émulation d'appareil.
 *
 * Pourquoi cet outil existe : « chrome --headless --screenshot --window-size=390,844 »
 * ne rend PAS la page à 390 px. Chrome borne la fenêtre à 500 px de large et se
 * contente de recadrer l'image. On croit donc voir un téléphone, on voit un
 * écran de 500 px coupé — et on « corrige » des défauts qui n'existent pas.
 *
 * Ici, on passe par le protocole DevTools et Emulation.setDeviceMetricsOverride,
 * qui change vraiment la fenêtre d'affichage, le ratio de pixels et le mode
 * tactile. Node 24 fournit WebSocket en standard : aucune dépendance.
 *
 * Usage :
 *   node tools/capture.mjs --base http://127.0.0.1:8000 --out dossier \
 *        [--pages index.html,cours.html] [--profils mobile,pc] [--theme dark]
 */

import { mkdir, writeFile } from "node:fs/promises";
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

const PROFILS = {
  // Un téléphone courant, un petit téléphone, une tablette, un portable.
  mobile: { width: 390, height: 844, dsf: 3, mobile: true, nom: "mobile" },
  petit: { width: 320, height: 568, dsf: 2, mobile: true, nom: "petit-mobile" },
  tablette: { width: 820, height: 1180, dsf: 2, mobile: true, nom: "tablette" },
  pc: { width: 1280, height: 900, dsf: 1, mobile: false, nom: "pc" },
  large: { width: 1680, height: 1000, dsf: 1, mobile: false, nom: "grand-ecran" },
};

const CHROMES = [
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
];

function arg(nom, defaut) {
  const i = process.argv.indexOf("--" + nom);
  return i > 0 && process.argv[i + 1] ? process.argv[i + 1] : defaut;
}

function trouverChrome() {
  for (const c of CHROMES) if (existsSync(c)) return c;
  throw new Error("Aucun navigateur trouvé. Installez Chrome ou Edge.");
}

async function attendre(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

/** Petit client du protocole DevTools : envoie une commande, attend sa réponse. */
class CDP {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.attentes = new Map();
    this.evenements = new Map();
    ws.addEventListener("message", (ev) => {
      const m = JSON.parse(ev.data);
      if (m.id && this.attentes.has(m.id)) {
        const { ok, ko } = this.attentes.get(m.id);
        this.attentes.delete(m.id);
        m.error ? ko(new Error(m.error.message)) : ok(m.result);
      } else if (m.method && this.evenements.has(m.method)) {
        const liste = this.evenements.get(m.method);
        this.evenements.delete(m.method);
        liste.forEach((f) => f(m.params));
      }
    });
  }

  envoyer(method, params = {}) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((ok, ko) => {
      this.attentes.set(id, { ok, ko });
      setTimeout(() => {
        if (this.attentes.delete(id)) ko(new Error("délai dépassé : " + method));
      }, 30000);
    });
  }

  unEvenement(nom) {
    return new Promise((ok) => {
      if (!this.evenements.has(nom)) this.evenements.set(nom, []);
      this.evenements.get(nom).push(ok);
    });
  }
}

async function main() {
  const base = arg("base", "http://127.0.0.1:8000").replace(/\/$/, "");
  const out = arg("out", "captures");
  const theme = arg("theme", "");
  const pages = arg("pages", "index.html").split(",").map((x) => x.trim()).filter(Boolean);
  const profils = arg("profils", "mobile,pc").split(",").map((x) => x.trim());
  const entier = process.argv.includes("--entier");

  await mkdir(out, { recursive: true });
  const exe = trouverChrome();
  const port = 9222 + Math.floor(Math.random() * 500);
  const profil = path.join(process.env.TEMP || "/tmp", "nckl-capture-" + port);

  const chrome = spawn(exe, [
    "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
    "--hide-scrollbars", "--disable-extensions",
    "--remote-debugging-port=" + port, "--user-data-dir=" + profil, "about:blank",
  ], { stdio: "ignore" });

  // On attend que le port réponde, sans dormir au hasard.
  let version = null;
  for (let essai = 0; essai < 60 && !version; essai++) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/json/version`);
      version = await r.json();
    } catch { await attendre(250); }
  }
  if (!version) { chrome.kill(); throw new Error("le navigateur n'a pas démarré"); }

  const faites = [];
  try {
    for (const nomProfil of profils) {
      const p = PROFILS[nomProfil];
      if (!p) { console.error("profil inconnu : " + nomProfil); continue; }
      for (const page of pages) {
        const r = await fetch(`http://127.0.0.1:${port}/json/new?about:blank`,
                              { method: "PUT" });
        const cible = await r.json();
        const ws = new WebSocket(cible.webSocketDebuggerUrl);
        await new Promise((ok, ko) => {
          ws.addEventListener("open", ok, { once: true });
          ws.addEventListener("error", ko, { once: true });
        });
        const cdp = new CDP(ws);
        await cdp.envoyer("Page.enable");
        await cdp.envoyer("Runtime.enable");
        await cdp.envoyer("Emulation.setDeviceMetricsOverride", {
          width: p.width, height: p.height, deviceScaleFactor: p.dsf,
          mobile: p.mobile, screenWidth: p.width, screenHeight: p.height,
        });
        if (p.mobile) {
          await cdp.envoyer("Emulation.setTouchEmulationEnabled",
                            { enabled: true, maxTouchPoints: 5 });
        }
        if (theme) {
          await cdp.envoyer("Emulation.setEmulatedMedia", {
            features: [{ name: "prefers-color-scheme", value: theme }],
          });
        }
        const charge = cdp.unEvenement("Page.loadEventFired");
        await cdp.envoyer("Page.navigate", { url: `${base}/${page}` });
        await charge;
        await attendre(350);   // le temps que les scripts peignent les jauges

        // Mesure du débordement : la question qu'on se pose vraiment.
        const mesure = await cdp.envoyer("Runtime.evaluate", {
          expression: `JSON.stringify({
            vue: window.innerWidth,
            doc: document.documentElement.scrollWidth,
            hauteur: document.documentElement.scrollHeight,
            deborde: Array.from(document.querySelectorAll('*'))
              .filter(function (el) {
                var r = el.getBoundingClientRect();
                return r.width > window.innerWidth + 1 && el.scrollWidth <= el.clientWidth + 1;
              })
              .slice(0, 6)
              .map(function (el) {
                return el.tagName.toLowerCase() +
                  (el.className && el.className.baseVal === undefined && el.className
                    ? '.' + String(el.className).trim().split(/\\s+/).join('.') : '');
              })
          })`,
          returnByValue: true,
        });
        const info = JSON.parse(mesure.result.value);

        const shot = await cdp.envoyer("Page.captureScreenshot", {
          format: "png",
          captureBeyondViewport: entier,
          ...(entier ? {} : { clip: { x: 0, y: 0, width: p.width, height: p.height, scale: 1 } }),
        });
        const nom = `${page.replace(/[\/\\]/g, "_").replace(/\.html$/, "")}-${p.nom}.png`;
        await writeFile(path.join(out, nom), Buffer.from(shot.data, "base64"));
        faites.push({ nom, ...info, profil: p.nom });
        ws.close();
        await fetch(`http://127.0.0.1:${port}/json/close/${cible.id}`);
      }
    }
  } finally {
    chrome.kill();
  }

  console.log("");
  for (const f of faites) {
    const souci = f.doc > f.vue + 1 ? `  DÉBORDE de ${f.doc - f.vue}px` : "";
    console.log(`${f.nom.padEnd(44)} vue ${String(f.vue).padStart(4)}px · `
      + `doc ${String(f.doc).padStart(4)}px · haut ${String(f.hauteur).padStart(5)}px${souci}`);
    if (f.deborde.length) console.log("    coupables : " + f.deborde.join(", "));
  }
  const mauvais = faites.filter((f) => f.doc > f.vue + 1);
  console.log(`\n${faites.length} capture(s), ${mauvais.length} page(s) qui débordent.`);
  process.exit(mauvais.length ? 1 : 0);
}

main().catch((e) => { console.error(e.message); process.exit(2); });
