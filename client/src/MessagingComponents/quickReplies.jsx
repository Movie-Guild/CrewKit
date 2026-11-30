// Schnellantworten als Chips (Vorbild Kleinanzeigen/Vinted): senken die Hürde für die erste Nachricht.
// Ein Klick fügt den Satz ins Textfeld ein – die Person kann ihn vor dem Senden ändern.

const FIRST_CONTACT = {
  equipment: [
    'Ist das noch frei? Ich bräuchte es am …',
    'Wann und wo kann ich es abholen?',
    'Ist Zubehör dabei (Akkus, Speicherkarte, Ladegerät)?',
    'Geht ein besserer Preis für mehrere Tage?',
  ],
  studio: [
    'Ist das Studio am … frei?',
    'Kann ich vorher kurz vorbeischauen?',
    'Gibt es dort Strom, Licht und Verdunkelung?',
    'Wie viele Leute dürfen mit?',
  ],
  location: [
    'Dürfen wir am … bei dir drehen?',
    'Gibt es vor Ort Strom und Toiletten?',
    'Wie viele Leute dürfen mit?',
    'Kann ich mir den Ort vorher ansehen?',
  ],
  request: [
    'Ich kann dir helfen: Ich habe …',
    'Wann genau brauchst du es?',
    'Holst du es ab oder soll ich es bringen?',
  ],
  profile: [
    'Hast du Lust, bei unserem Kurzfilm mitzumachen?',
    'Bist du am … für einen Drehtag frei?',
    'Ich habe dein Profil gesehen – können wir kurz sprechen?',
  ],
}

// Antworten, wenn die letzte Nachricht im Chat von der anderen Person kam.
const REPLIES = {
  equipment: [
    'Ja, ist frei 👍',
    'Leider schon vergeben.',
    'Wann möchtest du abholen?',
    'Schick mir gern eine Anfrage über CrewKit.',
    'Danke, passt!',
  ],
  // Für die Person, die anfragt (B4 2026-10-21)
  renter: [
    'Super, danke!',
    'Wann kann ich es abholen?',
    'Ich schicke dir gleich eine Anfrage über CrewKit.',
    'Passt mir!',
  ],
  other: [
    'Klingt gut!',
    'Wann passt es dir?',
    'Leider habe ich da keine Zeit.',
    'Danke, passt!',
  ],
}

export function firstContactReplies({ source, listingType, intent }) {
  if (source === 'equipment') {
    if (intent === 'request') return FIRST_CONTACT.request
    return FIRST_CONTACT[listingType] || FIRST_CONTACT.equipment
  }
  return FIRST_CONTACT.profile
}

// listingSide vom Server: 'owner' = meine Anzeige, 'renter' = Anzeige der anderen Person, sonst kein Anzeigen-Bezug
export function answerReplies(listingSide) {
  if (listingSide === 'owner') return REPLIES.equipment
  if (listingSide === 'renter') return REPLIES.renter
  return REPLIES.other
}

// Text anhängen statt ersetzen: Mehrere Chips ergeben einen Absatz.
export function withReply(current, reply, greetName) {
  const text = (current || '').trim()
  if (!text) return greetName ? `Hallo ${greetName}, ${reply.charAt(0).toLowerCase()}${reply.slice(1)}` : reply
  return `${text}\n${reply}`
}

export function QuickReplyChips({ replies, onPick, label = 'Schnellantworten' }) {
  if (!replies?.length) return null
  return (
    <div className="no-scrollbar flex gap-2 overflow-x-auto -mx-1 px-1 sm:flex-wrap sm:overflow-visible" role="group" aria-label={label}>
      {replies.map(r => (
        <button key={r} type="button" onClick={() => onPick(r)}
          className="flex-shrink-0 rounded-full border border-fp-cyan/40 bg-fp-cyan/10 px-3 py-1.5 text-xs text-fp-cyan hover:bg-fp-cyan/20 transition-colors whitespace-nowrap">
          {r}
        </button>
      ))}
    </div>
  )
}
