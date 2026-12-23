// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Freeze view (GitHub #299, ultrasliver259-ux): one remembered on/off switch for the car showroom's 3D views (Mod
// shop, Police & emergency, the View in 3D dialog for a vehicle), kept in this browser's localStorage. While it is
// on, a view's turntable and flashing light bars stop redrawing every frame, which saves the processor on a slow
// computer; a change (paint, part, camera button, resize) is still drawn once. The pick is read by viewer3d.js
// (Showroom.freeze) and by the page (ui/app.js) for the button's label and pressed state.
// The page (app.js) reads it as window.SGFreeze3D; the tests read it with require().
(() => {
  const KEY = 'sg-3d-freeze';
  const get = (store, k) => { try { return store ? store.getItem(k) : null; } catch { return null; } };
  const put = (store, k, v) => { try { if (store) store.setItem(k, v); } catch { /* storage off or full: this page only */ } };
  const drop = (store, k) => { try { if (store) store.removeItem(k); } catch { /* storage off */ } };
  const envOf = env => env || (typeof globalThis !== 'undefined' ? globalThis : {});
  const storeOf = env => { try { return envOf(env).localStorage || null; } catch { return null; } };

  // the remembered pick: on by default only once the player has turned it on (off suits everyone until then)
  function picked(store = storeOf()) { return get(store, KEY) === '1'; }
  function choose(on, store = storeOf()) {
    const v = !!on;
    if (v) put(store, KEY, '1'); else drop(store, KEY);
    return v;
  }
  const api = {KEY, picked, choose};
  if (typeof window !== 'undefined') window.SGFreeze3D = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
