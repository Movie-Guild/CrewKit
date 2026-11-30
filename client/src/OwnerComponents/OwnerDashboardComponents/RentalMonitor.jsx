import React, {useState} from "react";
import { PixelBild } from '../../design/PixelIcon';

function RentalMonitor({currentUser, role}){

  let userAgreementData = []
    
    if (role === 'user'){
     const flatMappedUserAgreement = currentUser?.cart?.flatMap(item => {
        return item.cart_item?.map(cartItem  => {
            // Geloeschtes Equipment -> Position ueberspringen statt auf .owner von null zuzugreifen.
            if (!cartItem?.equipment) return []
            return (cartItem.agreements || []).map(agreement => {
            return {
                    id : agreement.id,
                    agreement_status: agreement.agreement_status,
                    user_decision: agreement.user_decision,
                    owner_decision: agreement.owner_decision,
                    created_at: agreement.created_at,
                    ownerFirstName: cartItem.equipment.owner?.firstName,
                    ownerLastName:  cartItem.equipment.owner?.lastName,
                    price_cents_at_addition: cartItem?.price_cents_at_addition,
            }
            })
        })
    }) || []

    userAgreementData = flatMappedUserAgreement.flatMap(item => item)
}
    
    const agreementsData = role === 'owner' ? currentUser?.agreements :  userAgreementData

    let totalRevenue = 0

    const handleMonthSelection = (event) => {
      setMonthSelection(event.target.value)
  }
  
    // // console.log("TOTAL EQUIPMENT:", totalEquipment)
    // I wont lie use Reducer is pretty amazing

    // Set basic month names and identify it with the getMonthName function, 
    const monthNames = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

    // Function to get the month name from a date
    const getMonthName = (dateString) => {
        const date = new Date(dateString)
        const month = date.getMonth()
        
        // Month gets a number, 0-11, from there I reference the month name array and get the name
        return monthNames[month]
      }

    let todaysDate = new Date()
    
    const [monthSelection, setMonthSelection] = useState(getMonthName(todaysDate))

    // Count agreements per month
    const countAgreementsByMonth = (data = []) => {
        const monthCounts = data.reduce((acc, agreement) => {

        const agreementPriceAtAddition = role === 'owner' ? agreement?.cart_item?.price_cents_at_addition : agreement?.price_cents_at_addition

        //Send the current month in created_at (the date string or date object really, and have it find the month)
        const month = getMonthName(agreement?.created_at)

        if (!acc[month]) {
            acc[month] = {
                totalMoneyIn: 0
            }
        }

        // If agreement status is completed, it assumes an owner has succesfully rented out the equipment.
        if (agreement?.agreement_status === 'completed') {
            acc[month].totalMoneyIn += (agreementPriceAtAddition) / 100
            // totalRevenue += (agreement.cart_item.price_cents_at_addition) / 100
        }

        // Update monthly count
        return acc

        }, {})
        // Calculate monthly idle equipment and map results
        return Object.keys(monthCounts)?.map(month => {
        const monthData = monthCounts[month]
        
        return {
            month, 
            rentals: monthData.rentals,
            totalRevenuePerMonth: monthData.totalMoneyIn
        }
        })
    }

    //my calculations aren't too expensive though. 
    let monthlyRevenueData
      if (agreementsData) {
        monthlyRevenueData = countAgreementsByMonth(agreementsData)
        // Calculate the total revenue by summing up the totalMoneyIn for each month.
        totalRevenue = monthlyRevenueData.reduce((sum, { totalRevenuePerMonth }) => sum + totalRevenuePerMonth, 0)
      } else {
        console.log('Agreements data is undefined')
      }

    //   if (agreementsData) {
    //     return countAgreementsByMonth(agreementsData);
    //   return [];
    // }, [agreementsData])

    //   return monthlyRevenueData.reduce((sum, { totalRevenuePerMonth }) => sum + totalRevenuePerMonth, 0)
    // }, [monthlyRevenueData])
      
    if(agreementsData.length === 0 && role === 'owner'){
      return(
        <div className="flex flex-col items-center justify-center gap-3 h-full text-center text-fp-silver p-4">
       <PixelBild name="koffer" scale={4} />
       <p className="text-base font-medium">Noch keine Ausleihen</p>
      </div>
      )
    } else if (agreementsData.length === 0 && role === 'user'){
      return(
        <div className="flex items-center justify-center h-full text-center text-fp-silver p-4">
       <p className="text-base font-medium">Du hast noch nichts ausgeliehen</p>
      </div>
      )
    }

      return (
        <div className="h-full flex flex-col p-3">
          <select aria-label="Monat"
          className="block appearance-none w-full bg-fp-dark-100 border border-fp-cyan/30 text-fp-silver py-2 px-3 rounded-lg text-sm focus:outline-none focus:border-fp-cyan"
          value={monthSelection}
          onChange={handleMonthSelection}
        >
          <option value="January">Januar</option>
          <option value="February">Februar</option>
          <option value="March">März</option>
          <option value="April">April</option>
          <option value="May">Mai</option>
          <option value="June">Juni</option>
          <option value="July">Juli</option>
          <option value="August">August</option>
          <option value="September">September</option>
          <option value="October">Oktober</option>
          <option value="November">November</option>
          <option value="December">Dezember</option>
        </select>

        <div className="bg-fp-dark-100 rounded-lg p-4 mt-3 flex-1">
            <h2 className="ck-pixelschrift text-base font-semibold text-fp-silver">Einnahmen</h2>
            <div className="mt-2">
              {monthlyRevenueData?.map(({ month, totalRevenuePerMonth }) => (
                monthSelection === month && (
                  <div key={month} className="flex justify-between items-center">
                    <span className="text-sm text-fp-silver/70">{month}</span>
                    <span className="text-base font-semibold text-fp-cyan">€{totalRevenuePerMonth.toFixed(2)}</span>
                  </div>
                )
              ))}
            </div>
            <div className="border-t border-fp-cyan/20 mt-3 pt-3">
              <div className="flex justify-between items-center">
                <span className="text-sm text-fp-silver/70">Jahr gesamt</span>
                <span className="text-base font-semibold text-fp-amber">€{totalRevenue.toFixed(2)}</span>
              </div>
            </div>
        </div>
        </div>
      )
    }

export default RentalMonitor