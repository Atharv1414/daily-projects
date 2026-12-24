/**
 * The six exploded drawings. Each part has the id the API uses, where it goes when the thing is
 * pulled apart (`by`, in drawing units) and where its number sits (`pin`). Parts are listed from
 * back to front. A part with no id is only there to hold the others together.
 *
 * Classes set the colours (see _drawing.scss), so the drawings follow the light and dark themes.
 */
export const SIZE = { width: 480, height: 520 }

const toaster = {
  axis: [[240, 60, 240, 480]],
  parts: [
    {
      id: 'element',
      by: [0, 28],
      pin: [150, 262],
      shape: (
        <>
          <rect className="d-metal" x="136" y="212" width="208" height="112" rx="4" />
          <path className="d-hot" d="M154 232h172M326 248H154M154 264h172M326 280H154M154 296h172M154 248v16M326 232v16M326 264v16M154 280v16" />
          <circle className="d-dark" cx="154" cy="232" r="4" />
          <circle className="d-dark" cx="326" cy="296" r="4" />
        </>
      ),
    },
    {
      id: 'tray',
      by: [0, 118],
      pin: [128, 344],
      shape: (
        <>
          <path className="d-metal" d="M126 332h228l-8 18H134z" />
          <path className="d-line" d="M150 341h28M196 339h12M226 342h34M282 339h20" />
          <rect className="d-dark" x="214" y="348" width="52" height="9" rx="4" />
        </>
      ),
    },
    {
      id: 'lead',
      by: [-26, 70],
      pin: [66, 372],
      shape: (
        <>
          <path className="d-cable" d="M118 330c-40 0-52 22-44 48" />
          <rect className="d-dark" x="52" y="376" width="42" height="34" rx="8" />
          <path className="d-pin" d="M62 410v14M84 410v14M73 410v9" />
        </>
      ),
    },
    {
      id: 'case',
      by: [0, -104],
      pin: [128, 206],
      shape: (
        <>
          <path className="d-body" d="M104 226c0-24 16-38 40-38h192c24 0 40 14 40 38v92c0 10-6 16-16 16H120c-10 0-16-6-16-16z" />
          <path className="d-dark" d="M150 188h180v7H150z" />
          <path className="d-line" d="M128 300h224M128 310h224" />
          <path className="d-shine" d="M126 220c2-10 8-14 18-14h40" />
          <rect className="d-dark" x="122" y="334" width="26" height="8" rx="3" />
          <rect className="d-dark" x="332" y="334" width="26" height="8" rx="3" />
        </>
      ),
    },
    {
      id: 'lever',
      by: [52, -20],
      pin: [412, 222],
      shape: (
        <>
          <path className="d-line" d="M376 222v70" />
          <path className="d-metal" d="M372 232h14v8h-14z" />
          <rect className="d-accent" x="384" y="224" width="30" height="24" rx="7" />
        </>
      ),
    },
    {
      id: 'dial',
      by: [56, 62],
      pin: [398, 314],
      shape: (
        <>
          <circle className="d-metal" cx="384" cy="300" r="17" />
          <circle className="d-dark" cx="384" cy="300" r="10" />
          <path className="d-mark" d="M384 300v-9" />
        </>
      ),
    },
  ],
}

const kettle = {
  axis: [[236, 50, 236, 490]],
  parts: [
    {
      id: 'base',
      by: [0, 64],
      pin: [122, 416],
      shape: (
        <>
          <path className="d-cable" d="M340 418c34 0 40 14 62 14" />
          <path className="d-dark" d="M118 408h236c8 0 12 6 12 12v6H106v-6c0-6 4-12 12-12z" />
          <rect className="d-metal" x="216" y="398" width="40" height="11" rx="3" />
        </>
      ),
    },
    {
      id: 'element',
      by: [0, 26],
      pin: [140, 384],
      shape: (
        <>
          <ellipse className="d-metal" cx="236" cy="384" rx="106" ry="15" />
          <ellipse className="d-hot" cx="236" cy="383" rx="76" ry="9" />
          <ellipse className="d-hot" cx="236" cy="383" rx="40" ry="4" />
        </>
      ),
    },
    {
      id: null,
      by: [0, -34],
      shape: (
        <>
          <path className="d-handle" d="M322 196c62-8 86 18 82 66-3 40-22 72-56 82" />
          <path className="d-body" d="M156 176h160c6 0 10 4 11 10l22 190c1 8-4 14-12 14H135c-8 0-13-6-12-14l22-190c1-6 5-10 11-10z" />
          <path className="d-body" d="M147 190l-44-12 30 74z" />
          <path className="d-shine" d="M172 200l-14 130" />
        </>
      ),
    },
    {
      id: 'window',
      by: [-104, -34],
      pin: [206, 330],
      shape: (
        <>
          <path className="d-glass" d="M196 220h22v128h-22c-6 0-9-4-9-9V229c0-5 3-9 9-9z" />
          <path className="d-water" d="M187 284h31v64h-22c-6 0-9-4-9-9z" />
          <path className="d-line" d="M204 240h14M204 262h14M204 306h14M204 328h14" />
        </>
      ),
    },
    {
      id: 'lid',
      by: [0, -96],
      pin: [162, 164],
      shape: (
        <>
          <path className="d-accent" d="M158 176c4-22 36-34 78-34s74 12 78 34z" />
          <rect className="d-dark" x="222" y="126" width="28" height="17" rx="8" />
          <path className="d-metal" d="M308 170h20v9h-20z" />
        </>
      ),
    },
    {
      id: 'switch',
      by: [46, -64],
      pin: [398, 172],
      shape: (
        <>
          <path className="d-dark" d="M340 180h44c8 0 12 6 12 12v8h-56z" />
          <path className="d-accent" d="M352 170h26l6 11h-38z" />
        </>
      ),
    },
  ],
}

