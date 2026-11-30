import { useContext, useEffect, useRef, useState } from 'react';
import { Image as ImageIcon, Upload, Pencil, Trash2, Check, X, Lock, Globe } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import Lightbox from '../components/Lightbox';
import { uploadImage } from '../CloudComponents/uploadImage';
import { apiRequest, errorText } from '../utils/apiRequest';
import { imgProps, SIZES } from '../utils/images';

// Projektbilder mit Bildunterschrift + Vollbild-Galerie (2026-10-05).
// Jedes Bild ist entweder 🌍 oeffentlich (Plakat-Ansicht) oder 🔒 nur fuers Team.
// Neue Bilder starten "nur Team" -- ein Lageplan oder Fotos vom Drehort verraten sonst,
// wo wann teure Technik steht (Begruendung: CREWKIT_PROJEKTAUFBAU.md 8.2).
// Der Server schickt Aussenstehenden ohnehin nur die oeffentlichen Bilder.

export const CAPTION_SUGGESTIONS = ['Behind the Scenes', 'Moodboard', 'Storyboard', 'Set', 'Kostüm', 'Maske', 'Szenenbild', 'Teamfoto', 'Drehort', 'Lageplan'];
// Bei diesen Vorschlaegen raten wir zu "nur Team"
const INTERNAL_HINT = ['Drehort', 'Lageplan'];
const field = 'rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan';

function CaptionInput({ value, onChange, onPick, autoFocus }) {
  return (
    <div className="space-y-2">
      <input value={value} maxLength={80} onChange={e => onChange(e.target.value)} autoFocus={autoFocus}
        placeholder="Bildunterschrift, z. B. Behind the Scenes" className={`${field} w-full`} aria-label="Bildunterschrift" />
      <div className="flex flex-wrap gap-1.5">
        {CAPTION_SUGGESTIONS.map(s => (
          <button key={s} type="button" onClick={() => onPick(s)}
            className={`rounded-full border px-2 py-0.5 text-xs ${value === s ? 'border-fp-cyan bg-fp-cyan/20 text-fp-cyan' : 'border-fp-silver/20 text-fp-silver/60 hover:text-fp-cyan'}`}>{s}</button>
        ))}
      </div>
    </div>
  );
}

function VisibilityToggle({ isPublic, onChange }) {
  return (
    <div className="inline-flex overflow-hidden rounded-lg border border-fp-cyan/30 text-xs" role="group" aria-label="Wer sieht das Bild?">
      <button type="button" onClick={() => onChange(false)}
        className={`flex items-center gap-1 px-2.5 py-1.5 ${!isPublic ? 'bg-fp-cyan text-fp-dark font-medium' : 'text-fp-silver/70'}`}>
        <Lock className="h-3 w-3" /> Nur Team
      </button>
      <button type="button" onClick={() => onChange(true)}
        className={`flex items-center gap-1 px-2.5 py-1.5 ${isPublic ? 'bg-fp-cyan text-fp-dark font-medium' : 'text-fp-silver/70'}`}>
        <Globe className="h-3 w-3" /> Öffentlich
      </button>
    </div>
  );
}

