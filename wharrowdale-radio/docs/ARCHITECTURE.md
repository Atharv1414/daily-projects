# Architecture: Wharrowdale Radio

```mermaid
flowchart TD
    Data[data/shows.js<br/>28 shows, slots, genres, licence commitments] --> Build[lib/schedule.js buildWeek<br/>sorted broadcasts in minutes of the week]
    Build --> Check[checkWeek: no gaps, no overlaps<br/>enforced by a unit test]
    Clock[lib/time.js<br/>Europe/London via Intl] --> Pages
    Build --> Pages
    Router[lib/router.jsx<br/>History API + query state] --> Pages
    subgraph Pages
      Home[Listen: on air card + TuningScale]
      Sched[Schedule: DayWheel + list, or week grid]
      Shows[Shows + show pages + playlists]
      Mine[My week: localStorage + .ics export]
      Prom[Our promises: commitments computed from the schedule]
      Inv[Get involved: validated form]
    end
```

## Decisions and trade-offs

| Decision | Chose | Rejected | Why |
|---|---|---|---|
| Time model | One integer, "minute of the week" (Mon 00:00 = 0) | `Date` objects per broadcast | A radio schedule repeats weekly; integers make "what is on at X", wrapping from Sunday to Monday and binary search trivial. Real dates appear only at the edges: reading the UK clock and writing the calendar file. |
| Station time | `Intl.DateTimeFormat` with `timeZone: 'Europe/London'` | The browser's local time | A listener in Spain should see what is on air in Wharrowdale, and British Summer Time must be handled. A test covers both GMT and BST. |
| The tuner | A whole-week SVG that slides behind a fixed needle, drawn three times for seamless wrap | A range input; a circular knob | It reads like the glass scale of an old wireless and works at any width: a phone just sees fewer hours either side of the needle. For assistive tech it is a `role="slider"` with a spoken `aria-valuetext` ("Tuesday 21:30, Jazz at the Co-op") and full keyboard control. |
| Routing | A 70-line History API router | React Router | Six routes and query strings; owning it keeps the bundle small and lets every page move focus to its heading after navigation. |
| Shareable state | Dial position (`?tune=thu-1930`), schedule day, view and genres, and show search live in the URL | Component state | People share "it's on at this time" links; reload and back/forward just work. |
| My week | `localStorage`, synced across tabs via the `storage` event | Accounts | Nothing is sent anywhere, which the footer promises. |
| Calendar export | Hand-written RFC 5545 with weekly `RRULE`, `TZID=Europe/London`, escaping and 75-octet folding | A library | Small, testable, and shows the details (midnight endings roll to the next date; folding never splits a UTF-8 character). |
| Licence figures | Computed from the schedule data on every load | Hard-coded numbers | If someone edits the schedule, the "promises" page tells the truth automatically. |

## Accessibility

- Skip link, landmarks, `aria-current` on navigation, focus moved to each page's `h1` on route change.
- Forms follow the GOV.UK pattern: error summary that takes focus with links to fields, inline messages tied with `aria-describedby`, `aria-invalid`.
- The day wheel is decorative-with-summary (`role="img"` plus a full text label); the same information is in the list beside it.
- Colour is never the only signal: tones are always paired with text (talk share, labels, key).
- Playwright runs axe on ten URLs in light and dark, on desktop and phone, and asserts no sideways scrolling.

## Limitations and next steps

- The schedule is static data; a real station would load it from a CMS and show one-off changes (bank holidays, outside broadcasts).
- No audio stream: the "listen" page shows what is on rather than playing it.
- The calendar export assumes the weekly schedule holds indefinitely.
