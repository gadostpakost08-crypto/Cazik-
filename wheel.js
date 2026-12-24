"use strict";
// Индексы соответствуют списку призов на сервере. Сектор 0 смотрит на 12 часов.
const Wheel = (() => {
  const order = [8, 1, 4, 0, 6, 7, 2, 5, 3];
  const disc = (r, paint, more = "") => `<circle cx="0" cy="0" r="${r}" fill="${paint}" ${more}/>`;
  const line = (r, stroke, w, more = "") => disc(r, "none", `stroke="${stroke}" stroke-width="${w}" ${more}`);
  const each = (n, fn) => Array.from({ length: n }, (_, i) => fn(i)).join("");
  const stops = (a) => a.map((c, i) => `<stop offset="${i / (a.length - 1)}" stop-color="${c}"/>`).join("");
  const grad = (id, a, x1 = 0, y1 = 0, x2 = 0, y2 = 1) =>
    `<linearGradient id="${id}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}">${stops(a)}</linearGradient>`;
  const svg = (content, cls = "") =>
    `<svg viewBox="-380 -380 760 760" class="${cls}" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">${content}</svg>`;
  const rotate = (angle, what) => `<g transform="rotate(${angle})">${what}</g>`;
  const gold = ["#ae5c1a", "#fff6b8", "#f5c66c", "#8a3d0d", "#fdc573", "#fff5be", "#dfa34d", "#743005"];
  const suit = [
    "M0 16C-34 -5 -12 -24 0 -10C12 -24 34 -5 0 16Z",
    "M0 -18L13 0 0 18 -13 0Z",
    "M-8 16Q-2 9 -2 5C-20 18 -24 0 0 -18C24 0 20 18 2 5Q2 9 8 16Z",
    "M-7 16Q-2 10 -2 5C-13 17 -24 -4 -8 -5C-16 -21 16 -21 8 -5C24 -4 13 17 2 5Q2 10 7 16Z",
  ];
  const defs = `<defs>
    ${grad("alloy", gold, 0, 0.12, 1, 0.88)}
    ${grad("lip", ["#fff4bc", "#cb8831", "#72300b", "#9f5e1b", "#ffd270", "#74300e"])}
    ${grad("back", ["#fcd384", "#55230a", "#120804", "#743005", "#ffc15c", "#ffde92", "#9c4e15"], 1, 0, 0, 1)}
    ${grad("night", ["#1a1314", "#373034", "#151316", "#0d0c10", "#302427", "#0d0708"], 0, 0.2, 1, 0.1)}
    ${grad("wine", ["#530411", "#a40020", "#d21430", "#a0031c", "#57040c"], 0, 0.08, 1, 0.18)}
    ${grad("gift", ["#c7832b", "#ffe2a1", "#f2be5f", "#ffdc87", "#c77a29"], 0.15, 0, 0.93, 0.24)}
    ${grad("hand", ["#fffed1", "#ffdd84", "#98440d", "#f8a84c", "#fff7ba", "#cd833d"], 0, 0, 1, 0.2)}
    ${grad("stone", ["#ff7668", "#ef092d", "#820011", "#52030c"], 0, 0.1, 1, 0.9)}
    ${grad("ink", ["#fff6c2", "#fff0c5", "#eab367", "#ffefb3"])}
    <radialGradient id="rim"><stop stop-color="#490f0a"/><stop offset=".83" stop-color="#200d08"/><stop offset=".93" stop-color="#ad5317"/><stop offset=".99" stop-color="#66310e"/></radialGradient>
    <radialGradient id="fade"><stop stop-color="#000" stop-opacity=".75"/><stop offset=".59" stop-color="#110009" stop-opacity=".04"/><stop offset=".89" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#100003" stop-opacity=".48"/></radialGradient>
    <radialGradient id="light"><stop stop-color="#fff"/><stop offset=".3" stop-color="#fffbbb"/><stop offset=".58" stop-color="#ffc13f" stop-opacity=".48"/><stop offset="1" stop-color="#ff9c14" stop-opacity="0"/></radialGradient>
    <radialGradient id="center" cx=".3" cy=".1" r=".97"><stop stop-color="#413335"/><stop offset=".49" stop-color="#191114"/><stop offset="1" stop-color="#080507"/></radialGradient>
    <radialGradient id="glow" cx=".5" cy=".07" r=".95"><stop stop-color="#fff5d2" stop-opacity=".17"/><stop offset=".6" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#280007" stop-opacity=".18"/></radialGradient>
    <path id="wedge" d="M0 0 L-107.4 -295.05 A314 314 0 0 1 107.4 -295.05Z"/>
    <g id="box" fill="none" stroke="#53240f" stroke-width="5" stroke-linejoin="round">
      <path d="M-25 -6H25V23H-25Z M-30 -17H30V-6H-30Z M0 -16V22 M0 -17C-35 -15 -20 -49 0 -17C35 -15 20 -49 0 -17Z"/>
    </g>
    <g id="lamp">${disc(12, "#502008")}${disc(10, "url(#lip)")}${disc(22, "url(#light)", 'class="lamp"')}${disc(6, "#fffbd4")}</g>
    <g id="spike"><path d="M0 -317L4 -315 1.6 -63H-1.6L-4 -315Z" fill="url(#hand)" stroke="#512308" stroke-width="1"/>
      <circle cy="-304" r="6" fill="url(#alloy)" stroke="#5a2d0b" stroke-width="1.5"/></g>
    </defs>`;
  function sector(id, i, labels) {
    const gift = id >= 7;
    const fill = gift ? "gift" : i % 2 === 0 ? "wine" : "night";
    const orn = gift ? "#77401e" : "#ffce7a";
    const label = labels[id];
    const text = gift
      ? `<use href="#box" y="-231"/><text class="weight" y="-151" text-anchor="middle" fill="#401807">${label}</text>`
      : `<g class="number"><text y="-206" text-anchor="middle" fill="url(#ink)">${label.slice(0, -1)}<tspan font-size="42" dy="-3">%</tspan></text></g>
        <path d="${suit[i % 4]}" transform="translate(0 -160) scale(.87)" fill="${orn}" opacity=".87"/>`;
    return rotate(
      40 * i,
      `<use href="#wedge" fill="url(#${fill})"/>
      <path d="M-94 -287 Q0 -316 94 -287" fill="none" stroke="${orn}" stroke-width="1.5" opacity=".55"/>
      <path d="M-34 -111L0 -94 34 -111" fill="none" stroke="${orn}" opacity=".5" stroke-width="1.2"/>
      ${text}`,
    );
  }
  function html(labels) {
    const base = svg(
      defs +
        `<g transform="translate(0 8)">${disc(369, "url(#lip)")}${disc(365, "#4d1905")}</g>` +
        disc(371, "url(#alloy)") +
        line(367, "#ffdf9c", 2) +
        disc(363, "url(#back)") +
        disc(356, "#2d1107") +
        line(353, "url(#hand)", 4) +
        disc(349, "url(#rim)") +
        line(327, "#3a1005", 6) +
        each(36, (i) =>
          rotate(i * 10 + 5, `<use href="#lamp" y="-338" style="animation-delay:-${(i % 4) * 0.25}s"/>`),
        ) +
        disc(324, "url(#alloy)") +
        line(320, "#ffe9a0", 2) +
        disc(317, "#340e06"),
    );
    const rotor = svg(
      order.map((id, i) => sector(id, i, labels)).join("") +
        disc(314, "url(#fade)") +
        each(9, (i) => rotate(i * 40 - 20, '<use href="#spike"/>')) +
        line(314, "#753811", 2),
    );
    const cap = svg(
      disc(313, "url(#glow)") +
        line(315, "#240c08", 3) +
        `<g class="hub">${disc(99, "#331203")}${disc(95, "url(#alloy)")}${line(91, "#fff6ba", 2)}${disc(87, "#612807")}
       ${disc(83, "url(#center)")}${line(78, "url(#alloy)", 2)}${line(72, "#d19a58", 2, 'stroke-dasharray="1.5 6.04"')}
       <g fill="url(#ink)"><path d="M-43 -21L-20 -5 0 -34 20 -5 43 -21 31 18H-31Z M-30 23H30V30H-30Z"/>
       <circle r="5" cy="-39"/><circle r="4.5" cy="-25" cx="45"/><circle r="4.5" cy="-25" cx="-45"/></g>
       <path d="M0 -15L7 -4 0 9 -7 -4Z" fill="url(#stone)"/>
       <path d="M-19 42H-7M7 42H19" stroke="#c98e52" stroke-width="2"/>
       <path d="M0 37L4 42 0 47 -4 42Z" fill="#ffdb8b"/></g>
       <g id="needle">
       <path d="M-42 -340Q-46 -376 0 -377Q46 -376 42 -340Q39 -321 0 -278Q-39 -321 -42 -340Z" fill="url(#hand)" stroke="#613313" stroke-width="3"/>
       <path d="M-31 -344L-20 -365H20L31 -344 0 -296Z" fill="#691811" stroke="#ffdd9a" stroke-width="2.5"/>
       <path d="M-26 -342L-16 -361H16L26 -342 0 -303Z" fill="url(#stone)"/>
       <path d="M-26 -342L0 -333 26 -342 0 -303Z" fill="#49000a"/>
       <path d="M0 -333L26 -342 0 -303Z" fill="#ad0510"/>
       <path d="M-16 -361L0 -357 -26 -342Z" fill="#fff1c2"/>
       <path d="M-26 -342L0 -333 -4 -353Z" fill="#ff3e30"/></g>`,
      "cap",
    );
    return `<div class="device" aria-hidden="true">${base}<div id="rotor">${rotor}</div>${cap}
      <div class="gleam g1"></div><div class="gleam g2"></div></div>`;
  }
  function target(index, current = 0, jitter = 0) {
    const i = order.indexOf(index);
    if (i < 0) throw Error("invalid prize");
    const point = -40 * i + Math.max(-6, Math.min(6, jitter));
    return current + 1800 + ((((point - current) % 360) + 360) % 360);
  }
  async function spin(index, tick) {
    const r = document.getElementById("rotor");
    const n = document.getElementById("needle");
    if (!r) return;
    const start = Number(r.dataset.turn || 0);
    const end = target(index, start, Math.random() * 12 - 6);
    const reduced = matchMedia("(prefers-reduced-motion:reduce)").matches;
    const duration = reduced ? 160 : 4600;
    r.dataset.turn = String(end % 360);
    const finish = `rotate(${end}deg)`;
    r.style.transform = finish;
    if (!r.animate) return;
    const a = r.animate([{ transform: `rotate(${start}deg)` }, { transform: finish }], {
      duration,
      easing: "cubic-bezier(.15,.62,.12,1)",
    });
    let frame,
      last = 0;
    const update = () => {
      if (!a.effect || a.playState !== "running") return;
      const v = a.effect.getComputedTiming().progress;
      const boundary = Math.floor((start + (end - start) * v + 20) / 40);
      if (boundary !== last) {
        n.animate(
          [
            { transform: "rotate(0)" },
            { transform: "rotate(-9deg)", offset: 0.28 },
            { transform: "rotate(0)" },
          ],
          { duration: 104 },
        );
        if (v > 0.87) tick();
        last = boundary;
      }
      frame = requestAnimationFrame(update);
    };
    if (!reduced) frame = requestAnimationFrame(update);
    try {
      await a.finished;
    } catch {
    } finally {
      cancelAnimationFrame(frame);
    }
  }
  return { html, spin, target, order };
})();
if (typeof module !== "undefined") module.exports = Wheel;
