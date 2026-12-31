import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, expect, it } from 'vitest'

import type { RegionRow } from '@/lib/admin/region-tree'

import { RegionChoice } from '../admin/region-choice'

afterEach(cleanup)

const region = (id: string, name: string): RegionRow => ({
  id,
  name,
  other: '',
  nameEn: name,
  nameAr: '',
  country: 'SA',
  parentId: null,
  level: 0,
  below: false
})
const ROWS = [region('r', 'Riyadh'), region('j', 'Jeddah'), region('d', 'Dammam')]

function Choice() {
  const [chosen, setChosen] = useState(['r'])
  return (
    <RegionChoice
      rows={ROWS}
      find="Find"
      noMatch={(search) => `No ${search}`}
      isChosen={(row) => chosen.includes(row.id)}
      invalid={false}
    >
      {(row) => (
        <input
          type="checkbox"
          aria-label={row.name}
          checked={chosen.includes(row.id)}
          onChange={(event) =>
            setChosen(
              event.target.checked ? [...chosen, row.id] : chosen.filter((id) => id !== row.id)
            )
          }
        />
      )}
    </RegionChoice>
  )
}

const names = () => screen.getAllByRole('checkbox').map((box) => box.getAttribute('aria-label'))
const search = (value: string) =>
  fireEvent.change(screen.getByRole('searchbox'), { target: { value } })

it('keeps a region that was just unticked, with its focus, until the next search', () => {
  render(<Choice />)
  search('Jed')
  expect(names()).toEqual(['Riyadh', 'Jeddah'])

  const riyadh = screen.getByRole('checkbox', { name: 'Riyadh' })
  riyadh.focus()
  fireEvent.click(riyadh)
  expect(names()).toEqual(['Riyadh', 'Jeddah'])
  expect(riyadh).toHaveFocus()
  expect(riyadh).not.toBeChecked()

  search('Jedd')
  expect(names()).toEqual(['Jeddah'])
})
