/* Uma tela da transmissão. O nome do canal, a corrida e os lugares chegam do OnTrack, no arquivo ajustes.js. */
"use strict";

const SCREEN = document.documentElement.dataset.tela, POSTER = SCREEN === "inicio" || SCREEN === "volto" || SCREEN === "fim";
const IN_OBS = !!window.obsstudio, still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const PHRASES = {
  inicio: ["Aquecendo os pneus no zigue-zague", "Dando aquela olhada no setup dos rápidos", "Ajustando o FOV pela 47ª vez", "Abrindo o radinho com o engenheiro", "Centralizando o volante (de novo)"],
  volto: ["Procurando o quarto pneu do pit stop", "Kimi foi pro iate. Já volta.", "Pegando a cadeira de praia do Alonso", "Fazendo pit stop em 1,8 segundo", "Copy, we are checking. Continuamos checando."],
  fim: ["Até a próxima corrida"],
}[SCREEN];
const COLORS = { inicio: "#e10600", volto: "#ffd21f" };

/* 8 x 8: uma caneca de café (B: louça, C: café) e a fumaça, que sobe */
const MUG = ["........", "........", "........", "CCCCCC..", "BBBBBBB.", "BBBBBB.B", "BBBBBBB.", ".BBBB..."];
const STEAM = [["1,2", "2,1", "1,0", "4,1", "3,0"], ["2,2", "1,1", "4,2", "3,1", "4,0"], ["1,2", "1,1", "2,0", "3,2", "4,1"], ["2,2", "2,1", "4,2", "4,1", "3,0"]];

const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const $ = q => document.querySelector(q);
const write = (q, text) => { const e = $(q); if (e && e.textContent !== text) e.textContent = text; };

/* As casas que se desfazem, como no logo: cada coluna menor que a anterior. `side`: 1 para a direita, -1 para a esquerda */
const dissolve = (cell, rows, sizes, side) => sizes.map((k, c) => Array.from({ length: rows }, (_, r) => {
  if ((c + r) % 2) return "";
  const size = cell * k, mid = side * (c + .5) * cell;
  return `<i style="left:${mid - size / 2}px;top:${(r + .5) * cell - size / 2}px;width:${size}px;height:${size}px;opacity:${(1 - c * .11).toFixed(2)}"></i>`;
}).join("")).join("");

const COLUMN = `<div class="coluna"><div class="n canal"></div><h3 class="n"></h3><div class="n relogio"></div><div class="frase"></div></div>`;
const FIELD = `<div class="chao"></div><div class="campo">${dissolve(120, 12, [.85, .62, .4], -1)}</div>`;
const CAMERA = `<div class="camera"><div class="borda"></div></div>`;
const PARTS = {
  inicio: `${FIELD}<div class="figura"><div class="aro"><img alt="" src="aro-ontrack.png">${
    Array.from({ length: 10 }, (_, i) => `<b style="left:${(364.7 + 32.55 * i) / 10.24}%;top:${333.2 / 10.24}%"></b>`).join("")}</div></div>${COLUMN}`,
  pista: `<div class="camera"><div class="borda"></div><div class="nome"><span class="n canal"></span><div class="casas">${
    dissolve(18, 4, [.85, .7, .56, .43, .31], 1)}</div></div></div>
    <div class="rodape"><span class="n canal" hidden></span><div class="corrida"></div><span class="horas"></span></div>`,
  volto: `${FIELD}<div class="figura"><div class="painel">${"<i></i>".repeat(64)}</div></div>${COLUMN}`,
  conversa: `${CAMERA}<div class="assunto"><div class="n">Papo com o chat</div><div class="casas">${dissolve(44, 4, [1, .85, .7, .56, .43, .31, .22], 1)}</div></div>
    <div class="rodape"><span class="n canal"></span><span class="horas"></span></div>`,
  // Casas de 160 px, que também se desfazem para a esquerda
  fim: `<div class="chao"></div><div class="xadrez">${Array.from({ length: 9 * 11 }, (_, i) => (i % 11 + Math.floor(i / 11)) % 2 ? "" :
    `<i data-c="${i % 11}" data-r="${Math.floor(i / 11)}" style="left:${i % 11 * 160}px;top:${Math.floor(i / 11) * 160}px;width:160px;height:160px"></i>`).join("")}${
    dissolve(160, 9, [.72, .42], -1)}</div>${COLUMN}`,
};
document.body.innerHTML = PARTS[SCREEN] + `<div class="troca">${Array.from({ length: 17 * 9 }, (_, i) =>
  `<i style="left:${i % 17 * 160 - 80}px;top:${Math.floor(i / 17) * 160}px;background:${(i % 17 + Math.floor(i / 17)) % 2 ? "#0d0f13" : i % 17 % 5 ? "#1a1e26" : "#e10600"}"></i>`).join("")}</div>`;

