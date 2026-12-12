type ActiveFilterItem = {
  label: string
  value: string
}

export function ActiveFilters({
  heading,
  items
}: {
  heading: string
  items: ActiveFilterItem[]
}) {
  return (
    <section aria-label={heading} className="rounded-lg border bg-card/40 px-md py-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{heading}</p>
      <dl className="mt-xs flex flex-wrap gap-x-lg gap-y-xs text-sm">
        {items.map((item) => (
          <div key={item.label} className="flex gap-xs">
            <dt className="text-muted-foreground">{item.label}</dt>
            <dd className="font-medium">{item.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
