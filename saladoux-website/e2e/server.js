import { readConfig } from '../server/config.js'
import { start } from '../server/start.js'

/** The built site on an empty database, starting at Tuesday 5 January 2027, 11.02am in Exeter, so every run sees the same day. */
const opened = Date.now()
const TUESDAY = new Date('2027-01-05T11:02:00Z').getTime()
await start(readConfig({ NODE_ENV: 'production', PORT: process.argv[2], DATABASE: ':memory:', STAFF_PASSWORD: 'paris-street-demo' }), () => new Date(TUESDAY + Date.now() - opened))
