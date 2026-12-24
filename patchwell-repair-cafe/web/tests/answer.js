/**
 * Answers like the API, starting from responses recorded from the real one
 * (contract/examples.json) and remembering what was booked and mended since. Plain JavaScript with
 * no test-runner imports, so the unit tests and the browser tests share exactly the same fake.
 */
export function makeAnswer(contract) {
  const state = structuredClone(contract)
  const tickets = new Map([[contract.ticket.ref, { ticket: { ...contract.ticket }, code: contract.ticket_code }]])
  const no = (status, code, message, details = []) => [status, { error: { code, message, details } }]
  const slots = () => state.board.people.flatMap((p) => p.slots)

  return function answer(path, { method = 'GET', body, headers = {} } = {}) {
    const [bare, query = ''] = path.split('?')
    const params = new URLSearchParams(query)
    if (bare === '/home') return [200, state.home]
    if (bare === '/items') return [200, state.items]
    if (bare === '/times') return [200, state.times[params.get('session')][params.get('item')]]
    if (bare === '/ledger') {
      if (params.get('q') === 'moth') return [200, state.ledger_moth]
      if (params.get('q')) return [200, { total: 0, page: 1, pages: 1, entries: [] }]
      const entries = state.ledger.entries.filter((e) =>
        ['item', 'part', 'outcome'].every((name) => !params.get(name) || e[name] === params.get(name)))
      return [200, { ...state.ledger, entries, page: Number(params.get('page') ?? 1) }]
    }
    if (method === 'POST' && bare === '/bookings') {
      if (body.name === 'Too Late') return [409, state.slot_taken]
      const ticket = { ...state.booking.response, ...body, start: body.start ?? '10:30' }
      const code = ticket.token
      delete ticket.token
      tickets.set(ticket.ref, { ticket, code })
      return [201, { ...ticket, token: code }]
    }
    if (bare.startsWith('/bookings/')) {
      const found = tickets.get(decodeURIComponent(bare.split('/')[2]).toUpperCase())
      if (!found || found.code !== headers['x-ticket-code']?.toUpperCase()) return [401, state.ticket_refused]
      if (method === 'DELETE') {
        tickets.delete(found.ticket.ref)
        return [204, null]
      }
      return [200, found.ticket]
    }
    if (bare.startsWith('/bench')) {
      if (headers.authorization !== `Bearer ${contract.bench_token}`) return [401, state.board_refused]
      if (bare === '/bench') return [200, state.board]
      const [, , id, verb] = bare.split('/')
      const slot = slots().find((s) => s.id === decodeURIComponent(id))
      if (verb === 'start') slot.status = 'mending'
      else Object.assign(slot, { status: 'done', outcome: body.outcome })
      return [200, { id: slot.id, status: slot.status }]
    }
    return no(404, 'not_found', `not recorded: ${path}`)
  }
}
