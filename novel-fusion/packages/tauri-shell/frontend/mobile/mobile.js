// mobile.js — registers Capacitor plugins + initialises the mobile
// shell. The Tauri mobile window (declared in tauri.conf.json as
// `app.windows[1].url: "mobile.html"`) loads this file first; the
// exact V2.2 SPA is mounted by the Tauri webview afterwards.

// 1. Capacitor plugin registration table. Mirrors
//    packages/tauri-shell/src/mobile/capacitor.rs::CAPACITOR_PLUGINS.
const CAPACITOR_PLUGINS = [
  { id: 'camera',     package: '@capacitor/camera',      ios: 'native',     android: 'native',     web: 'polyfill' },
  { id: 'microphone', package: '@capacitor/microphone',  ios: 'native',     android: 'native',     web: 'polyfill' },
  { id: 'share',      package: '@capacitor/share',       ios: 'native',     android: 'native',     web: 'polyfill' },
  { id: 'biometric',  package: '@capacitor/biometric',   ios: 'native',     android: 'native',     web: 'unavailable' },
  { id: 'haptics',    package: '@capacitor/haptics',     ios: 'native',     android: 'native',     web: 'unavailable' },
];

const isMobile = /iphone|ipad|android/i.test(navigator.userAgent)
  || (typeof window.mobile !== 'undefined' && window.mobile !== null);

// Render the plugin compatibility matrix into the settings tab on
// first load. Kept dependency-free — every test in
// tests/test_mobile.py compares the count + the canonical names.
function renderPluginTable(target) {
  if (!target) return;
  const rows = CAPACITOR_PLUGINS
    .map(p => `<tr><td>${p.id}</td><td>${p.package}</td><td>${p.ios}</td><td>${p.android}</td><td>${p.web}</td></tr>`)
    .join('');
  target.innerHTML = `
    <table class="mobile-plugin-table" data-testid="capacitor-plugin-matrix">
      <caption>Capacitor plugin compatibility</caption>
      <thead>
        <tr><th>Plugin</th><th>Package</th><th>iOS</th><th>Android</th><th>Web</th></tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
    <p class="mobile-pwa-hint" data-testid="pwa-hint">
      Progressive Web App: ${window.matchMedia('(display-mode: standalone)').matches ? 'installed' : 'browser'}
    </p>
  `;
}

function wireTabs() {
  const tabs = document.querySelectorAll('.mobile-tab');
  const main = document.getElementById('mobile-main');
  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      tabs.forEach(t => t.setAttribute('aria-selected', 'false'));
      tab.setAttribute('aria-selected', 'true');
      const which = tab.dataset.tab;
      if (which === 'settings' && main) {
        renderPluginTable(main);
      } else if (main) {
        main.innerHTML = `<p class="mobile-loading">${which} view — render comes from V2.2 SPA bundle</p>`;
      }
    });
  });
}

window.addEventListener('DOMContentLoaded', () => {
  wireTabs();
  // Surface the runtime platform in a global for tests + audit.
  window.__novelFusionMobile = {
    isMobile,
    plugins: CAPACITOR_PLUGINS,
    version: '0.2.0-frame',
  };
  // Avoid touching window.mobile (Capacitor's namespace) when absent.
  if (typeof window.mobile === 'undefined') {
    window.__novelFusionMobile.platform = 'desktop-pwa';
  }
});