const lamp = {
  axis: [[150, 86, 440, 376]],
  parts: [
    {
      id: 'weight',
      by: [0, 54],
      pin: [104, 440],
      shape: (
        <>
          <path className="d-body" d="M92 424c0-22 38-34 88-34s88 12 88 34v10H92z" />
          <path className="d-dark" d="M92 434h176v8H92z" />
        </>
      ),
    },
    {
      id: 'switch',
      by: [84, 30],
      pin: [258, 402],
      shape: (
        <>
          <rect className="d-metal" x="214" y="392" width="30" height="14" rx="7" />
          <circle className="d-accent" cx="229" cy="394" r="9" />
        </>
      ),
    },
    {
      id: 'springs',
      by: [-34, -14],
      pin: [92, 300],
      shape: (
        <>
          <path className="d-arm" d="M178 392L116 254L238 140" />
          <path className="d-spring" d="M166 372l-14-6 10-10-16-4 9-11-15-3 8-11-15-3 8-11-13-5" />
          <path className="d-spring" d="M134 250l4-14 11 8 1-16 12 6 1-15 12 5 0-14" />
          <circle className="d-dark" cx="116" cy="254" r="11" />
          <circle className="d-dark" cx="178" cy="391" r="9" />
          <circle className="d-dark" cx="238" cy="140" r="9" />
        </>
      ),
    },
    {
      id: 'holder',
      by: [36, 28],
      pin: [254, 194],
      shape: (
        <g transform="translate(246 148) rotate(45)">
          <circle className="d-glow" cx="70" cy="0" r="24" />
          <path className="d-metal" d="M30 -11h20v22H30z" />
          <path className="d-dark" d="M0 -14h32v28H0z" />
          <path className="d-line" d="M35 -11v22M40 -11v22M45 -11v22" />
        </g>
      ),
    },
    {
      id: 'shade',
      by: [104, 96],
      pin: [312, 154],
      shape: (
        <g transform="translate(246 148) rotate(45)">
          <path className="d-accent" d="M-4 -20c0-4 3-6 7-6h18l74 -44c4-2 8 0 8 5v130c0 5-4 7-8 5L21 26H3c-4 0-7-2-7-6z" />
          <path className="d-shine" d="M26 -16l66 -38" />
        </g>
      ),
    },
  ],
}

const radio = {
  axis: [
    [240, 70, 240, 480],
    [40, 300, 440, 300],
  ],
  parts: [
    {
      id: 'aerial',
      by: [0, -84],
      pin: [398, 132],
      shape: (
        <>
          <path className="d-rod" d="M352 226L404 108" />
          <path className="d-rod-thin" d="M404 108l18-41" />
          <circle className="d-dark" cx="423" cy="64" r="6" />
          <circle className="d-metal" cx="352" cy="224" r="9" />
        </>
      ),
    },
    {
      id: 'contacts',
      by: [0, 92],
      pin: [160, 382],
      shape: (
        <>
          <rect className="d-metal" x="156" y="352" width="168" height="40" rx="6" />
          <rect className="d-accent" x="166" y="358" width="66" height="28" rx="5" />
          <rect className="d-dark" x="232" y="366" width="6" height="12" />
          <rect className="d-accent" x="244" y="358" width="66" height="28" rx="5" />
          <rect className="d-dark" x="310" y="366" width="6" height="12" />
        </>
      ),
    },
    {
      id: null,
      by: [0, 0],
      shape: (
        <>
          <path className="d-handle" d="M150 226c0-34 20-46 90-46s90 12 90 46" />
          <rect className="d-body" x="84" y="222" width="312" height="170" rx="20" />
          <circle className="d-hole" cx="166" cy="307" r="58" />
          <rect className="d-hole" x="248" y="246" width="126" height="58" rx="6" />
          <circle className="d-hole" cx="342" cy="346" r="17" />
          <path className="d-line" d="M252 334h50M252 346h50M252 358h50" />
        </>
      ),
    },
    {
      id: 'speaker',
      by: [-74, 34],
      pin: [106, 268],
      shape: (
        <>
          <circle className="d-dark" cx="166" cy="307" r="55" />
          <circle className="d-metal" cx="166" cy="307" r="43" />
          <circle className="d-dark" cx="166" cy="307" r="16" />
          <path className="d-line" d="M166 266v24M166 324v24M125 307h24M183 307h24" />
        </>
      ),
    },
    {
      id: 'dial',
      by: [44, -50],
      pin: [366, 254],
      shape: (
        <>
          <rect className="d-glass" x="250" y="248" width="122" height="54" rx="5" />
          <path className="d-line" d="M262 284h98M262 278v6M276 280v4M290 278v6M304 280v4M318 278v6M332 280v4M346 278v6M360 280v4" />
          <path className="d-needle" d="M307 254v42" />
        </>
      ),
    },
    {
      id: 'volume',
      by: [72, 66],
      pin: [368, 346],
      shape: (
        <>
          <circle className="d-dark" cx="342" cy="346" r="20" />
          <circle className="d-metal" cx="342" cy="346" r="12" />
          <path className="d-mark-dark" d="M342 346l7-8" />
        </>
      ),
    },
  ],
}

