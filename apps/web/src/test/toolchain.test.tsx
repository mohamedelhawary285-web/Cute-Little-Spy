import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

/**
 * Proves the component test stack works end to end: JSX transform, jsdom and
 * Testing Library. The application itself has no components yet — the screens
 * arrive with the app-shell specification.
 */
function Probe() {
  return <span data-testid="probe">ok</span>
}

describe('component test stack', () => {
  it('renders a TSX component', () => {
    render(<Probe />)
    expect(screen.getByTestId('probe')).toBeInTheDocument()
  })
})
