import React, { useState, useEffect } from 'react';
import {toast} from 'react-toastify'

function Calendar({startRental, setStartRental, endRental, setEndRental}) {
  const [formattedStartDate, setFormattedStartDate] = useState('')
  const [formattedEndDate, setFormattedEndDate] = useState('')

  // Initial setup for dates
  useEffect(() => {
    // Initial setup for start date
    let date = new Date()
    setFormattedStartDate(formatDateOnly(date))

    // Initial setup for end date (same day allowed)
    setFormattedEndDate(formatDateOnly(date))
  }, [])

  // Format the date to "YYYY-MM-DD" format for date input
  const formatDateOnly = (date) => {
    if (!(date instanceof Date)) {
      console.error('Invalid date provided to formatDateOnly:', date)
      return null
    }
    let timezoneOffset = date.getTimezoneOffset() * 60000
    let localDate = new Date(date - timezoneOffset)
    return localDate.toISOString().slice(0, 10)
  }

  // Add days to a date
  const addDays = (baseDate, days) => {
    let date = new Date(baseDate)
    date.setDate(date.getDate() + days)
    return formatDateOnly(date)
  }

  // Handles changing the START date
  const handleStartDateChange = (event) => {
    const selectedDate = event.target.value
    setStartRental(selectedDate)

    // Set end date minimum to same day (allow same-day rentals)
    setFormattedEndDate(selectedDate)
  }

  // Handles changing the END date
  const handleEndDateChange = (event) => {
    const selectedDate = event.target.value
    const currentStart = new Date(startRental)
    const newEnd = new Date(selectedDate)

    // End date must be same day or later
    if (newEnd >= currentStart) {
      setEndRental(selectedDate)
    } else {
      toast.warn(`📆 Enddatum muss am selben Tag oder später sein.`, {
        "autoClose": 2000
      })
    }
  }

  return (
    <div className='Calendar bg-fp-dark-50 rounded-lg shadow border border-fp-cyan/20 p-4'>
      <div className='mb-4'>
        <label htmlFor="start-date" className='block text-sm font-bold text-fp-silver mb-2'>Startdatum</label>
        <input
          type="date"
          id="start-date"
          name="start-date"
          className='calendar-input mt-1 block w-full rounded-md bg-fp-dark border-fp-cyan/30 text-fp-silver shadow-sm focus:border-fp-cyan focus:ring focus:ring-fp-cyan/20 focus:ring-opacity-50 hover:cursor-pointer p-2'
          style={{ colorScheme: 'dark' }}
          value={startRental}
          onChange={handleStartDateChange}
          min={formattedStartDate}
          max={startRental ? addDays(startRental, 365) : undefined}
        />
    </div>

      {startRental ? <div className='mb-4'>
        <label htmlFor="end-date" className='block text-sm font-bold text-fp-silver mb-2'>Enddatum</label>
        <input
          type="date"
          id="end-date"
          name="end-date"
          className='calendar-input mt-1 block w-full rounded-md bg-fp-dark border-fp-cyan/30 text-fp-silver shadow-sm focus:border-fp-cyan focus:ring focus:ring-fp-cyan/20 focus:ring-opacity-50 hover:cursor-pointer p-2'
          style={{ colorScheme: 'dark' }}
          value={endRental}
          onChange={handleEndDateChange}
          min={formattedEndDate}
          max={startRental ? addDays(startRental, 365) : undefined}
          disabled={!formattedEndDate}
        />
      </div>
      : <span className="text-fp-silver/70 text-sm">Bitte zuerst Startdatum wählen</span>}
    </div>
  )
}

export default Calendar;