const chair = {
  axis: [
    [150, 60, 150, 490],
    [330, 60, 330, 490],
  ],
  parts: [
    {
      id: 'legs',
      by: [0, 62],
      pin: [120, 424],
      shape: (
        <>
          <path className="d-wood-dark" d="M176 322h16l-4 118h-10zM288 322h16l-2 118h-10z" />
          <path className="d-wood" d="M136 322h22l-10 140h-16zM322 322h22l4 140h-16z" />
          <path className="d-wood-dark" d="M146 386h190v11H145z" />
        </>
      ),
    },
    {
      id: 'spindles',
      by: [0, -30],
      pin: [180, 220],
      shape: (
        <path
          className="d-wood"
          d="M172 138h10l2 158h-14zM206 138h10l2 158h-14zM239 138h10l2 158h-14zM274 138h10l2 158h-14zM305 138h10l-2 158h-14z"
        />
      ),
    },
    {
      id: 'rail',
      by: [0, -74],
      pin: [128, 124],
      shape: (
        <>
          <path className="d-wood-dark" d="M136 148h18l4 150h-18zM326 148h18l-4 150h-18z" />
          <path className="d-accent" d="M122 118c70-26 166-26 236 0l-6 38c-68-20-156-20-224 0z" />
        </>
      ),
    },
    {
      id: 'seat',
      by: [0, 8],
      pin: [118, 312],
      shape: (
        <>
          <path className="d-body" d="M132 290h216l22 28c2 4 0 8-6 8H116c-6 0-8-4-6-8z" />
          <path className="d-shine" d="M146 302h120" />
        </>
      ),
    },
  ],
}

const jumper = {
  axis: [[240, 50, 240, 490]],
  parts: [
    {
      id: 'elbow',
      by: [44, 0],
      mirror: true,
      pin: [384, 262],
      shape: (
        <>
          <path className="d-body" d="M320 146c32 6 48 26 56 62l30 142-46 12-52-150z" />
          <ellipse className="d-accent" cx="372" cy="258" rx="17" ry="25" transform="rotate(-14 372 258)" />
          <ellipse className="d-stitch" cx="372" cy="258" rx="12" ry="20" transform="rotate(-14 372 258)" />
        </>
      ),
    },
    {
      id: 'cuff',
      by: [52, 66],
      mirror: true,
      pin: [386, 380],
      shape: (
        <>
          <path className="d-knit" d="M360 362l46-12 7 30-46 12z" />
          <path className="d-rib" d="M369 362l7 27M379 359l7 28M389 356l7 28M399 354l7 28" />
        </>
      ),
    },
    {
      id: 'body',
      by: [0, 24],
      pin: [196, 330],
      shape: (
        <>
          <path className="d-body" d="M160 146c22-10 42-14 50-14h60c8 0 28 4 50 14l4 262H156z" />
          <path className="d-knit" d="M156 408h168v30H156z" />
          <path className="d-rib" d="M172 410v26M188 410v26M204 410v26M220 410v26M236 410v26M252 410v26M268 410v26M284 410v26M300 410v26" />
          <path className="d-band" d="M158 236l14-14 14 14 14-14 14 14 14-14 14 14 14-14 14 14 14-14 14 14 14-14 14 14" />
          <circle className="d-dark" cx="214" cy="346" r="6" />
          <circle className="d-dark" cx="238" cy="366" r="4" />
        </>
      ),
    },
    {
      id: 'seam',
      by: [22, 10],
      mirror: true,
      pin: [336, 300],
      shape: <path className="d-thread" d="M322 214l2 190" />,
    },
    {
      id: 'collar',
      by: [0, -62],
      pin: [202, 124],
      shape: (
        <>
          <path className="d-knit" d="M200 134c4-22 18-32 40-32s36 10 40 32c-10 18-24 24-40 24s-30-6-40-24z" />
          <path className="d-hole" d="M212 132c4-10 14-14 28-14s24 4 28 14c-6 8-16 12-28 12s-22-4-28-12z" />
        </>
      ),
    },
  ],
}

export const drawings = { toaster, kettle, lamp, radio, chair, jumper }