// Dialog nach der Dateiauswahl: pro Bild Unterschrift + Sichtbarkeit, dann hochladen
function UploadDialog({ files, projectId, onDone, onCancel }) {
  const apiUrl = useContext(ApiUrlContext);
  const [drafts, setDrafts] = useState(() => files.map(f => ({ file: f, preview: URL.createObjectURL(f), caption: '', isPublic: false })));
  const [busy, setBusy] = useState(false);
  // Vorschau-Adressen erst beim Schliessen freigeben (nicht bei jeder Eingabe)
  const previews = useRef(drafts.map(d => d.preview));
  useEffect(() => () => previews.current.forEach(u => URL.revokeObjectURL(u)), []);

  const set = (i, patch) => setDrafts(ds => ds.map((d, j) => (j === i ? { ...d, ...patch } : d)));

  const submit = async () => {
    setBusy(true);
    const saved = [];
    for (const d of drafts) {
      try {
        const url = await uploadImage(apiUrl, d.file, 'project');
        const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/images`, 'POST',
          { image_url: url, caption: d.caption.trim() || null, is_public: d.isPublic });
        if (ok) saved.push(data); else toast.error(errorText(data, `„${d.file.name}“ konnte nicht gespeichert werden`));
      } catch (err) {
        toast.error(`${d.file.name}: ${err.message || 'Upload fehlgeschlagen'}`);
      }
    }
    setBusy(false);
    if (saved.length) toast.success(saved.length === 1 ? 'Bild hochgeladen' : `${saved.length} Bilder hochgeladen`);
    onDone(saved);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true" aria-label="Bilder hochladen">
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-xl border border-fp-cyan/30 bg-fp-dark-50 p-5">
        <h3 className="mb-1 text-lg font-semibold text-fp-silver">{drafts.length === 1 ? 'Bild hochladen' : `${drafts.length} Bilder hochladen`}</h3>
        <p className="mb-4 text-xs text-fp-silver/60">Gib jedem Bild eine Unterschrift und lege fest, wer es sieht. Beides kannst du später ändern.</p>
        <div className="space-y-5">
          {drafts.map((d, i) => (
            <div key={d.preview} className="flex flex-col gap-3 sm:flex-row">
              <img src={d.preview} alt="" className="h-28 w-full rounded-lg object-cover sm:w-36" />
              <div className="min-w-0 flex-1 space-y-2">
                <CaptionInput value={d.caption} autoFocus={i === 0} onChange={v => set(i, { caption: v })}
                  onPick={s => set(i, { caption: s, ...(INTERNAL_HINT.includes(s) ? { isPublic: false } : {}) })} />
                <VisibilityToggle isPublic={d.isPublic} onChange={v => set(i, { isPublic: v })} />
                {d.isPublic && INTERNAL_HINT.includes(d.caption) && (
                  <p className="text-xs text-fp-amber">Tipp: Drehort-Fotos und Lagepläne besser nur fürs Team – sie verraten, wo ihr dreht.</p>
                )}
              </div>
            </div>
          ))}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" onClick={onCancel} disabled={busy} className="rounded-lg border border-fp-silver/20 px-4 py-2 text-sm text-fp-silver/70">Abbrechen</button>
          <button type="button" onClick={submit} disabled={busy}
            className="inline-flex items-center gap-1 rounded-lg bg-fp-cyan px-4 py-2 text-sm font-semibold text-fp-dark disabled:opacity-50">
            <Upload className="h-4 w-4" /> {busy ? 'Lädt hoch…' : 'Hochladen'}
          </button>
        </div>
      </div>
    </div>
  );
}

function ImageTile({ img, index, canEdit, showBadge, projectId, onOpen, onSaved, onDeleted }) {
  const apiUrl = useContext(ApiUrlContext);
  const [editing, setEditing] = useState(false);
  const [caption, setCaption] = useState(img.caption || '');
  const [busy, setBusy] = useState(false);

  const patch = async (body, success) => {
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/image/${img.id}`, 'PATCH', body);
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Änderung konnte nicht gespeichert werden')); return false; }
    onSaved(data);
    if (success) toast.success(success);
    return true;
  };

  const remove = async () => {
    if (!window.confirm('Bild löschen?')) return;
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/image/${img.id}`, 'DELETE');
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Bild konnte nicht gelöscht werden')); return; }
    onDeleted(img.id);
  };

  return (
    <figure className="overflow-hidden rounded-lg border border-fp-cyan/10 bg-fp-dark-100">
      <button type="button" onClick={() => onOpen(index)} className="relative block w-full" title="In Vollansicht öffnen">
        <img {...imgProps(img.image_url, SIZES.card)} alt={img.caption || ''} className="h-36 w-full object-cover transition-transform duration-300 hover:scale-105" />
        {showBadge && (
          <span className="absolute left-2 top-2 flex items-center gap-1 rounded-full bg-fp-dark/80 px-2 py-0.5 text-xs text-fp-silver/80">
            {img.is_public ? <><Globe className="h-3 w-3" /> Öffentlich</> : <><Lock className="h-3 w-3" /> Nur Team</>}
          </span>
        )}
      </button>
      {editing ? (
        <div className="space-y-2 p-2">
          <CaptionInput value={caption} autoFocus onChange={setCaption} onPick={setCaption} />
          <div className="flex gap-2">
            <button type="button" disabled={busy} onClick={async () => { if (await patch({ caption: caption.trim() || null }, 'Bildunterschrift gespeichert')) setEditing(false); }}
              className="inline-flex items-center gap-1 rounded-lg bg-fp-cyan px-3 py-1 text-xs font-medium text-fp-dark disabled:opacity-50"><Check className="h-3.5 w-3.5" /> Speichern</button>
            <button type="button" onClick={() => { setCaption(img.caption || ''); setEditing(false); }}
              className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/20 px-3 py-1 text-xs text-fp-silver/70"><X className="h-3.5 w-3.5" /> Abbrechen</button>
          </div>
        </div>
      ) : (
        <figcaption className="flex items-center gap-1 px-2 py-1.5">
          <span className={`min-w-0 flex-1 truncate text-xs ${img.caption ? 'text-fp-silver/80' : 'italic text-fp-silver/55'}`}>
            {img.caption || (canEdit ? 'ohne Unterschrift' : '')}
          </span>
          {canEdit && (
            <>
              <button type="button" disabled={busy} title={img.is_public ? 'Nur noch fürs Team zeigen' : 'Öffentlich zeigen'}
                onClick={() => patch({ is_public: !img.is_public }, img.is_public ? 'Bild ist jetzt nur fürs Team' : 'Bild ist jetzt öffentlich')}
                className="rounded p-1 text-fp-silver/55 hover:text-fp-cyan">{img.is_public ? <Lock className="h-3.5 w-3.5" /> : <Globe className="h-3.5 w-3.5" />}</button>
              <button type="button" title="Unterschrift bearbeiten" onClick={() => setEditing(true)} className="rounded p-1 text-fp-silver/55 hover:text-fp-cyan"><Pencil className="h-3.5 w-3.5" /></button>
              <button type="button" disabled={busy} title="Bild löschen" onClick={remove} className="rounded p-1 text-fp-silver/55 hover:text-fp-magenta-50"><Trash2 className="h-3.5 w-3.5" /></button>
            </>
          )}
        </figcaption>
      )}
    </figure>
  );
}

export default function ProjectGallery({ project, setProject, canEdit, isTeamView }) {
  const [pendingFiles, setPendingFiles] = useState(null);
  const [openIndex, setOpenIndex] = useState(null);
  const images = project.images || [];

  const onFiles = (e) => {
    const files = [...(e.target.files || [])].filter(f => f.type.startsWith('image/'));
    e.target.value = '';
    if (files.length) setPendingFiles(files.slice(0, 10));
    if ((e.target.files || []).length > 10) toast.info('Höchstens 10 Bilder auf einmal');
  };

  const replace = (data) => setProject(prev => ({ ...prev, images: prev.images.map(i => (i.id === data.id ? { ...i, ...data } : i)) }));
  const removed = (imgId) => setProject(prev => ({ ...prev, images: prev.images.filter(i => i.id !== imgId) }));
  const added = (list) => { setProject(prev => ({ ...prev, images: [...(prev.images || []), ...list] })); setPendingFiles(null); };

  const items = images.map(i => ({
    src: i.image_url, caption: i.caption,
    badge: isTeamView ? (i.is_public ? '🌍 öffentlich' : '🔒 nur Team') : null,
  }));

  return (
    <div id="bilder" className="mb-6 scroll-mt-24 rounded-xl border border-fp-cyan/20 bg-fp-dark-50 p-6">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-fp-cyan">
          <ImageIcon className="h-5 w-5" /> Bilder ({images.length})
        </h2>
        {canEdit && (
          <label className="flex cursor-pointer items-center gap-1 rounded-lg bg-fp-cyan/20 px-3 py-1.5 text-sm text-fp-cyan hover:bg-fp-cyan/30">
            <Upload className="h-4 w-4" /> Bilder hochladen
            <input type="file" accept="image/*" multiple onChange={onFiles} className="hidden" />
          </label>
        )}
      </div>
      {isTeamView && (
        <p className="mb-4 text-xs text-fp-silver/60">
          🔒 Nur Team · 🌍 Öffentlich (auch für Außenstehende). Neue Bilder sind erst einmal nur fürs Team sichtbar. Klick auf ein Bild öffnet die Vollansicht.
        </p>
      )}
      {images.length > 0 ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {images.map((img, i) => (
            <ImageTile key={img.id} img={img} index={i} canEdit={canEdit} showBadge={isTeamView} projectId={project.id}
              onOpen={setOpenIndex} onSaved={replace} onDeleted={removed} />
          ))}
        </div>
      ) : (
        <p className="text-sm text-fp-silver/60">{canEdit ? 'Noch keine Bilder – z. B. Moodboard, Storyboard oder Behind the Scenes.' : 'Noch keine Bilder.'}</p>
      )}
      {pendingFiles && <UploadDialog files={pendingFiles} projectId={project.id} onDone={added} onCancel={() => setPendingFiles(null)} />}
      {openIndex !== null && items[openIndex] && (
        <Lightbox items={items} index={openIndex} onIndex={setOpenIndex} onClose={() => setOpenIndex(null)} />
      )}
    </div>
  );
}
