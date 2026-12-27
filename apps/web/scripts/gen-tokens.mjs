#!/usr/bin/env node
/**
 * Builds the design-token artefacts from `design/tokens.json`.
 *
 * Both outputs are committed and regenerated — never hand-edited:
 *   src/styles/tokens.css    the raw token values as CSS custom properties: a
 *                             `:root` block carrying the dark defaults, a
 *                             `[data-theme='light']` block, and the
 *                             `[dir='rtl']` / `[lang='ar']` directional blocks
 *   src/styles/globals.css   the Tailwind v4 `@theme` block that exposes those
 *                             custom properties as utilities — v4's
 *                             replacement for a JS preset, so there is no
 *                             `tailwind.config.ts` (D54)
 *
 * Run: pnpm gen:tokens
 */
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const appRoot = join(dirname(fileURLToPath(import.meta.url)), '..')
const tokensPath = join(appRoot, 'design', 'tokens.json')
const tokensCssPath = join(appRoot, 'src', 'styles', 'tokens.css')
const globalsCssPath = join(appRoot, 'src', 'styles', 'globals.css')

const kebab = (value) => value.replace(/([a-z0-9])([A-Z])/g, '$1-$2').toLowerCase()

const isLeaf = (node) =>
  node !== null && typeof node === 'object' && !Array.isArray(node) && '$value' in node

function collect(node, path, leaves) {
  for (const key of Object.keys(node).sort()) {
    if (key.startsWith('$')) continue
    const value = node[key]
    const nextPath = [...path, key]
    if (isLeaf(value)) {
      leaves.push({ path: nextPath, value: value.$value })
    } else if (value && typeof value === 'object' && !Array.isArray(value)) {
      collect(value, nextPath, leaves)
    }
  }
  return leaves
}

function toCssValue(value) {
  if (typeof value === 'string') return value
  if (typeof value === 'number') return String(value)
  if (Array.isArray(value)) {
    return value
      .map((item) => {
        const text = String(item)
        return /\s/.test(text) ? `"${text}"` : text
      })
      .join(', ')
  }
  if (value && typeof value === 'object') {
    const { color, offsetX, offsetY, blur, spread } = value
    const lengths = [offsetX, offsetY, blur, spread].filter((part) => part !== undefined)
    return [...lengths, color].filter(Boolean).join(' ')
  }
  return String(value)
}

function block(selector, declarations) {
  if (declarations.length === 0) return []
  return [`${selector} {`, ...declarations.map(([name, value]) => `  ${name}: ${value};`), '}']
}

const tokens = JSON.parse(await readFile(tokensPath, 'utf8'))

const colorGroup = tokens.color ?? {}
const themeNames = Object.keys(colorGroup)
  .filter((key) => !key.startsWith('$'))
  .filter(
    (key) => colorGroup[key] && typeof colorGroup[key] === 'object' && !isLeaf(colorGroup[key])
  )
  .sort()

if (themeNames.length === 0) {
  throw new Error('design/tokens.json: no colour themes found under "color"')
}

const defaultTheme = colorGroup.$defaultTheme ?? themeNames[0]

// Colour tokens keep the bare shadcn/ui names (`--background`, `--primary`),
// so the components shadcn generates later bind to the same custom properties.
const themeVars = new Map()
for (const theme of themeNames) {
  const leaves = collect(colorGroup[theme], ['color', theme], [])
  themeVars.set(
    theme,
    leaves.map((leaf) => ({ name: `--${kebab(leaf.path[2])}`, value: toCssValue(leaf.value) }))
  )
}

const baseVars = collect(tokens, [], [])
  .filter((leaf) => leaf.path[0] !== 'color')
  .map((leaf) => ({
    name: `--token-${leaf.path.map(kebab).join('-')}`,
    value: toCssValue(leaf.value)
  }))

const knownVars = new Set([
  ...baseVars.map((entry) => entry.name),
  ...[...themeVars.values()].flat().map((entry) => entry.name)
])

const rootDerived = []
if (knownVars.has('--token-font-latin'))
  rootDerived.push(['--token-font-default', 'var(--token-font-latin)'])
if (knownVars.has('--token-line-height-latin'))
  rootDerived.push(['--token-line-height-default', 'var(--token-line-height-latin)'])
if (knownVars.has('--token-letter-spacing-latin'))
  rootDerived.push(['--token-letter-spacing-default', 'var(--token-letter-spacing-latin)'])

const rtlDerived = []
if (knownVars.has('--token-font-arabic'))
  rtlDerived.push(['--token-font-default', 'var(--token-font-arabic)'])

const arabicDerived = []
if (knownVars.has('--token-line-height-arabic'))
  arabicDerived.push(['--token-line-height-default', 'var(--token-line-height-arabic)'])
if (knownVars.has('--token-letter-spacing-arabic'))
  arabicDerived.push(['--token-letter-spacing-default', 'var(--token-letter-spacing-arabic)'])

