/** The ship's measurements, ports and vehicles come from the API, so they are written down once. */
import { createContext, useContext } from 'react'

export const ShipContext = createContext({ data: null, error: null, loading: true })

export function useShip() {
  return useContext(ShipContext)
}

export function portName(ship, code) {
  return ship?.ports.find((p) => p.code === code)?.name ?? code
}

export function vehicleName(ship, code) {
  return ship?.vehicles.find((v) => v.code === code)?.name ?? 'Vehicle'
}
