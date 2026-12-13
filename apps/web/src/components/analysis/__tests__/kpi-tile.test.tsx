import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { KpiTile } from '../kpi-tile'

vi.mock('@/i18n/navigation', () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  )
}))

describe('KpiTile', () => {
  it('renders null as the named empty state and never as zero', () => {
    render(
      <KpiTile label="Our price index" value={null} emptyText="No approved price in this period" />
    )

    expect(screen.getByText('No approved price in this period')).toBeInTheDocument()
    expect(screen.queryByText('0')).not.toBeInTheDocument()
  })

  it('renders zero as zero', () => {
    render(
      <KpiTile label="Features where we lead" value="0" emptyText="No approved feature data" />
    )

    expect(screen.getByText('0')).toBeInTheDocument()
    expect(screen.queryByText('No approved feature data')).not.toBeInTheDocument()
  })

  it('renders a navigation affordance with no count for the review queue', () => {
    const { container } = render(
      <KpiTile
        label="Review queue"
        value={null}
        emptyText="Review pending records in the review queue."
        href="/en/app/review"
        openLabel="Open review queue"
        note="Pending work lives in the review queue."
      />
    )

    const link = screen.getByRole('link', { name: /review queue/i })
    expect(link).toHaveAttribute('href', '/en/app/review')
    expect(screen.getByText('Open review queue')).toBeInTheDocument()
    expect(screen.getByText('Review pending records in the review queue.')).toBeInTheDocument()
    // No numeric KPI value is rendered (FR-016a: review_queue.count is always null / no count).
    expect(container.querySelectorAll('.tabular-nums')).toHaveLength(0)
  })
})
