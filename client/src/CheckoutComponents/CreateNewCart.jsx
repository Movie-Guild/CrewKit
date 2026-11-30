import React,{useState, useContext} from "react";
import ApiUrlContext from "../Api";
import {toast} from 'react-toastify'
import { UserSessionContext } from "../UserComponents/SessionContext";
import { getCookie } from '../utils/apiRequest';

function CreateNewCart({addCart, toggleModal, setCurrentCart}){

  const { currentUser, role, checkSession } = UserSessionContext()
  const apiUrl = useContext(ApiUrlContext)
  const [cartName, setCartName] = useState('')

  // useEffect(() => {
  //       if (response.ok) {
  //         response.json().then((user) => setUser(user))
  //   }, [])

  const handleCartCreation = async () => {
    
    if (role !== 'user') {
    toast.warn(`📋 Besitzer können derzeit keine Anfragen erstellen`,{
    "autoClose" : 30000
    })
    } 

    const new_cart ={
      'total' : 0,
      'cart_name' : cartName,
      'cart_status' : 'ACTIVE',
      'created_at': new Date().toISOString(),
      'user_id' : currentUser?.id
    }
      try {
        const resp = await fetch(`${apiUrl}carts`, {
            method: "POST",
            body: JSON.stringify(new_cart),
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-TOKEN": getCookie('csrf_access_token')
            },
            credentials: 'include'
        })

        if (!resp.ok) {
            throw new Error('Failed to create new cart')
        }
        const createdCart = await resp.json()
        addCart(createdCart)
        toggleModal()
        checkSession()

        toast.success(`✓ ${cartName} erfolgreich erstellt!`, {
            "autoClose": 2000
        })
    } catch (error) {
        console.error("Error creating cart:", error)

    }
  }

  return(
      <div className="bg-fp-dark border border-fp-cyan/20 p-4 rounded-lg shadow w-full max-w-xs mx-auto">
          <div className="mb-4">
          <input aria-label="Name der Anfrage"
              className="w-full p-2 mb-2 text-sm bg-fp-dark-50 text-fp-silver border border-fp-cyan/30 rounded-md focus:outline-none focus:border-fp-cyan focus:ring-1 focus:ring-fp-cyan/50"
              type="text"
              value={cartName}
              onChange={(e) => setCartName(e.target.value)}
              placeholder="Anfragename"
          />
          </div>
          <button
          className="mt-6 w-full rounded-md bg-fp-cyan py-1.5 font-medium text-fp-dark hover:bg-fp-cyan/80 transition-colors"
          onClick={handleCartCreation}
          >
          Anfrage erstellen
          </button>

          <button
              onClick={toggleModal}
              type="button"
              className="absolute top-3 right-2.5 text-fp-silver bg-fp-dark hover:bg-fp-cyan/20 hover:text-fp-cyan rounded-lg text-sm w-8 h-8 ml-auto inline-flex justify-center items-center transition-colors"
          >
              X
          </button>
      </div>
  )
}

export default CreateNewCart