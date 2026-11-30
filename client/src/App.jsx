import React, { Component, Suspense, lazy, useState, useEffect } from 'react';
// Eltern-Zustimmung steckt ohnehin im Haupt-Paket (Banner unten) -> kein lazyPage (Vite-Hinweis, 2026-10-28)
import { ParentalConsentBanner, ParentalConsentPage } from './UserComponents/ParentalConsent'
import { useLocation, Route, Routes, Navigate } from 'react-router';
import SessionLogger from './utils/SessionLogger';
import maskPath from './utils/maskPath'
import './App.css';

// Immer gebraucht (Rahmen jeder Seite) -- bleibt im Haupt-Paket
import HomePage from './HomePageComponents/HomePage';
import NavBar from './HeaderFooterComponents/NavBar';
import Footer from './HeaderFooterComponents/Footer'
import BetaBanner from './UserComponents/BetaBanner';
import AnnouncementBar from './components/AnnouncementBar';
import PageTitle from './components/PageTitle'
import { X } from 'lucide-react';
import { ApiProvider } from './Api';
import { SessionProvider, UserSessionContext } from './UserComponents/SessionContext';
import EmailVerificationBanner from './UserComponents/EmailVerificationBanner';
import AccountRestrictionBanner from './UserComponents/AccountRestrictionBanner';
import FeedbackButton from './components/FeedbackButton';
import BottomTabBar from './HeaderFooterComponents/BottomTabBar';
import InstallPrompt from './components/InstallPrompt';
import PushSync from './components/PushSync';
import { CartTotalNumbProvider } from './CheckoutComponents/AvailToCheckoutContext';
import CookieBanner from './ExtraPageComponents/CookieBanner';
import EquipmentDataProvider from './ChartComponents/BarChartDataContext';
import { ToastContainer } from 'react-toastify'
import 'react-toastify/dist/ReactToastify.css';
import { PixelBild } from './design/PixelIcon'
import { istPixel } from './design/design'

// Alle anderen Seiten laden erst, wenn man sie oeffnet (2026-10-14, recherche/2026-10-07_Leistung_Server.md):
// vorher kam die ganze App (Admin, Diagramme, Karte, Formulare, PLZ-Tabelle, Stripe) als 2 MB auf jede Seite.
// Gemessen: Haupt-Paket 2.036.900 -> ca. 304.500 Byte (gepackt ca. 95 KB).
// Nach einem Deploy kann eine alte, noch offene Seite auf Teil-Dateien zeigen, die es nicht mehr gibt:
// dann EINMAL neu laden (Merker in sessionStorage), sonst Fehlerseite.
const RELOAD_FLAG = 'ck_chunk_reload'
function storage(action, value) {
  try {
    if (action === 'get') return sessionStorage.getItem(RELOAD_FLAG)
    if (action === 'set') sessionStorage.setItem(RELOAD_FLAG, value)
    if (action === 'clear') sessionStorage.removeItem(RELOAD_FLAG)
  } catch (e) { /* privates Fenster: ohne Merker weiter */ }
  return null
}
function lazyPage(factory, name) {
  return lazy(() => factory()
    .then(module => {
      storage('clear')
      return { default: name ? module[name] : module.default }
    })
    .catch(error => {
      if (!storage('get')) {
        storage('set', '1')
        window.location.reload()
        return new Promise(() => {})
      }
      throw error
    }))
}

class PageErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { failed: false }
  }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  componentDidUpdate(prevProps) {
    // Neue Seite angesteuert: Fehleranzeige zuruecksetzen
    if (this.state.failed && prevProps.resetKey !== this.props.resetKey) this.setState({ failed: false })
  }
  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="min-h-[60vh] flex items-center justify-center px-4 text-center text-fp-silver">
        <div>
          <p className="text-lg font-semibold">Diese Seite konnte nicht geladen werden.</p>
          <p className="mt-1 text-sm text-fp-silver/60">Vielleicht gab es gerade ein Update. Bitte lade die Seite neu.</p>
          <button type="button" onClick={() => window.location.reload()} className="mt-4 rounded-lg bg-fp-amber px-4 py-2 text-sm font-medium text-fp-dark">Neu laden</button>
        </div>
      </div>
    )
  }
}

