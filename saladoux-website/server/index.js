import { readConfig } from './config.js'
import { start } from './start.js'

try {
  await start(readConfig())
} catch (error) {
  // Problems with the settings or the launch list are written for people. Anything else needs the full trace.
  console.error(/^Cannot (start|go live)/.test(error.message) ? error.message : error)
  process.exit(1)
}
