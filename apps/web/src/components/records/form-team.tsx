'use client'

import { createContext, useContext, type ReactNode } from 'react'

const FormTeam = createContext<string | null>(null)

/** Tells the forms of a page which team it was drawn for (spec 002 T064, R12). */
export function FormTeamProvider({ id, children }: { id: string | null; children: ReactNode }) {
  return <FormTeam value={id}>{children}</FormTeam>
}

export const useFormTeam = () => useContext(FormTeam)
