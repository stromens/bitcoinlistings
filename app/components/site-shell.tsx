import { Header } from '@/components/header'
import { SiteFooter } from '@/components/site-footer'
import { getT } from '@/lib/i18n/get-locale'
import { isProdRequest } from '@/lib/site-host-server'

export function SiteShell({ children }: { children: React.ReactNode }) {
  const { t } = getT()
  return (
    <div className="min-h-screen bg-background flex flex-col overflow-x-hidden">
      {isProdRequest() ? null : (
        <div className="w-full bg-foreground text-background text-center text-xs sm:text-sm py-2 px-3">
          {t('testBanner')}
        </div>
      )}
      <Header />
      <main className="flex-1 min-w-0">{children}</main>
      <SiteFooter />
      <script
        dangerouslySetInnerHTML={{
          __html: `document.addEventListener('error',function(e){var t=e.target;if(!t||t.tagName!=='IMG')return;var c=(t.getAttribute('data-fb')||'').split('|').filter(Boolean);if(c.length){t.setAttribute('data-fb',c.slice(1).join('|'));t.src=c[0];return;}if(t.hasAttribute('data-ph')){t.removeAttribute('data-ph');t.setAttribute('data-ph-done','');t.alt='';var ph=document.createElement('span');ph.setAttribute('aria-hidden','true');ph.setAttribute('data-img-placeholder','');ph.style.cssText='position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;background:#f5f5f4;color:#a8a29e;pointer-events:none';ph.innerHTML='<svg viewBox="0 0 24 24" width="40" height="40" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/></svg>';var par=t.parentElement;if(par&&getComputedStyle(par).position==='static')par.style.position='relative';t.style.setProperty('visibility','hidden');if(par)par.appendChild(ph);return;}var letter=t.getAttribute('data-letter');if(letter){var s=document.createElement('span');s.setAttribute('aria-hidden','true');s.className=t.className||'';var sz=parseInt(t.getAttribute('width')||t.getAttribute('height')||'16',10)||16;s.style.cssText='display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;width:'+sz+'px;height:'+sz+'px;border-radius:4px;background:#e7e5e4;color:#44403c;font-weight:600;font-size:'+Math.max(9,Math.round(sz*0.45))+'px;line-height:1;user-select:none';s.textContent=letter;t.replaceWith(s);return;}var card=t.closest('[data-home-mix] article[data-bl-product]');if(!card||t!==card.querySelector('img'))return;card.setAttribute('hidden','');card.style.setProperty('display','none','important');var wrap=card.parentElement;if(wrap&&wrap!==card.closest('[data-home-mix]')&&wrap.querySelectorAll('article[data-bl-product]').length<=1)wrap.style.setProperty('display','none','important');},true);`,
        }}
      />
    </div>
  )
}
