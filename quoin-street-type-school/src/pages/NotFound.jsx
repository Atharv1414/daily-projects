import { Metal } from '../components/Metal.jsx'
import { fromText, lineWidth } from '../lib/type.js'

export default function NotFound() {
  const line = fromText('404')
  return (
    <div className="page-head lost">
      <h1 tabIndex={-1}>This page has been distributed</h1>
      <p>That is what printers call putting the type back in the case when a job is finished. Whatever was here, its letters are something else by now.</p>
      <div className="lost__type"><Metal lines={[line]} measure={lineWidth(line)} label="404 in metal type, upside down" /></div>
      <a className="button" href="#/">Start again</a>
    </div>
  )
}