// ── src/styles/tokens.css ────────────────────────────────────────────────────
const tokensCss = [
  '/*',
  ' * GENERATED FILE — do not edit by hand.',
  ' * Source: design/tokens.json',
  ' * Regenerate with: pnpm gen:tokens',
  ' */',
  '',
  ...block(':root', [
    ...baseVars.map((entry) => [entry.name, entry.value]),
    ...(themeVars.get(defaultTheme) ?? []).map((entry) => [entry.name, entry.value]),
    ...rootDerived
  ]),
  ''
]

for (const theme of themeNames) {
  if (theme === defaultTheme) continue
  tokensCss.push(
    ...block(
      `[data-theme='${theme}']`,
      themeVars.get(theme).map((e) => [e.name, e.value])
    )
  )
  tokensCss.push('')
}

if (rtlDerived.length > 0) {
  tokensCss.push(...block("[dir='rtl']", rtlDerived))
  tokensCss.push('')
}
if (arabicDerived.length > 0) {
  tokensCss.push(...block("[lang='ar']", arabicDerived))
  tokensCss.push('')
}

// ── src/styles/globals.css ──────────────────────────────────────────────────
// Tailwind v4 is CSS-first: the theme is a `@theme` block, not a JS config.
// `inline` keeps the utilities pointing at the custom properties, so the
// light theme and the RTL overrides swap at runtime instead of at build time.
const themeEntries = []

for (const leaf of collect(colorGroup[defaultTheme], ['color', defaultTheme], [])) {
  const name = kebab(leaf.path[2])
  themeEntries.push([`--color-${name}`, `var(--${name})`])
}

const scaleTargets = {
  // Additive account-page groups (spec 002 T012): each feeds its namespace
  // under account-prefixed keys, so the existing utilities (and the pages
  // built on them) keep their values.
  accountFont: 'font',
  accountFontSize: 'text',
  accountLetterSpacing: 'tracking',
  accountLineHeight: 'leading',
  accountRadius: 'radius',
  font: 'font',
  fontSize: 'text',
  fontWeight: 'font-weight',
  lineHeight: 'leading',
  letterSpacing: 'tracking',
  spacing: 'spacing',
  radius: 'radius',
  shadow: 'shadow'
}

const scaleEntries = new Map()
for (const leaf of collect(tokens, [], [])) {
  const [group, name] = leaf.path
  if (group === 'color') continue
  const target = scaleTargets[group] ?? group
  const key = group.startsWith('account') ? `account-${kebab(name)}` : kebab(name)
  if (!scaleEntries.has(target)) scaleEntries.set(target, new Map())
  scaleEntries.get(target).set(key, `var(--token-${leaf.path.map(kebab).join('-')})`)
}

if (scaleEntries.has('font')) {
  scaleEntries.get('font').set('sans', 'var(--token-font-default)')
}
if (scaleEntries.has('leading')) {
  scaleEntries.get('leading').set('normal', 'var(--token-line-height-default)')
}

const globalsCss = [
  '/*',
  ' * GENERATED FILE — do not edit by hand.',
  ' * Source: design/tokens.json',
  ' * Regenerate with: pnpm gen:tokens',
  ' */',
  "@import 'tailwindcss';",
  "@import './tokens.css';",
  "@import 'tw-animate-css';",
  '',
  '/* Dark is the default theme (D47); light is opt-in through the attribute. */',
  "@custom-variant dark (&:where([data-theme='dark'], [data-theme='dark'] *));",
  '',
  '@theme inline {',
  // Tailwind's own colours, sizes, weights, corners and shadows are switched
  // off, so a class that is not a token draws nothing (spec 015 FR-076).
  ...['color', 'text', 'font-weight', 'radius', 'shadow'].map(
    (group) => `  --${group}-*: initial;`
  ),
  ...themeEntries.map(([name, value]) => `  ${name}: ${value};`),
  ...[...scaleEntries.entries()].flatMap(([target, entries]) =>
    [...entries.entries()].map(([key, value]) => `  --${target}-${key}: ${value};`)
  ),
  '}',
  '',
  '@layer base {',
  '  :root {',
  '    color-scheme: dark;',
  '  }',
  '',
  "  [data-theme='light'] {",
  '    color-scheme: light;',
  '  }',
  '',
  '  html {',
  '    font-family: var(--token-font-default);',
  '    line-height: var(--token-line-height-default);',
  '    letter-spacing: var(--token-letter-spacing-default);',
  '  }',
  '',
  '  body {',
  '    background-color: var(--background);',
  '    color: var(--foreground);',
  '  }',
  '',
  '  *,',
  '  ::before,',
  '  ::after {',
  '    border-color: var(--border);',
  '  }',
  '}',
  ''
]

await mkdir(dirname(tokensCssPath), { recursive: true })
await writeFile(tokensCssPath, tokensCss.join('\n'), 'utf8')
await writeFile(globalsCssPath, globalsCss.join('\n'), 'utf8')

console.log(
  `gen:tokens — ${baseVars.length} base tokens, ${themeNames.length} colour themes (default: ${defaultTheme})`
)
