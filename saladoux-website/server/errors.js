/** An error whose message is written for the person who caused it. */
export class Refusal extends Error {
  constructor(status, message, fields) {
    super(message)
    this.status = status
    this.fields = fields
  }
}
