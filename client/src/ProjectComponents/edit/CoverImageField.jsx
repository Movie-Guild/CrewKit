import { useContext, useRef, useState } from 'react';
import { ImagePlus, Trash2, Loader2 } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../../Api';
import { uploadImage } from '../../CloudComponents/uploadImage';
import { imgProps, SIZES } from '../../utils/images';

// Titelbild eines Projekts hochladen/aendern/entfernen (vorher gab es dafuer gar kein Feld).
// Das Backend akzeptiert nur eigene Uploads (core/project_fields.py valid_cover_url).
// Auch fuer Institutionen (category 'org', 2026-10-29).
export default function CoverImageField({ value, onChange, category = 'project' }) {
  const apiUrl = useContext(ApiUrlContext);
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [broken, setBroken] = useState(false);

  const handleFile = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setUploading(true);
    try {
      const url = await uploadImage(apiUrl, file, category);
      setBroken(false);
      onChange(url);
    } catch (err) {
      toast.error(err.message || 'Upload fehlgeschlagen');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div>
      <div className="relative aspect-[16/7] w-full overflow-hidden rounded-lg border border-fp-cyan/20 bg-fp-dark-100">
        {value && !broken ? (
          <img key={value} alt="Titelbild" className="h-full w-full object-cover" {...imgProps(value, SIZES.detail, { lazy: false, onError: () => setBroken(true) })} />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center gap-2 text-fp-silver/55">
            <ImagePlus className="h-8 w-8" />
            <span className="text-sm">{broken ? 'Bild konnte nicht geladen werden' : 'Noch kein Titelbild'}</span>
          </div>
        )}
        {uploading && (
          <div className="absolute inset-0 flex items-center justify-center bg-fp-dark/70">
            <Loader2 className="h-6 w-6 animate-spin text-fp-cyan" />
          </div>
        )}
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" onClick={() => inputRef.current?.click()} disabled={uploading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-fp-cyan/30 px-3 py-1.5 text-sm text-fp-silver hover:border-fp-cyan disabled:opacity-50">
          <ImagePlus className="h-4 w-4" /> {value ? 'Bild ändern' : 'Bild hochladen'}
        </button>
        {value && (
          <button type="button" onClick={() => onChange(null)} disabled={uploading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-fp-silver/20 px-3 py-1.5 text-sm text-fp-silver/60 hover:text-fp-magenta-50 disabled:opacity-50">
            <Trash2 className="h-4 w-4" /> Entfernen
          </button>
        )}
        <input ref={inputRef} type="file" accept="image/png,image/jpeg,image/gif,image/webp,image/heic,.heic" className="hidden" onChange={handleFile} />
      </div>
      <p className="mt-1 text-xs text-fp-silver/55">Querformat wirkt am besten (z. B. ein Standbild). Max. 8 MB.</p>
    </div>
  );
}
