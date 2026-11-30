import { useCallback, useEffect, useRef } from 'react';
import { ChevronLeft, ChevronRight, X } from 'lucide-react';
import { imgProps, SIZES } from '../utils/images';

// Vollbild-Galerie (2026-10-05, Projektbilder). Wiederverwendbar:
//   <Lightbox items={[{ src, caption, badge }]} index={i} onIndex={setI} onClose={() => setI(null)} />
// Bedienung: Pfeiltasten / Knoepfe / Wischen zum Blaettern, Esc oder X zum Schliessen,
// Vorschaubilder unten zum Springen. Waehrend sie offen ist, scrollt die Seite nicht mit.
export default function Lightbox({ items, index, onIndex, onClose }) {
  const touchStart = useRef(null);
  const closeRef = useRef(null);
  const count = items.length;
  const item = items[index];

  const go = useCallback((step) => onIndex((index + step + count) % count), [index, count, onIndex]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'ArrowRight') go(1);
      if (e.key === 'ArrowLeft') go(-1);
    };
    window.addEventListener('keydown', onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = previous; };
  }, [go, onClose]);

  useEffect(() => { closeRef.current?.focus(); }, []);

  // Nachbarbilder vorladen, damit das Blaettern ohne Wartezeit klappt
  useEffect(() => {
    if (count < 2) return;
    [items[(index + 1) % count], items[(index - 1 + count) % count]].forEach(n => { if (n) new Image().src = n.src; });
  }, [index, count, items]);

  if (!item) return null;

  const onTouchStart = (e) => { touchStart.current = e.touches[0].clientX; };
  const onTouchEnd = (e) => {
    if (touchStart.current === null) return;
    const dx = e.changedTouches[0].clientX - touchStart.current;
    touchStart.current = null;
    if (Math.abs(dx) > 50 && count > 1) go(dx < 0 ? 1 : -1);
  };

  const navBtn = 'absolute top-1/2 -translate-y-1/2 rounded-full bg-black/50 p-2 text-white hover:bg-black/80 focus:outline-none focus:ring-2 focus:ring-fp-cyan';

  return (
    <div role="dialog" aria-modal="true" aria-label="Bild in Vollansicht"
      className="fixed inset-0 z-[70] flex flex-col bg-black" onClick={onClose}>
      <div className="flex items-center justify-between px-4 py-3 text-sm text-white/70" onClick={e => e.stopPropagation()}>
        <span>{count > 1 ? `${index + 1} / ${count}` : ''}</span>
        <button ref={closeRef} type="button" onClick={onClose} title="Schließen (Esc)"
          className="rounded-full p-2 text-white hover:bg-white/10 focus:outline-none focus:ring-2 focus:ring-fp-cyan">
          <X className="h-6 w-6" />
        </button>
      </div>

      <div className="relative flex min-h-0 flex-1 items-center justify-center px-2 sm:px-14"
        onTouchStart={onTouchStart} onTouchEnd={onTouchEnd}>
        <img {...imgProps(item.src, '100vw', { lazy: false })} alt={item.caption || ''} onClick={e => e.stopPropagation()}
          className="max-h-full max-w-full select-none object-contain" draggable={false} />
        {count > 1 && (
          <>
            <button type="button" title="Vorheriges Bild (←)" onClick={e => { e.stopPropagation(); go(-1); }} className={`${navBtn} left-2`}>
              <ChevronLeft className="h-7 w-7" />
            </button>
            <button type="button" title="Nächstes Bild (→)" onClick={e => { e.stopPropagation(); go(1); }} className={`${navBtn} right-2`}>
              <ChevronRight className="h-7 w-7" />
            </button>
          </>
        )}
      </div>

      <div className="px-4 pb-3 pt-2 text-center" onClick={e => e.stopPropagation()}>
        {(item.caption || item.badge) && (
          <p className="text-sm text-white/90">
            {item.caption}
            {item.badge && <span className="ml-2 rounded-full bg-white/10 px-2 py-0.5 text-xs text-white/70">{item.badge}</span>}
          </p>
        )}
        {count > 1 && (
          <div className="mt-3 flex justify-center gap-2 overflow-x-auto pb-1">
            {items.map((it, i) => (
              <button key={`${it.src}-${i}`} type="button" onClick={() => onIndex(i)} title={it.caption || `Bild ${i + 1}`}
                className={`h-12 w-16 flex-shrink-0 overflow-hidden rounded border-2 ${i === index ? 'border-fp-cyan' : 'border-transparent opacity-60 hover:opacity-100'}`}>
                <img {...imgProps(it.src, SIZES.thumb)} alt="" className="h-full w-full object-cover" />
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