const lights = document.querySelectorAll(".aro b"), leds = document.querySelectorAll(".painel i"), squares = document.querySelectorAll("[data-c]");
const blocks = [...document.querySelectorAll(".troca i")];
let state = { canal: "", corrida: [], contagem: 5, camera: true, chat: true, rodape: true, lugares: {} };
let onAir = 0, before = performance.now(), last = "";     // há quantos segundos esta tela está no ar

/* ---------- o que chega do OnTrack ---------- */

function ajustes(news) {
  if (JSON.stringify(news) === last) return;
  last = JSON.stringify(news);
  state = { ...state, ...news };
  for (const e of document.querySelectorAll(".canal")) e.textContent = state.canal;
  const places = state.lugares[SCREEN] || {}, camera = $(".camera");
  if (camera && places.camera) put(camera, places.camera);
  if (SCREEN === "pista") {
    camera.hidden = !state.camera;
    $(".nome").hidden = !state.canal;
    $(".rodape").hidden = !state.rodape;
    $(".rodape .canal").hidden = state.camera;             // com a câmera, o nome já está na moldura dela
    $(".corrida").replaceChildren(...state.corrida.map(text => Object.assign(document.createElement("span"), { textContent: text })));
  }
  if (!IN_OBS) example(places);
  tick();
}

const put = (e, [x, y, w, h]) => Object.assign(e.style, { left: `${x}px`, top: `${y}px`, width: `${w}px`, height: `${h}px` });

function reread() {
  const script = document.createElement("script");
  script.src = `ajustes.js?${Date.now()}`;
  script.onload = script.onerror = () => script.remove();
  document.head.append(script);
}

/* ---------- a tela ---------- */

function enter() {
  onAir = 0;
  before = performance.now();
  reread();
  tick();
  uncover();
}

function sweep(from, to, delay, easing) {
  blocks.forEach((b, i) => {
    b.getAnimations().forEach(a => a.cancel());
    b.style.transform = `scale(${to})`;
    if (!still) b.animate([{ transform: `scale(${from})` }, { transform: `scale(${to})` }], { duration: 220, delay: delay + i % 17 * 22, easing, fill: "backwards" });
  });
}

let covered = 0;
function uncover() {
  clearTimeout(covered);
  sweep(1, 0, 90, "ease-in");
}

/* O OnTrack avisa antes de trocar: o quadriculado cobre a tela que sai, e a que entra descobre */
function leave() {
  if (still) return;
  sweep(0, 1, 0, "ease-out");
  clearTimeout(covered);
  covered = setTimeout(uncover, 1600);                    // a troca não aconteceu
}

function tick() {
  const now = performance.now(), date = new Date();
  onAir += (now - before) / 1000;
  before = now;
  write(".horas", `${date.getHours()}:${String(date.getMinutes()).padStart(2, "0")}`);
  if (POSTER) write(".frase", PHRASES[Math.floor(onAir / 6) % PHRASES.length]);
  if (COLORS[SCREEN]) document.body.style.setProperty("--campo", COLORS[SCREEN]);
  if (SCREEN === "inicio") start();
  if (SCREEN === "volto") away();
  if (SCREEN === "fim") finish();
}

function start() {
  const total = state.contagem * 60, left = Math.max(0, total - onAir), over = left <= 0;
  document.body.classList.toggle("largou", over);
  if (over) document.body.style.setProperty("--campo", "#3dd68c");
  write("h3", over ? "Pista liberada!" : "Já vai começar");
  write(".relogio", clock(Math.ceil(left)));
  // As luzes acendem aos poucos; com todas acesas, falta o último décimo da contagem
  const lit = Math.min(10, Math.floor((1 - left / total) * 11));
  lights.forEach((l, i) => l.classList.toggle("acesa", i < lit));
  if (!still) $(".aro").style.transform = `rotate(${(Math.sin(onAir * .5) * 5 + Math.sin(onAir * 1.3) * 1.5).toFixed(2)}deg)`;
}

