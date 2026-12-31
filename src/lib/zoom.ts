// Click a picture to enlarge it, click again to shrink it. The panorama of the house and pictures that only decorate or link stay as they are.
const wants = (t: EventTarget | null) => {
  const img = t instanceof Element ? t.closest<HTMLImageElement>('main img') : null;
  return img && !img.matches('.paw, .house img, [src^="/img/"], .shelf img, #grid img') ? img : null;
};
const box = document.createElement('dialog');
box.className = 'zoom'; box.setAttribute('aria-label', 'Enlarged picture');
document.body.append(box);
box.addEventListener('click', () => box.close());
box.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); box.close(); } });
function open(img: HTMLImageElement) {
  const big = new Image(), text = document.createElement('p');
  big.src = img.currentSrc || img.src; big.alt = img.alt; text.textContent = img.dataset.caption ?? img.alt;
  big.classList.toggle('paper', !!img.closest('.art'));   // drawings keep the paper they are shown on
  const w = img.naturalWidth || +img.getAttribute('width')!, h = img.naturalHeight || +img.getAttribute('height')!;
  big.width = w; big.height = h; big.style.setProperty('--w', String(w)); big.style.setProperty('--r', String(w / h));
  box.replaceChildren(big, text); box.showModal();
}
document.addEventListener('click', (e) => {
  if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const img = wants(e.target); if (img) { e.preventDefault(); open(img); }
});
document.addEventListener('keydown', (e) => { const img = e.key === 'Enter' || e.key === ' ' ? wants(e.target) : null; if (img) { e.preventDefault(); open(img); } });
// Pictures can be reached with the keyboard too, also the ones a search adds later.
const ready = (root: ParentNode) => { for (const img of root.querySelectorAll<HTMLImageElement>('img')) if (wants(img)) { img.tabIndex = 0; img.setAttribute('role', 'button'); img.classList.add('zooms'); } };
ready(document);
new MutationObserver((all) => { for (const m of all) for (const n of m.addedNodes) if (n instanceof Element) ready(n); }).observe(document.querySelector('main')!, { childList: true, subtree: true });
