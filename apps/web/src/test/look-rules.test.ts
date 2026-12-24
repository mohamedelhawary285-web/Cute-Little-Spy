// @vitest-environment node
import { join } from 'node:path'

import { ESLint } from 'eslint'
import { beforeAll, describe, expect, it } from 'vitest'

/** FR-076: no screen may contain a colour, font or size of its own. */
const appRoot = join(__dirname, '..', '..')
let eslint: ESLint

async function problems(code: string): Promise<number> {
  const [result] = await eslint.lintText(code, {
    filePath: join(appRoot, 'src', 'components', 'look-sample.tsx')
  })
  return (result?.messages ?? []).filter((m) => m.ruleId === 'no-restricted-syntax').length
}

beforeAll(async () => {
  eslint = new ESLint({ cwd: appRoot })
  await problems('export const warm = 1')
}, 60_000)

describe('the look rules', () => {
  it.each([
    ['a hex colour in a class', 'export const A = () => <p className="text-[#ff0000]" />'],
    ['a hex colour in any string', "export const a = '#5C505D'"],
    ['a hex colour in a template', 'export const a = (x: string) => `${x} #fff`'],
    ['a colour function', "export const a = 'rgb(0 0 0 / 0.5)'"],
    ['a size in a class', 'export const A = () => <p className="text-[13px]" />'],
    ['a size in a conditional class', "export const a = (x: boolean) => (x ? 'p-[3px]' : '')"],
    ['a size in a string', "export const a = '1px solid var(--border)'"],
    ['a size in a template', 'export const a = (x: string) => `${x} 12px`'],
    ['a number in a style', 'export const A = () => <p style={{ height: 280 }} />'],
    ['a font size in an object', 'export const a = { fontSize: 12 }'],
    ['a font in an object', "export const a = { fontFamily: 'Arial' }"],
    ['a Tailwind palette colour', 'export const A = () => <p className="bg-red-500" />'],
    ['white', 'export const A = () => <p className="hover:text-white" />']
  ])('refuse %s', async (_name, code) => {
    expect(await problems(code)).toBeGreaterThan(0)
  })

  it.each([
    ['token classes', 'export const A = () => <p className="bg-card p-md text-sm" />'],
    ['a token in a string', "export const a = { fontSize: 'var(--text-xs)' }"],
    ['a page anchor', 'export const A = () => <a href="#prices-heading">x</a>'],
    ['an ordinary number', 'export const a = { limit: 280 }'],
    ['words that start like a colour', "export const a = 'text-whitespace backdrop'"]
  ])('allow %s', async (_name, code) => {
    expect(await problems(code)).toBe(0)
  })
})
