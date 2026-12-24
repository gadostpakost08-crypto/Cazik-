"use strict";
window.club = (() => {
  const tg = window.Telegram?.WebApp;
  try {
    tg?.ready();
    tg?.expand();
    if (tg?.isVersionAtLeast("6.9")) {
      tg.setBackgroundColor("#11090b");
      tg.setHeaderColor("#11090b");
    }
    if (tg?.isVersionAtLeast("7.10")) tg.disableVerticalSwipes();
    if (tg?.isVersionAtLeast("7.7")) tg.setBottomBarColor?.("#11090b");
  } catch {}
  async function api(action, data = {}) {
    if (!tg?.initData) throw new Error("Откройте «Казино» через кнопку в Telegram.");
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 14000);
    let answer;
    try {
      const res = await fetch("/api/" + action, {
        method: "POST",
        body: JSON.stringify({ ...data, init: tg.initData }),
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        signal: controller.signal,
      });
      answer = await res.json();
    } catch {
      throw Error("Нет ответа от сервера. Проверьте соединение и обновите данные.");
    } finally {
      clearTimeout(timer);
    }
    if (answer.error) throw Object.assign(new Error(answer.error), { reason: answer.reason });
    return answer;
  }
  let backFn;
  return {
    api,
    demo: false,
    available: !!tg?.initData,
    vibrate(type = "light") {
      try {
        if (!tg?.isVersionAtLeast("6.1")) return;
        if (type === "win") tg.HapticFeedback.notificationOccurred("success");
        else if (type === "tick") tg.HapticFeedback.selectionChanged();
        else tg.HapticFeedback.impactOccurred(type);
      } catch {}
    },
    back(fn) {
      try {
        if (!tg?.isVersionAtLeast("6.1")) return;
        if (backFn) tg.BackButton.offClick(backFn);
        backFn = fn;
        if (fn) {
          tg.BackButton.onClick(fn);
          tg.BackButton.show();
        } else tg.BackButton.hide();
      } catch {}
    },
  };
})();