// Sammlungen und Anzeigen
// Bleiben lazy, obwohl Vite "INEFFECTIVE_DYNAMIC_IMPORT" meldet: gemessen 28.10. -> Haupt-Paket 284 statt 325 KB (vite.config.mjs)
const CommunityReviewQueue = lazyPage(() => import('./components/CommunityEdits'), 'CommunityReviewQueue')
const RankingsPage = lazyPage(() => import('./components/Rankings'))   // Ranglisten nur für Angemeldete (2026-10-28)
const ProductCollection = lazyPage(() => import('./EquipmentComponents/ProductCollection'))
const PeopleList = lazyPage(() => import('./UserComponents/PeopleList'))
const ProductDisplay = lazyPage(() => import('./EquipmentComponents/ProductDisplay'))
const OwnerDisplay = lazyPage(() => import('./OwnerComponents/OwnerDisplay'))
// Formulare
const UserForm = lazyPage(() => import('./UserComponents/UserForm'))
const OwnerEditForm = lazyPage(() => import('./OwnerComponents/OwnerEditForm'))
const ProductForm = lazyPage(() => import('./EquipmentComponents/ProductForm'))
const ProductEditForm = lazyPage(() => import('./EquipmentComponents/ProductEditForm'))
// Anmeldung
const UserLogin = lazyPage(() => import('./UserComponents/UserLogin'))
const ForgotPassword = lazyPage(() => import('./UserComponents/ForgotPassword'))
const ResetPassword = lazyPage(() => import('./UserComponents/ResetPassword'))
const VerifyEmailPage = lazyPage(() => import('./UserComponents/VerifyEmailPage'))
// Profile, Bereiche, Nachrichten, Ausleihen
const UserProfile = lazyPage(() => import('./UserComponents/UserProfile'))
const OwnerDashboard = lazyPage(() => import('./OwnerComponents/OwnerDashboardComponents/OwnerDashboard'))
const NewMessageThreads = lazyPage(() => import('./MessagingComponents/NewMessageThreads'))
const RentalAgreementDisplay = lazyPage(() => import('./RentalComponents/RentalAgreementDisplay'))
const HandoverProtocol = lazyPage(() => import('./RentalComponents/HandoverProtocol'))
// Korb und Bezahlen (Stripe laedt nur noch hier)
const Cart = lazyPage(() => import('./CheckoutComponents/Cart'))
const StripeCheckout = lazyPage(() => import('./CheckoutComponents/StripeCheckout'))
const AfterCheckout = lazyPage(() => import('./CheckoutComponents/AfterCheckout'))
// Projekte, Community, Institutionen
const ProjectCollection = lazyPage(() => import('./ProjectComponents/ProjectCollection'))
const FilmShowcase = lazyPage(() => import('./ProjectComponents/FilmShowcase'))
const ProjectDisplay = lazyPage(() => import('./ProjectComponents/ProjectDisplay'))
const ProjectForm = lazyPage(() => import('./ProjectComponents/ProjectForm'))
const ProjectEditForm = lazyPage(() => import('./ProjectComponents/ProjectEditForm'))
const CallSheet = lazyPage(() => import('./ProjectComponents/CallSheet'))
const MyReports = lazyPage(() => import('./ReportComponents/MyReports'))
const OrganizationsPage = lazyPage(() => import('./OrgComponents/Organizations'), 'OrganizationsPage')
const InstitutionsPage = lazyPage(() => import('./OrgComponents/InstitutionsPage'))
const OrganizationArea = lazyPage(() => import('./OrgComponents/Organizations'), 'OrganizationArea')
const OrgJoinConfirmPage = lazyPage(() => import('./OrgComponents/OrgDomainsRules'), 'OrgJoinConfirmPage')
const OrgDomainConfirmPage = lazyPage(() => import('./OrgComponents/OrgDomainsRules'), 'OrgDomainConfirmPage')
// Admin
const AdminDashboard = lazyPage(() => import('./AdminComponents/AdminDashboard'))
// Rechtliches und Info
const AboutUsPage = lazyPage(() => import('./ExtraPageComponents/AboutUs'))
const CookiesPolicy = lazyPage(() => import('./ExtraPageComponents/Cookies'))
const TermsAndConditionsPage = lazyPage(() => import('./ExtraPageComponents/TermsAndConditions'))
const ContactUsPage = lazyPage(() => import('./ExtraPageComponents/ContactPage'))
const Datenschutz = lazyPage(() => import('./ExtraPageComponents/Datenschutz'))
const HaftungsausschlussPage = lazyPage(() => import('./ExtraPageComponents/HaftungsausschlussPage'))
const ImpressumPage = lazyPage(() => import('./ExtraPageComponents/ImpressumPage'))


