// Bitcoin Listings shop badge prototype: on a domain listed on bitcoinlistings.org, show a small
// high-contrast badge linking to that shop's bitcoinlistings.org page. No data leaves the browser.
(async () => {
  try {
    if (window.top !== window) return;
    const res = await fetch(chrome.runtime.getURL('shops.json'));
    const data = await res.json();
    const host = location.hostname.toLowerCase().replace(/\.$/, '');
    const parts = host.split('.');
    let hit = null;
    for (let i = 0; i < parts.length - 1 && !hit; i++) {
      const d = parts.slice(i).join('.');
      if (data.domains[d]) hit = data.domains[d];
    }
    if (!hit || document.getElementById('bls-shop-badge')) return;

    const url = (data.site || 'https://bitcoinlistings.org') + '/shop/' + encodeURIComponent(hit.slug);
    const a = document.createElement('a');
    a.id = 'bls-shop-badge';
    a.href = url;
    a.target = '_blank';
    a.rel = 'noopener';
    a.setAttribute('aria-label', (hit.name || host) + ' on bitcoinlistings.org');
    a.style.cssText = [
      'position:fixed', 'right:16px', 'bottom:16px', 'z-index:2147483647',
      'display:flex', 'align-items:center', 'gap:8px',
      'padding:9px 14px 9px 10px', 'border-radius:999px',
      'background:#0B0F19', 'color:#FFFFFF', 'border:2px solid #F7931A',
      'font:700 14px/1.2 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif',
      'text-decoration:none', 'box-shadow:0 4px 14px rgba(0,0,0,.35)', 'cursor:pointer'
    ].join(';');

    const dot = document.createElement('span');
    dot.textContent = '\u20BF';
    dot.style.cssText = 'display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:50%;background:#F7931A;color:#0B0F19;font-weight:800;font-size:16px;flex:none';
    a.appendChild(dot);

    const label = document.createElement('span');
    label.textContent = 'bitcoinlistings.org';
    label.style.cssText = 'color:#FFFFFF;white-space:nowrap';
    a.appendChild(label);

    if (hit.pay === 'lightning' || hit.pay === 'both') {
      const ln = document.createElement('span');
      ln.textContent = 'Lightning';
      ln.style.cssText = 'padding:3px 7px;border-radius:999px;background:#F5B000;color:#111111;font-size:12px;font-weight:800;white-space:nowrap';
      a.appendChild(ln);
    }
    if (hit.pay === 'onchain' || hit.pay === 'both') {
      const oc = document.createElement('span');
      oc.textContent = 'On-chain';
      oc.style.cssText = 'padding:3px 7px;border-radius:999px;background:#1E3A8A;color:#FFFFFF;font-size:12px;font-weight:800;white-space:nowrap';
      a.appendChild(oc);
    }

    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = '\u00d7';
    close.setAttribute('aria-label', 'Hide');
    close.style.cssText = 'margin-left:2px;border:0;background:transparent;color:#FFFFFF;font-size:18px;line-height:1;cursor:pointer;padding:0 2px';
    close.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); a.remove(); });
    a.appendChild(close);

    document.documentElement.appendChild(a);
  } catch (e) {
    /* ignore */
  }
})();
