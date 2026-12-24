// Проверка геометрии и соответствия секторов без браузера и сети.
const assert = require("node:assert/strict");
const wheel = require("./public/wheel.js");
const labels = ["10%", "15%", "20%", "25%", "30%", "40%", "50%", "0,5 г", "1 г"];
assert.deepStrictEqual([...wheel.order].sort(), [0, 1, 2, 3, 4, 5, 6, 7, 8]);
const html = wheel.html(labels);
assert.equal((html.match(/href="#wedge"/g) || []).length, 9);
assert(!html.includes("undefined"));
assert(!html.includes("NaN"));
let samples = 0;
for (let from = 0; from < 360; from += 5) {
  for (let p = 0; p < 9; p++)
    for (let jitter of [-6, 0, 6]) {
      const final = wheel.target(p, from, jitter);
      const index = (Math.round((360 - (final % 360)) / 40) + 9) % 9;
      assert.equal(wheel.order[index], p);
      assert.ok(final - from >= 1800 && final - from < 2160);
      samples++;
    }
}
assert.throws(() => wheel.target(9));
console.log("Проверены все 9 секторов. Вариантов остановки: " + samples);
