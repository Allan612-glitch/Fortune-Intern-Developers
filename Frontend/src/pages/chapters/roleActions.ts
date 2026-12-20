import type { Executive } from "../../services/chapters"

/** Match the existing student application rule without changing directory records. */
export function availableRoleSeats(seats: Executive[]): Executive[] {
  return seats.filter((seat) => seat.status === "seat")
}

export function canExportDirectory(isAdmin: boolean): boolean {
  return isAdmin === true
}
