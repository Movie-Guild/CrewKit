import * as React from 'react';
import { useNavigate, useLocation } from "react-router";
import {loadStripe} from '@stripe/stripe-js';
import {
  EmbeddedCheckoutProvider,
  EmbeddedCheckout
} from '@stripe/react-stripe-js';

// Make sure to call `loadStripe` outside of a component’s render to avoid
// recreating the `Stripe` object on every render.
const stripe_key=`${import.meta.env.VITE_STRIPE_TEST_PUBLISHABLE_KEY}`
const stripePromise = loadStripe(stripe_key)

// Ein Checkout kann jetzt aus mehreren Stripe-Sessions bestehen: eine Mietgebuehr-
// Session pro Owner (Marketplace-Split) plus eine Kaution-Session pro Ausleihe.
// Wir spielen sie nacheinander ab, statt eine einzelne Session anzunehmen.
const StripeCheckout = () => {
  const location = useLocation()
  const navigate = useNavigate()
  const { sessions } = location.state || {}
  const [currentIndex, setCurrentIndex] = React.useState(0)

  if (!sessions || sessions.length === 0) {
    return (
      <div className="mt-6 mb-6 text-center text-fp-silver">
        Keine Zahlung noetig -- deine Ausleihe wurde direkt aktiviert.
      </div>
    )
  }

  const currentSession = sessions[currentIndex]

  const handleComplete = () => {
    if (currentIndex < sessions.length - 1) {
      setCurrentIndex(currentIndex + 1)
    } else {
      navigate('/checkout/successful/return')
    }
  }

  const stepLabel = currentSession.type === 'deposit'
    ? 'Kaution (Sicherheitsleistung)'
    : 'Mietgebühr'

  return (
    <div className='mt-6 mb-6'>
      {sessions.length > 1 && (
        <p className="text-center text-fp-silver mb-4">
          Schritt {currentIndex + 1} von {sessions.length}: {stepLabel}
        </p>
      )}
      <EmbeddedCheckoutProvider
        key={currentSession.id}
        stripe={stripePromise}
        options={{ clientSecret: currentSession.client_secret, onComplete: handleComplete }}
      >
        <EmbeddedCheckout />
      </EmbeddedCheckoutProvider>
    </div>
  )
}

export default StripeCheckout
