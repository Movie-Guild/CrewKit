import React, { useState, useEffect, useContext} from "react";
import { Chart as ChartJS, ArcElement, CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend } from 'chart.js';
import { Bar } from 'react-chartjs-2';
import { useEquipmentData } from "./BarChartDataContext";
import ApiUrlContext from "../Api";
import LoadingPage from "../ExtraPageComponents/LoadingPage";

// useRef
function BarChart({currentUser, setDashLoad}){

    const [existingData, setExistingData] = useState(null)
    const [showAll, setShowAll] = useState(false)
    const apiUrl = useContext(ApiUrlContext)

    // I needed to make a context to hold some data so it would persist
    const { barChartEquipmentData, setBarChartEquipmentData } = useEquipmentData()

    useEffect(() => {
      if (currentUser?.equipment) {
        setExistingData(currentUser.equipment)
      }
    }, [currentUser])

    const [monthlyData, setMonthlyData] = useState({
      labels: [],
      datasets: []
    })

    ChartJS.register(
        ArcElement, 
        Tooltip, 
        Legend, 
        CategoryScale,
        LinearScale,
        BarElement,
        Title,
    )
    
    let totalEquipment = 0
    if (Array.isArray(currentUser?.equipment)) {
        currentUser.equipment.forEach(equip => {
            totalEquipment += equip.status[0]?.total_quantity
        })
    }

    //------------------------BAR CHART--------------------------------------
    // https://codesandbox.io/p/devbox/reactchartjs-react-chartjs-2-vertical-jebqk?file=%2FApp. tsx%3A38%2C1-52%2C3
    // Options that are set to the Chart.js Bar, options prop, 
    let barChartOptions = {
        responsive: true,
        plugins: {
          legend: {
            position: 'top',
          },
          title: {
            display: true,
            text: 'Monatliche Ausleih-Daten',
          },
        },
        maintainAspectRatio: false,
        scales: {
            y: {
                beginAtZero: true, // Start the y-axis from zero
                max: totalEquipment ? (totalEquipment + 5) : 10, // the maximum value for the y-axis
            }
        }
      }

    // Set basic month names and identify it with the getMonthName function, 
    const monthNames = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember']

    // Function to get the month name from a date
    const getMonthName = (dateString) => {
        const date = new Date(dateString)
        const userTimezoneOffset = date.getTimezoneOffset() * 60000
        const correctedDate = new Date(date.getTime() + userTimezoneOffset)
        const month = correctedDate.getMonth()
        // Month gets a number, 0-11, from there I reference the month name array and get the name

        // if(dateString ===)

        return monthNames[month]
      }

    // Call the function wth data and totalEquipment count

    function countAgreementsByMonth(data = []) {
      const latestSummaries = {} // Map to store the latest summary for each equipment
      const monthCounts = {}
    
      // Determine the latest summary for each equipment ID, the data that's coming in for the joint (all months overview, is currentUser.equipment, which has a .equipment_state_summary) and my fetched update, which has no item.equipment_state_summary
      data.forEach(item => {
        let summaries = item.equipment_state_summary || [item]
        summaries.forEach(summary => {
          const equipmentId = summary.equipment_id
          const historyId = summary.equipment_history_id
          if (!latestSummaries[equipmentId] || latestSummaries[equipmentId].equipment_history_id < historyId) {
            latestSummaries[equipmentId] = summary
          }
        });
      });
    
      // Process each latest summary
      Object.values(latestSummaries).forEach(summary => {
        processSummary(monthCounts, summary)
      })
      
      // Map the accumulated data to the desired format
      return Object.keys(monthCounts).map(month => {
          const monthData = monthCounts[month];
          return {
              month,
              allEquipment: monthData.totalQuantity,
              idleItems: monthData.totalIdle,
              cartTotalItems: monthData.totalInCart,
              reservedEquipment: monthData.totalReserved,
              cancelledEquipment: monthData.totalCancelled,
              maintainedEquipment: monthData.totalMaintenanceQuantity,
              rentedOutItems: monthData.totalRentedOut,
          }
      })
  }

    function processSummary(acc, summary) {

        const month = getMonthName(summary.date || summary.month)

        if (!acc[month]) {
          acc[month] = {
            totalQuantity: 0,
            totalIdle: 0,
            totalReserved: 0,
            totalCancelled: 0,
            totalMaintenanceQuantity: 0,
            totalRentedOut: 0,
            totalInCart: 0,
          };
        }

      // Update month data with the latest summary
      // Accumulate data
      acc[month].totalQuantity = (acc[month].totalQuantity || 0) + summary.total_quantity

      acc[month].totalIdle = (acc[month].totalIdle || 0) +  summary.total_available

      // acc[month].totalReserved = (acc[month].totalReserved || 0) + summary.total_reserved

      acc[month].totalCancelled = (acc[month].totalCancelled || 0) + summary.total_cancelled

      acc[month].totalMaintenanceQuantity = (acc[month].totalMaintenanceQuantity || 0) + summary.total_maintenance_quantity

      acc[month].totalRentedOut = (acc[month].totalRentedOut || 0) + summary.total_rented_out

      acc[month].totalInCart = (acc[month].totalInCart || 0) + summary.total_reserved
      
      return acc
    }

      async function updateChartData( allVisible = false ) {

        setShowAll(allVisible)

        // if (allVisible && updateCounter > 0) {
        //   // Data has already been fetched and is up-to-date
        //   return

          const updateYear = new Date().getFullYear()
          const updateMonth = new Date().getMonth() + 1
      
          try {
              const response = await fetch(`${apiUrl}summarize/${updateMonth}/${updateYear}/${currentUser.id}`, { credentials: 'include' }) // seit 2026-09-30 nur mit Login
              const newDataObject = await response.json()

              // Transform the object into an array
              const newDataArray = Object.entries(newDataObject).map(([key, value]) => ({
                  ...value,
                  month: key // Assuming the key represents the month
              }))
      
              if (allVisible) {
                // updateAllDataWithMonthlyChanges()
                setBarChartEquipmentData([]) // Resetting to an empty array
              }

              const mergedData = [...existingData, ...newDataArray]

              // updatedData = countAgreementsByMonth(mergedData !== null ? mergedData : monthlyData)

              const updatedData = countAgreementsByMonth(mergedData)

              const currentMonthData = countAgreementsByMonth(newDataArray)

              // Clear existing data in chart
              // clearChartData(chartRef.current);
              const newChartData = {
                labels: updatedData.map(item => item.month),
                datasets : [
                      {
                          label: 'Equipment gesamt',
                          data: updatedData.map(item => item.allEquipment),
                          backgroundColor: 'rgba(255, 99, 132, 0.2)',
                          borderColor: 'rgba(255, 64, 129, 1)',
                          borderWidth: 2,
                      },
                      {
                          label: 'Ungenutzt',
                          data: updatedData.map(item => item.idleItems),
                          backgroundColor: 'rgba(53, 162, 235, 0.5)',
                          borderColor: 'rgba(25, 99, 201, 1)',
                          borderWidth: 2,
                      },
                      {
                          label: 'Verliehen',
                          data: updatedData.map(item => item.rentedOutItems),
                          backgroundColor: 'rgba(75, 181, 67, 0.5)',
                          borderColor: 'rgba(34, 139, 34, 1)',
                          borderWidth: 2,
                      },
                      {
                          label: 'Angefragt',
                          data: updatedData.map(item => item.cartTotalItems),
                          backgroundColor: 'rgba(153, 102, 255, 0.2)',
                          borderColor: 'rgba(153, 102, 255, 1)',
                          borderWidth: 2,
                      },
                      {
                          label: 'In Wartung (Reparatur, Reinigung)',
                          data: updatedData.map(item => item.maintainedEquipment),
                          backgroundColor: 'rgba(255, 165, 0, 0.5)',
                          borderColor: 'rgba(255, 140, 0, 1)',
                          borderWidth: 2,
                      },
                      {
                          label: 'Abgesagt',
                          data: updatedData.map(item => item.cancelledEquipment),
                          backgroundColor: 'rgba(128, 128, 128, 0.5)',
                          borderColor: 'rgba(105, 105, 105, 1)',
                          borderWidth: 2,
                      }
                  ]
              }

              const currentMonthMappedData = {
                labels: currentMonthData.map(item => item.month),
                datasets : [
                      {
                          label: 'Equipment gesamt',
                          data: currentMonthData.map(item => item.allEquipment),
                          backgroundColor: 'rgba(255, 99, 132, 0.2)',
                          borderColor: 'rgba(255, 64, 129, 1)',
                          borderWidth: 2,
                      },
                      {
                          label: 'Ungenutzt',
                          data: currentMonthData.map(item => item.idleItems),
                          backgroundColor: 'rgba(53, 162, 235, 0.5)',
                          borderColor: 'rgba(25, 99, 201, 1)',
                          borderWidth: 2,
                      },
                      {
                          label: 'Verliehen',
                          data: currentMonthData.map(item => item.rentedOutItems),
                          backgroundColor: 'rgba(75, 181, 67, 0.5)',
                          borderColor: 'rgba(34, 139, 34, 1)',
                          borderWidth: 2,
                      },
                      {
                          label: 'Angefragt',
                          data: currentMonthData.map(item => item.cartTotalItems),
                          backgroundColor: 'rgba(153, 102, 255, 0.2)',
                          borderColor: 'rgba(153, 102, 255, 1)',
                          borderWidth: 2,
                      },
                      {
                          label: 'In Wartung (Reparatur, Reinigung)',
                          data: currentMonthData.map(item => item.maintainedEquipment),
                          backgroundColor: 'rgba(255, 165, 0, 0.5)',
                          borderColor: 'rgba(255, 140, 0, 1)',
                          borderWidth: 2,
                      },
                      {
                          label: 'Abgesagt',
                          data: currentMonthData.map(item => item.cancelledEquipment),
                          backgroundColor: 'rgba(128, 128, 128, 0.5)',
                          borderColor: 'rgba(105, 105, 105, 1)',
                          borderWidth: 2,
                      }
                  ]
              }

            if (allVisible){
            setBarChartEquipmentData(newChartData)
            
            }else{
            setMonthlyData(currentMonthMappedData)
            
            }

          } catch (error) {
              console.error('Error fetching equipment summaries:', error);
          }
      }

    useEffect(() => {
      if (currentUser?.equipment && Array.isArray(currentUser?.equipment)) {
          const initialProcessedData = countAgreementsByMonth(currentUser?.equipment)
          console.log("THE INTIIAL PROCESSED DATA:", initialProcessedData)
          setBarChartEquipmentData({
              labels: initialProcessedData.map(item => item.month),
              datasets: [
                {
                    label: 'Equipment gesamt',
                    data: initialProcessedData.map(item => item.allEquipment),
                    backgroundColor: 'rgba(255, 99, 132, 0.2)', // Pink
                    borderColor: 'rgba(255, 64, 129, 1)', // Deeper pink
                    borderWidth: 2, // Border width dataset
                },
                {
                    label: 'Ungenutzt',
                    data: initialProcessedData.map(item => item.idleItems),
                    backgroundColor: 'rgba(53, 162, 235, 0.5)', // Blue
                    borderColor: 'rgba(25, 99, 201, 1)', // Deeper blue
                    borderWidth: 2,
                },
                {
                  label: 'Verliehen',
                  data: initialProcessedData.map(item => item.rentedOutItems),
                  backgroundColor: 'rgba(75, 181, 67, 0.5)', // Green
                  borderColor: 'rgba(34, 139, 34, 1)', // Deeper green
                  borderWidth: 2,
                },
                {
                  label: 'Angefragt',
                  data: initialProcessedData.map(item => item.cartTotalItems),
                  backgroundColor: 'rgba(153, 102, 255, 0.2)', // Purple
                  borderColor: 'rgba(153, 102, 255, 1)', // Deeper Purple
                  borderWidth: 2,
                },
                {
                  label: 'In Wartung (Reparatur, Reinigung)',
                  data: initialProcessedData.map(item => item.maintainedEquipment),
                  backgroundColor: 'rgba(255, 165, 0, 0.5)', // Orange
                  borderColor: 'rgba(255, 140, 0, 1)', // Darker Orange
                  borderWidth: 2,
                },
                {
                  label: 'Abgesagt',
                  data: initialProcessedData.map(item => item.cancelledEquipment),
                  backgroundColor: 'rgba(128, 128, 128, 0.5)', // Gray
                  borderColor: 'rgba(105, 105, 105, 1)', // Darker Gray
                  borderWidth: 2,
                },
               
            ],
          })
      }

      setShowAll(true)
      
  // eslint-disable-next-line react-hooks/exhaustive-deps -- nur bei Personenwechsel neu zaehlen; countAgreementsByMonth entsteht bei jedem Rendern neu (Endlosschleife)
  }, [currentUser])

  if (!existingData) {
    return <LoadingPage loadDetails="Equipment-Daten" />
  }

    return (
      // conditional here is the first thing written, so instead of jsx we just use the variable and a ternary to determine if the equipment length is === 0 
      currentUser.equipment.length === 0 ? (
        <div className="flex items-center justify-center h-full text-center text-fp-silver/60">
          <p className="text-lg font-medium">Noch keine Anzeige. Das Diagramm erscheint mit deiner ersten Anzeige.</p>
        </div>
      ) : 
      (
        <div className="h-full w-full flex flex-col items-center justify-center p-4">
        <div className="flex justify-center space-x-4 mb-4">
        <button
          className='mb-4 rounded-lg border border-fp-cyan/30 px-4 py-2 text-sm font-semibold text-fp-cyan transition-colors hover:bg-fp-cyan/10'
          onClick={() => updateChartData(false)}
        >
          Daten aktualisieren
        </button>

        <button
          className='mb-4 rounded-lg border border-fp-cyan/30 px-4 py-2 text-sm font-semibold text-fp-cyan transition-colors hover:bg-fp-cyan/10'
          onClick={() => updateChartData(true)}
        >
          Alle Daten anzeigen
        </button>
        </div>


      <div className="w-full h-full">
          {(barChartEquipmentData && barChartEquipmentData.labels.length > 0) || (monthlyData && monthlyData.labels.length > 0) ? (
              <Bar data={showAll ? barChartEquipmentData : monthlyData} options={barChartOptions} />
          ) : (
              // Display this message when there is no chart data
              <div className="flex items-center justify-center h-full text-center text-fp-silver/60">
                  <p className="text-lg font-medium">Noch keine Anzeigen vorhanden — sobald du eine erstellt hast, siehst du hier deine Daten im Überblick.</p>
              </div>
          )}
      </div>

        </div>
  ))
}

export default BarChart

              // let mergedData
              // updatedData

              // Merge with existing data
              // if (updateCounter > 0){
              //   return toast.warn(`❌ Please limit refreshes to once per page load!`,
              //   {
              //   "autoClose" : 2000
              // // Process merged data

              // let testData;
              // if (allVisible && updateCounter < 1) {
              //     // Update or add new data points in existing data
              //     testData = barChartEquipmentData.datasets.map(dataset => {

              //         newDataArray.forEach(newData => {
              //             if (monthIndex !== -1) {
              //                 // Month exists, update data
              //                 updatedDatasetData[monthIndex] = newData[dataset.label.toLowerCase().replace(/ /g, "_")];
              //             } else {
              //                 // Month doesn't exist, add new month and data
              //                 barChartEquipmentData.labels.push(newData.month);
              //                 updatedDatasetData.push(newData[dataset.label.toLowerCase().replace(/ /g, "_")]);

              //         return { ...dataset, data: updatedDatasetData };

              //     // Update state
              // } else {
