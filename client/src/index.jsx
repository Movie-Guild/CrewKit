import React from 'react';
import ReactDOM from 'react-dom/client';
import './index.css';
import './design/pixel.css';
import { startDesign } from './design/design';
import App from './App';
import { BrowserRouter as Router } from 'react-router';

startDesign();   // Design 'pixel' oder 'klassik' (design/design.js) -- vor dem ersten Zeichnen
const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <Router>
    <App />
  </Router>
);

// Als App installierbar + Offline-Hinweis (public/sw.js, 2026-10-20). Nur im gebauten Stand: in der Entwicklung
// würde ein Service Worker alte Dateien festhalten.
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => { navigator.serviceWorker.register('/sw.js').catch(() => {}) });
}
