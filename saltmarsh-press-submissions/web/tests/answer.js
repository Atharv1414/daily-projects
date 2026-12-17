/**
 * Answers like the API, from responses recorded from the real API (contract/examples.json).
 * Plain JavaScript with no test-runner imports, so the unit tests and the Playwright tests
 * share exactly the same fake.
 */
export function makeAnswer(contract) {
  const who = {
    [contract.tokens.reader]: contract.me_reader,
    [contract.tokens.editor]: contract.me_editor,
  }
  const no = (status, code, message, details = []) => [status, { error: { code, message, details } }]
  return function answer(path, { method = 'GET', body, token } = {}) {
    const bare = path.split('?')[0]
    if (bare === '/stats') return [200, contract.stats]
    if (bare === '/windows') return [200, contract.windows]
    if (method === 'POST' && bare === '/submissions') {
      if (body?.email === contract.submission.request.email && body?.title === 'Twice') return [409, contract.duplicate.response]
      return [201, contract.submission.response]
    }
    if (method === 'POST' && (bare === '/status' || bare === '/withdraw')) {
      const { ref, token: t } = contract.status_demo
      if (body?.ref !== ref || body?.token !== t) return no(401, 'unauthorised', "That reference and token don't match a submission.")
      if (bare === '/withdraw') {
        return [200, { ...contract.status, status: { label: 'Withdrawn', explanation: 'You withdrew this submission.' } }]
      }
      return [200, contract.status]
    }
    const person = who[token]
    if (!person) return no(401, 'unauthorised', "We don't recognise that reader token.")
    if (bare === '/me') return [200, person]
    if (bare === '/queue') return [200, contract.queue]
    if (method === 'POST' && bare === '/queue/claim') return [200, contract.claim]
    if (method === 'POST' && bare.endsWith('/release')) return [204, null]
    if (method === 'POST' && bare.endsWith('/read')) return [201, contract.read.response]
    if (bare.startsWith('/desk')) {
      if (person.role !== 'editor') return no(403, 'forbidden', 'Only editors can do that.')
      if (bare === '/desk/calibration') return [200, contract.calibration]
      if (method === 'POST' && bare.endsWith('/decision')) return [200, { ref: bare.split('/')[2], status: body.decision }]
      const genre = new URLSearchParams(path.split('?')[1] ?? '').get('genre')
      const items = genre ? contract.desk.items.filter((i) => i.genre === genre) : contract.desk.items
      return [200, { ...contract.desk, genre, items, total: genre ? items.length : contract.desk.total }]
    }
    return no(404, 'not_found', `not recorded: ${path}`)
  }
}
