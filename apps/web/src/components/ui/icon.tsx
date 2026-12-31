const PATHS = {
  plus: 'M12 5v14M5 12h14',
  minus: 'M5 12h14',
  pin: 'M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11zM12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z',
  covered: 'M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11zM9 10l2 2 4-4',
  camera: 'M4 8h3l2-3h6l2 3h3v11H4zM12 16.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z',
  up: 'M12 19V5M6 11l6-6 6 6',
  down: 'M12 5v14M6 13l6 6 6-6',
  same: 'M5 9h14M5 15h14',
  clock: 'M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z',
  menu: 'M4 7h16M4 12h16M4 17h16',
  open: 'M6 9l6 6 6-6',
  home: 'M4 11l8-7 8 7v9h-5v-6H9v6H4z',
  eye: 'M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
  compare: 'M4 4h7v7H4zM13 13h7v7h-7zM11 7h6v6',
  alert: 'M12 7.5v5.5M12 16.3v.01M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z',
  done: 'M8 12.3l2.8 2.8 5.4-5.6M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z',
  choose: 'M8 9.5l4-4 4 4M8 14.5l4 4 4-4',
  next: 'M9 5l7 7-7 7',
  close: 'M6 6l12 12M18 6L6 18',
  mail: 'M3.5 6h17v12h-17zM4 6.5l8 6.5 8-6.5',
  people:
    'M10.5 10.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM3.8 19.5a6.7 6.7 0 0 1 13.4 0M16.5 4.1a3.5 3.5 0 0 1 0 6.3M17.9 13.6a6.7 6.7 0 0 1 2.3 5.9',
  busy: 'M12 3v4M18.4 5.6l-2.8 2.8M21 12h-4M18.4 18.4l-2.8-2.8M12 21v-4M5.6 18.4l2.8-2.8M3 12h4M5.6 5.6l2.8 2.8'
} as const

/** A small line drawing. Always beside words, so a screen reader skips it. */
export function Icon({ name, className }: { name: keyof typeof PATHS; className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`size-4 shrink-0 ${className ?? ''}`}
    >
      <path d={PATHS[name]} />
    </svg>
  )
}
