import React, { useEffect, useState, useContext } from 'react';
import ApiUrlContext from '../Api'
import { useNavigate} from 'react-router';
import LoadingPage from '../ExtraPageComponents/LoadingPage';
import { UserSessionContext } from '../UserComponents/SessionContext';

function AfterCheckout(){
    const apiUrl = useContext(ApiUrlContext)
    const { currentUser, checkSession} = UserSessionContext()
    const [paymentRecord, setPaymentRecord] = useState(null);
    const [isLoading, setIsLoading] = useState(true)
    const [hasFetchedData, setHasFetchedData] = useState(false);

    const navigate = useNavigate();

    const handleDashNav = () => {
        window.scrollTo(0, 0)
        navigate(`/dashboard`)
    }

    const handleHomeNav = () => {
        window.scrollTo(0, 0)
        navigate(`/`)
    }

    const handleCartNav = () => {
        window.scrollTo(0, 0)
        navigate(`/cart`)
    }

    const handleSupportNav = () => {
        navigate(`/contact/us`)
        window.scrollTo(0, 0)
    }

    // useEffect(() => {
        
    //     eventSource.onmessage = function(event) {
            
    //         if (!data || Object.keys(data).length === 0) {
    //             // Ignore empty messages
    //             return
    //         // console.log("Update from Server:", data)

    //     eventSource.onerror = function(err) {
    //         // Handle errors

    //     return () => {
    //         eventSource.close() // Close the connection when component unmounts
    // }, [])

    useEffect(() => {
        if (!hasFetchedData && currentUser?.id) {  // Ensure currentUser ID is defined
            const fetchPaymentRecord = async () => {
                try {
                    const response = await fetch(`${apiUrl}payment/record/user/${currentUser.id}`, {
                        method: 'GET',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        credentials: 'include',
                    });
                    if (!response.ok) {
                        throw new Error(`HTTP error! Status: ${response.status}`);
                    }
                    const data = await response.json();
                    setPaymentRecord(data);
                    checkSession()
                    setIsLoading(false);
                    setHasFetchedData(true)
                } catch (error) {
                    console.error("Fetch error:", error);
                    setIsLoading(false);
                    setHasFetchedData(true)
                }
            };
            fetchPaymentRecord();
        } else {
            console.log("User ID is undefined");
        }

    }, [currentUser, apiUrl, hasFetchedData, checkSession]);  // checkSession ist stabil (useCallback)

    if (isLoading){
        return <LoadingPage loadDetails="Deine Bestellbestätigung" />
    }

    if (paymentRecord){
    return(
        <div className="bg-fp-dark min-h-screen flex flex-col items-center px-4 pt-5 pb-16">

                <div className="flex flex-col items-center justify-center text-center">
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" className="w-56 mt-16">
                      <circle cx="100" cy="100" r="80" fill="#10B981" opacity="0.2"/>
                      <circle cx="100" cy="100" r="60" fill="#10B981" opacity="0.3"/>
                      <circle cx="100" cy="100" r="45" fill="#10B981"/>
                      <path d="M75 100 L90 115 L125 80" stroke="white" strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" fill="none"/>
                    </svg>

                    <h1 className="ck-pixelschrift font-semibold text-2xl mt-8 text-fp-silver">Deine Ausleihe steht</h1>
                    <p className="mt-3 text-fp-silver/70 max-w-lg">
                        Die Zahlung war erfolgreich. Du bekommst gleich eine Bestätigung per E-Mail.
                        Für die Übergabe meldest du dich am besten direkt beim Anbieter.
                    </p>

                    {/* Zahlungs-Details kompakt in einer Karte statt lose untereinander */}
                    <div className="mt-8 w-full max-w-sm rounded-xl border border-fp-cyan/20 bg-fp-dark-50 p-4 text-left">
                        <div className="flex justify-between text-sm py-1">
                            <span className="text-fp-silver/60">Betrag</span>
                            <span className="text-fp-silver font-semibold">
                                {(paymentRecord.amount_received / 100).toFixed(2)} {paymentRecord.currency?.toUpperCase()}
                            </span>
                        </div>
                        <div className="flex justify-between text-sm py-1">
                            <span className="text-fp-silver/60">Zahlungsart</span>
                            <span className="text-fp-silver">{paymentRecord.payment_method}</span>
                        </div>
                        <div className="flex justify-between text-sm py-1 border-t border-fp-cyan/10 mt-2 pt-2">
                            <span className="text-fp-silver/60">Beleg-Nr.</span>
                            <span className="text-fp-silver/60 text-xs break-all">{paymentRecord.payment_intent_id}</span>
                        </div>
                    </div>
                </div>

            <div className='flex flex-wrap justify-center gap-3 mt-10'>
            <button
                onClick={handleDashNav}
                className="rounded-lg bg-fp-cyan/20 border border-fp-cyan/40 text-fp-cyan px-5 py-2.5 text-sm font-medium hover:bg-fp-cyan/30 transition-colors"
            >
                Mein Bereich
            </button>

            <button
                onClick={handleCartNav}
                className="rounded-lg bg-fp-dark-100 border border-fp-cyan/20 text-fp-silver px-5 py-2.5 text-sm font-medium hover:border-fp-cyan/40 transition-colors"
            >
                Zurück zur Anfrage
            </button>

            <button
                onClick={handleHomeNav}
                className="rounded-lg bg-fp-dark-100 border border-fp-cyan/20 text-fp-silver px-5 py-2.5 text-sm font-medium hover:border-fp-cyan/40 transition-colors"
            >
                Startseite
            </button>

            </div>

        </div>
    )} else {
        return (
            <div className="bg-fp-dark min-h-screen flex flex-col items-center justify-center px-4 pt-5 pb-16">
                <div className="flex flex-col items-center justify-center text-center">
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" className="w-56 mt-16">
                      <circle cx="100" cy="100" r="80" fill="#EF4444" opacity="0.2"/>
                      <circle cx="100" cy="100" r="60" fill="#EF4444" opacity="0.3"/>
                      <circle cx="100" cy="100" r="45" fill="#EF4444"/>
                      <path d="M80 80 L120 120 M120 80 L80 120" stroke="white" strokeWidth="8" strokeLinecap="round" fill="none"/>
                    </svg>
                    <h1 className="ck-pixelschrift font-semibold text-2xl mt-8 text-fp-silver">Zahlung nicht abgeschlossen</h1>
                    <p className="mt-3 text-fp-silver/70 max-w-lg">
                        Bei der Zahlung ist etwas schiefgelaufen — es wurde nichts abgebucht.
                        Prüfe deine Zahlungsdaten und versuch es noch einmal. Deine Anfrage bleibt erhalten.
                    </p>
                </div>
                <div className='flex flex-wrap justify-center gap-3 mt-10'>
                    <button
                        onClick={handleCartNav}
                        className="rounded-lg bg-fp-cyan/20 border border-fp-cyan/40 text-fp-cyan px-5 py-2.5 text-sm font-medium hover:bg-fp-cyan/30 transition-colors"
                    >
                        Zurück zur Anfrage
                    </button>
                    <button
                        onClick={handleSupportNav}
                        className="rounded-lg bg-fp-dark-100 border border-fp-cyan/20 text-fp-silver px-5 py-2.5 text-sm font-medium hover:border-fp-cyan/40 transition-colors"
                    >
                        Support kontaktieren
                    </button>
                </div>
            </div>
        );
    }

}

export default AfterCheckout

// {paymentRecord.map((event, index) => (
//     <div key={index} className="text-center">
//         {event.type === 'payment_intent.succeeded' && (
//             <div className="flex flex-col items-center justify-center">
//                 <img src="https://i.imgur.com/9L7Tjf9.png" alt="Successful Checkout" className="w-80 mt-20"/>
//                 <p className="text-green-600 text-2xl mt-4">Payment Successful - ID: {paymentRecord.payment_intent_id}</p>
//                 <p className="font-semibold text-2xl mt-10 text-gray-700">Thank you for your rental!</p>
//                 <p className="mt-10 text-gray-600 max-w-lg">Your rental was successful and you will receive a confirmation email soon. If delivery was possible, we'll be in touch with the Owner to coordinate the delivery of your Equipment!</p>
//             </div>
//         {/* Render other event types if necessary */}
//     </div>