function away() {
  write("h3", "Já volto");
  write(".relogio", clock(onAir));
  const steam = new Set(STEAM[still ? 0 : Math.floor(onAir * 2.5) % STEAM.length]);
  leds.forEach((l, i) => {
    const x = i % 8, y = i >> 3, c = MUG[y][x], color = c === "B" ? "#ffffff" : c === "C" ? "#c8641e" : steam.has(`${x},${y}`) ? "#6f86a8" : "";
    l.classList.toggle("acesa", !!color);
    if (color) l.style.setProperty("--led", color);
  });
}

function finish() {
  write("h3", "Valeu pela companhia");
  const t = still ? 0 : onAir;
  for (const q of squares) {                              // o pano balança: uma onda de luz e de altura
    const wave = Math.sin(q.dataset.c * .8 - t * 2.4 + q.dataset.r * .22);
    q.style.transform = `translateY(${(wave * 11).toFixed(1)}px)`;
    q.style.opacity = (.86 + wave * .14).toFixed(3);
  }
}

/* ---------- fora do OBS ---------- */

const TRACK = `<svg class="exemplo" viewBox="0 0 2560 1440" aria-hidden="true"><rect width="2560" height="1440" fill="#7fa3bd"/><path d="M0 700 500 610 1100 660 1800 590 2560 690V1440H0z" fill="#4d6b45"/>
  <path d="M1190 670h180L2300 1440H260z" fill="#4a4e55"/><path d="M1190 670 260 1440h-130L1180 670zM1370 670l930 770h130L1380 670z" fill="#d8d8d8"/></svg>`;
const DRIVER = `<svg class="exemplo" viewBox="0 0 160 90" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><rect width="160" height="90" fill="#39414f"/>
  <path d="M38 90c2-20 16-27 42-27s40 7 42 27z" fill="#222833"/><path d="M71 54h18v12c0 5-18 5-18 0z" fill="#8c95a8"/><ellipse cx="80" cy="41" rx="15.5" ry="19" fill="#a9b1c0"/>
  <path d="M63 40c-1-28 35-28 34 0-3-9-9-13-17-13s-14 4-17 13z" fill="#222833"/><path d="M61 42c-2-32 40-32 38 0" fill="none" stroke="#0d0f13" stroke-width="3.4"/>
  <rect x="57.500" y="37" width="7" height="14" rx="3" fill="#e10600"/><rect x="95.500" y="37" width="7" height="14" rx="3" fill="#e10600"/></svg>`;
const TALK = [["rafa_gt3", "boa noite, pessoal"], ["ju_apex", "cheguei! que pista é hoje?"], ["PneuFrio", "essa pista de noite é bonita demais"], ["boxboxbox", "BOX BOX BOX"],
  ["marcelo.sim", "qual a força que você usa nessa base?"], ["tia_do_kart", "olha o volante girando kkkk"], ["rafa_gt3", "freou tarde mas deu"], ["ju_apex", "salve de Curitiba"]];

function example(places) {
  if (!$(".exemplo") && $(".camera")) {
    if (SCREEN === "pista") document.body.insertAdjacentHTML("afterbegin", TRACK);
    $(".camera").insertAdjacentHTML("afterbegin", DRIVER);
  }
  if (!$(".conversa-exemplo")) $(".troca").insertAdjacentHTML("beforebegin", `<div class="conversa-exemplo">${TALK.map(([n, t]) => `<p><b>${n}</b>${t}</p>`).join("")}</div>`);
  $(".conversa-exemplo").hidden = !state.chat || !places.chat;
  if (places.chat) put($(".conversa-exemplo"), places.chat);
}

/* ---------- */

const fit = () => { document.body.style.transform = `scale(${innerWidth / 2560})`; };
addEventListener("resize", fit);
addEventListener("obsSourceActiveChanged", e => { if (e.detail.active) enter(); });
addEventListener("ontrackSair", leave);
addEventListener("obsStreamingStarted", () => { if (SCREEN === "inicio") onAir = 0; });          // a contagem vale para quem está assistindo
fit();
enter();
setInterval(reread, 1000);
setInterval(tick, SCREEN === "pista" || SCREEN === "conversa" ? 1000 : 33);         // nas duas do jogo só o relógio anda
