/** Something went wrong, in words that can be shown. `details` names the fields to fix. */
export class ApiError extends Error {
  constructor(status, { code = 'unknown', message, details = [] } = {}) {
    super(message ?? 'Something went wrong at our end. Please try again.')
    this.status = status
    this.code = code
    this.details = details
  }
}
