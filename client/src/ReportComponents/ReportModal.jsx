import React, { useState, useContext } from 'react';
import { X, AlertTriangle } from 'lucide-react';
import ApiUrlContext from '../Api';
import { UserSessionContext } from '../UserComponents/SessionContext';
import { toast } from 'react-toastify';
import { getCookie } from '../utils/apiRequest';

const REPORT_CATEGORIES = [
  { key: 'inappropriate_behavior', label: 'Unangemessenes Verhalten' },
  { key: 'fraud', label: 'Betrug / Täuschung' },
  { key: 'suspicious', label: 'Verdächtiges Verhalten' },
  { key: 'harassment', label: 'Belästigung' },
  { key: 'fake_listing', label: 'Gefälschte Anzeige' },
  { key: 'damaged_equipment', label: 'Beschädigtes Equipment (nicht wie beschrieben)' },
  { key: 'no_show', label: 'Nicht erschienen / Nicht geliefert' },
  { key: 'other', label: 'Sonstiges' },
];

function ReportModal({ reportType, targetId, targetName, onClose }) {
  const apiUrl = useContext(ApiUrlContext);
  const { currentUser, role } = UserSessionContext();

  const [selectedCategory, setSelectedCategory] = useState('');
  const [description, setDescription] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Build the correct target ID field based on reportType
  const getTargetFields = () => {
    switch (reportType) {
      case 'person':
        // targetId is the user/owner id, we need to figure out which
        // The parent component will pass the correct role info
        return {
          reported_user_id: targetId.userId || null,
          reported_owner_id: targetId.ownerId || null,
        };
      case 'equipment':
        return { reported_equipment_id: targetId };
      case 'rental':
        return { reported_agreement_id: targetId };
      default:
        // project | review | place_review (2026-10-20)
        return { target_id: targetId };
    }
  };

  const handleSubmit = async () => {
    if (!selectedCategory) {
      return toast.warn('Bitte wähle eine Kategorie.', { autoClose: 2000 });
    }

    setSubmitting(true);
    try {
      const resp = await fetch(`${apiUrl}report`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRF-TOKEN': getCookie('csrf_access_token'),
        },
        credentials: 'include',
        body: JSON.stringify({
          reporter_id: currentUser?.id,
          reporter_type: role,
          report_type: reportType,
          category: selectedCategory,
          description,
          ...getTargetFields(),
        }),
      });

      if (resp.ok) {
        toast.success('Meldung erfolgreich eingereicht. Vielen Dank!', { autoClose: 3000 });
        onClose();
      } else {
        const data = await resp.json();
        toast.warn(data.error || 'Fehler beim Einreichen der Meldung.', { autoClose: 3000 });
      }
    } catch {
      toast.warn('Netzwerkfehler. Bitte versuche es erneut.', { autoClose: 2000 });
    } finally {
      setSubmitting(false);
    }
  };

  // Filter categories based on report type
  const relevantCategories = REPORT_CATEGORIES.filter(cat => {
    if (reportType === 'person') {
      return !['fake_listing', 'damaged_equipment'].includes(cat.key);
    }
    if (reportType === 'equipment') {
      return !['no_show', 'harassment'].includes(cat.key);
    }
    return true; // rental: all categories
  });

  return (
    <div
      className="fixed inset-0 bg-fp-dark/80 z-50 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-fp-dark-50 border border-fp-magenta/30 rounded-lg w-full max-w-md max-h-[85vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between p-5 border-b border-fp-magenta/20">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-fp-magenta-50" />
            <h3 className="text-lg font-semibold text-fp-silver">
              {reportType === 'person' && 'Person melden'}
              {reportType === 'equipment' && 'Anzeige melden'}
              {reportType === 'rental' && 'Problem melden'}
            </h3>
          </div>
          <button aria-label="Schließen"
            onClick={onClose}
            className="text-fp-silver/60 hover:text-fp-magenta-50 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-5 space-y-4">
          {targetName && (
            <p className="text-fp-silver/70 text-sm">
              Du meldest: <span className="text-fp-silver font-medium">{targetName}</span>
            </p>
          )}

          {/* Categories */}
          <div>
            <label className="block text-sm font-medium text-fp-silver mb-2">
              Grund der Meldung
            </label>
            <div className="space-y-2">
              {relevantCategories.map((cat) => (
                <label
                  key={cat.key}
                  className={`flex items-center gap-3 p-3 rounded-lg border cursor-pointer transition-all ${
                    selectedCategory === cat.key
                      ? 'border-fp-magenta/50 bg-fp-magenta/10'
                      : 'border-fp-silver/10 bg-fp-dark-100 hover:border-fp-silver/30'
                  }`}
                >
                  <input
                    type="radio"
                    name="report-category"
                    value={cat.key}
                    checked={selectedCategory === cat.key}
                    onChange={() => setSelectedCategory(cat.key)}
                    className="accent-fp-magenta"
                  />
                  <span className={`text-sm ${
                    selectedCategory === cat.key ? 'text-fp-silver' : 'text-fp-silver/70'
                  }`}>
                    {cat.label}
                  </span>
                </label>
              ))}
            </div>
          </div>

          {/* Description */}
          <div>
            <label className="block text-sm font-medium text-fp-silver mb-2">
              Beschreibung (optional)
            </label>
            <textarea aria-label="Beschreibung (optional)"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={3}
              placeholder="Beschreibe das Problem genauer..."
              className="w-full bg-fp-dark-100 border border-fp-silver/20 rounded-lg px-3 py-2 text-fp-silver placeholder-fp-silver/55 focus:border-fp-magenta/50 focus:outline-none transition-colors resize-none"
            />
          </div>

          {/* Buttons */}
          <div className="flex gap-3 pt-2">
            <button
              onClick={onClose}
              className="flex-1 px-4 py-2 bg-fp-dark-100 text-fp-silver rounded-lg hover:bg-fp-dark transition-colors"
            >
              Abbrechen
            </button>
            <button
              onClick={handleSubmit}
              disabled={submitting}
              className="flex-1 px-4 py-2 bg-fp-magenta-200 text-white font-semibold rounded-lg hover:bg-fp-magenta/80 transition-colors disabled:opacity-50"
            >
              {submitting ? 'Wird gesendet...' : 'Meldung absenden'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default ReportModal;