// Seiten, die eine Anmeldung brauchen. currentUser hat DREI Zustaende (siehe
// SessionContext): undefined = Sitzung wird noch geprueft, null = nicht angemeldet,
// Objekt = angemeldet. 2026-09-30: vorher wurde "noch nicht geprueft" wie "nicht
// angemeldet" behandelt -- wer z.B. /cart neu lud, flog zum Login und von dort (weil
// doch angemeldet) weiter ins Dashboard statt auf die gewuenschte Seite.
function RequireLogin({ children }) {
  const { currentUser } = UserSessionContext()
  const location = useLocation()
  if (currentUser === undefined) return <div className="min-h-[60vh]" />
  // Nach dem Login zurück zur gewünschten Seite (UserLogin.jsx, 2026-10-21) – vorher immer zum Dashboard
  return currentUser?.id ? children : <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
}

// Inner component — lives inside SessionProvider so it can access context directly.
// This eliminates duplicate state and fixes the logout sync bug.
function AppInner() {
  const location = useLocation()
  const { currentUser, role } = UserSessionContext()

  const [fromOwnerDash, setFromOwnerDash] = useState(false)
  // Site-weiter Beta-Hinweis (siehe BetaBanner.jsx) -- bewusst ueber lokalen
  // useState statt localStorage: bleibt fuer diesen Seitenaufruf ausblendbar,
  // erscheint aber bei jedem ECHTEN Neuladen der Seite wieder (kein
  // "dauerhaft nie wieder zeigen"), wie vom Betreiber gewuenscht.
  const [betaBannerDismissed, setBetaBannerDismissed] = useState(false)

  useEffect(() => {
    SessionLogger.log('NAVIGATE', maskPath(location.pathname))
    // Anonymes Page-View-Tracking (kein fetch für Admin-Seiten)
    if (!location.pathname.startsWith('/admin')) {
      const sid = sessionStorage.getItem('ck_sid') || (() => {
        const id = Math.random().toString(36).slice(2) + Date.now().toString(36)
        sessionStorage.setItem('ck_sid', id)
        return id
      })()
      fetch(
        (import.meta.env.VITE_API_URL || 'http://localhost:5555/') + 'analytics/event',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ event_type: 'page_view', event_data: { page: maskPath(location.pathname) }, session_id: sid }),
        }
      ).catch(() => {})
    }
  }, [location.pathname])

  return (
    <>
      {/* B15 (2026-10-28): Tastatur/Vorlesen -- erster Tab-Halt springt an der Navigation vorbei zum Inhalt */}
      <a href="#inhalt" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[60] focus:rounded-lg focus:bg-fp-amber focus:px-4 focus:py-2 focus:font-semibold focus:text-fp-dark">
        Zum Inhalt springen
      </a>
      <NavBar />
      <PageTitle />
      <main id="inhalt" tabIndex={-1} className="outline-none">
      <AnnouncementBar />
      {!betaBannerDismissed && (
        <div className="relative px-3 pt-2 md:px-4 md:pt-4 max-w-4xl mx-auto">
          <BetaBanner className="pr-9 md:pr-10" />
          <button
            onClick={() => setBetaBannerDismissed(true)}
            className="absolute top-2.5 right-3.5 md:top-4 md:right-4 rounded p-1.5 text-fp-silver/60 hover:text-fp-silver"
            title="Ausblenden"
            aria-label="Beta-Hinweis ausblenden"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}
      <AccountRestrictionBanner />
      <EmailVerificationBanner />
      <ParentalConsentBanner />

      <PageErrorBoundary resetKey={location.pathname}>
      <Suspense fallback={<div className="min-h-[60vh]" />}>
      <Routes>
        {/* Home */}
        <Route path='/' element={<HomePage />} />

        {/* Collections — each component self-fetches its own data */}
        <Route path='/equipment' element={<ProductCollection initialListingType="equipment" />} />
        <Route path='/people' element={<PeopleList />} />
        <Route path='/locations' element={<ProductCollection initialListingType="location" />} />

        {/* Display Pages */}
        <Route path='/equipment/:id' element={<ProductDisplay />} />
        <Route path='/equipment_owner/:id' element={<OwnerDisplay setFromOwnerDash={setFromOwnerDash} fromOwnerDash={fromOwnerDash} />} />

        {/* Auth */}
        <Route path='/signup' element={currentUser?.id ? <Navigate to="/dashboard" replace /> : <UserForm />} />
        <Route path='/renter_signup' element={currentUser?.id ? <Navigate to="/dashboard" replace /> : <UserForm />} />
        <Route path='/login' element={currentUser?.id ? <Navigate to={role === 'admin' ? '/admin' : '/equipment'} replace /> : <UserLogin />} />
        <Route path='/forgot-password' element={currentUser?.id ? <Navigate to="/dashboard" replace /> : <ForgotPassword />} />
        <Route path='/reset-password/:token' element={<ResetPassword />} />
        <Route path='/verify-email/:token' element={<VerifyEmailPage />} />
        <Route path='/email-bestaetigen/:token' element={<VerifyEmailPage mode='change' />} />

        {/* Equipment & Rental Forms */}
        <Route path='/list_equipment' element={<ProductForm />} />

        {/* Edit Routes */}
        <Route path='/owner/:id/edit' element={<OwnerEditForm />} />
        <Route path='/equipment/:id/edit' element={<ProductEditForm />} />

        {/* Profiles & Dashboards */}
        <Route path='/user/profile/:id' element={<UserProfile setFromOwnerDash={setFromOwnerDash} fromOwnerDash={fromOwnerDash} />} />
        <Route path='/dashboard' element={<OwnerDashboard fromOwnerDash={fromOwnerDash} setFromOwnerDash={setFromOwnerDash} />} />
        <Route path='/admin' element={<AdminDashboard />} />
        {/* Jeder Admin-Bereich und jeder Fall hat eine eigene Adresse (2026-10-20): Glocken führen direkt hin */}
        <Route path='/admin/:view' element={<AdminDashboard />} />
        <Route path='/admin/:view/:caseId' element={<AdminDashboard />} />

        {/* Messaging */}
        <Route path='/messaging' element={<NewMessageThreads fromOwnerDash={fromOwnerDash} setFromOwnerDash={setFromOwnerDash} />} />
        <Route path='/inbox' element={<NewMessageThreads fromOwnerDash={fromOwnerDash} setFromOwnerDash={setFromOwnerDash} />} />

        {/* Rentals */}
        <Route path='/handle/agreements/:rental_agreement_id' element={<RequireLogin><RentalAgreementDisplay /></RequireLogin>} />
        <Route path='/handle/agreements/:rental_agreement_id/protokoll' element={<RequireLogin><HandoverProtocol /></RequireLogin>} />

        {/* Checkout / Payments */}
        <Route path='/cart' element={<RequireLogin><Cart /></RequireLogin>} />
        <Route path='/checkout' element={<RequireLogin><StripeCheckout /></RequireLogin>} />
        <Route path='/checkout/successful/return' element={<RequireLogin><AfterCheckout /></RequireLogin>} />

        {/* Projects */}
        <Route path='/projects' element={<ProjectCollection />} />
        <Route path='/gedreht' element={<FilmShowcase />} />
        <Route path='/project/new' element={<RequireLogin><ProjectForm /></RequireLogin>} />
        <Route path='/meine-meldungen' element={<RequireLogin><MyReports /></RequireLogin>} />
        <Route path='/community/pruefen' element={<RequireLogin><CommunityReviewQueue /></RequireLogin>} />
        {/* Meine Suchen steht im Dashboard (Seitenleiste bleibt, 2026-10-27); alte Links /suchen führen dorthin */}
        <Route path='/suchen' element={<Navigate to='/dashboard' replace state={{ view: 'Meine Suchen' }} />} />
        <Route path='/eltern/:token' element={<ParentalConsentPage />} />
        <Route path='/orgs' element={<OrganizationsPage />} />
        <Route path='/institutionen' element={<InstitutionsPage />} />
        <Route path='/org/:slug' element={<OrganizationArea />} />
        <Route path='/org/beitreten/:token' element={<OrgJoinConfirmPage />} />
        <Route path='/org/domain/:token' element={<OrgDomainConfirmPage />} />
        <Route path='/project/:id/edit' element={<RequireLogin><ProjectEditForm /></RequireLogin>} />
        <Route path='/project/:id/dispo/:dateId' element={<RequireLogin><CallSheet /></RequireLogin>} />
        <Route path='/project/:id' element={<ProjectDisplay />} />

        {/* Legal & Info Pages */}
        <Route path='/about/us' element={<AboutUsPage />} />
        <Route path='/cookies' element={<CookiesPolicy />} />
        <Route path='/ranglisten' element={<RequireLogin><RankingsPage /></RequireLogin>} />
        <Route path='/terms/and/conditions' element={<TermsAndConditionsPage />} />
        <Route path='/contact/us' element={<ContactUsPage />} />
        <Route path='/datenschutz' element={<Datenschutz />} />
        <Route path='/haftungsausschluss' element={<HaftungsausschlussPage />} />
        <Route path='/impressum' element={<ImpressumPage />} />

        {/* 404 Fallback */}
        <Route path='*' element={
          <div className="min-h-screen bg-fp-dark flex items-center justify-center">
            <div className="text-center">
              <PixelBild name="suche" scale={6} className="mb-6" />
              <p className={istPixel() ? 'ck-pixelschrift text-5xl text-fp-amber mb-4' : 'text-8xl font-bold text-fp-cyan/20 mb-4'}>404</p>
              <h1 className="ck-pixelschrift text-2xl font-bold text-fp-silver mb-2">Seite nicht gefunden</h1>
              <p className="text-fp-silver/60 mb-6">Diese Seite existiert nicht.</p>
              <a href="/" className="px-6 py-2 bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white transition-all">Zur Startseite</a>
            </div>
          </div>
        } />
      </Routes>
      </Suspense>
      </PageErrorBoundary>
      </main>

      <ToastContainer
        position="bottom-right"
        autoClose={3000}
        hideProgressBar={false}
        newestOnTop={false}
        closeOnClick
        rtl={false}
        pauseOnFocusLoss
        draggable
        pauseOnHover
        theme="dark"
      />

      <Footer />
      <CookieBanner />
      <FeedbackButton />
      {/* Handy: Tab-Leiste unten statt Hamburger-Menue (CREWKIT_PROJEKTAUFBAU.md 22) */}
      <BottomTabBar />
      <InstallPrompt />
      <PushSync />
    </>
  );
}

function App() {
  return (
    <SessionProvider>
      <ApiProvider>
        <EquipmentDataProvider>
          <CartTotalNumbProvider>
            <AppInner />
          </CartTotalNumbProvider>
        </EquipmentDataProvider>
      </ApiProvider>
    </SessionProvider>
  );
}

export default App;
