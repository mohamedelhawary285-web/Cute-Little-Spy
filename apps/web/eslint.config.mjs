import { defineConfig, globalIgnores } from 'eslint/config'
import nextVitals from 'eslint-config-next/core-web-vitals'
import nextTs from 'eslint-config-next/typescript'
import prettier from 'eslint-config-prettier/flat'

/**
 * Physical CSS properties break the Arabic layout. The logical equivalents
 * (`margin-inline-start`, `padding-inline-end`, `inset-inline-start`, …) are
 * the only permitted form (constitution Principle IV; the `web-lint` guard in
 * design/p0-monorepo-and-ci.md §6).
 */
const PHYSICAL_PROPERTIES = [
  'left',
  'right',
  'marginLeft',
  'marginRight',
  'paddingLeft',
  'paddingRight',
  'borderLeft',
  'borderRight',
  'borderLeftWidth',
  'borderRightWidth',
  'borderTopLeftRadius',
  'borderTopRightRadius',
  'borderBottomLeftRadius',
  'borderBottomRightRadius',
  'float',
  'clear'
]

/** The Tailwind utilities that encode a physical direction. */
const PHYSICAL_CLASS =
  /(^|\s)(?:m[lr]-[\w.-]+|p[lr]-[\w.-]+|(?:left|right)-[\w.-]+|text-(?:left|right)|border-[lr](?:-[\w.-]+)?|rounded-[lr](?:-[\w.-]+)?)(?=\s|$)/

/** The same property names, as a pattern for object-literal keys. */
const PHYSICAL_PROPERTY_PATTERN = new RegExp(`^(${PHYSICAL_PROPERTIES.join('|')})$`)

/**
 * The look lives in design/tokens.json (spec 015 FR-076). These patterns find a
 * colour, font or size written in a screen instead; src/test/look-rules.test.ts
 * holds what they refuse and allow. No pattern may contain a slash.
 */
const LOOK_MESSAGE =
  'A colour, font or size of its own is a lint failure. Use a token class or a token variable (design/tokens.json).'
const RAW_LOOK = [
  // #fff, #5C505D
  '#([0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})(?![\\w-])',
  // rgb(…), oklch(…)
  '\\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\\(',
  // 12px, 1.5rem
  '(^|[\\s(,:\\[-])\\d*\\.?\\d+(px|rem|em|pt)(?![\\w-])',
  // text-[…], bg-[…]
  '(^|[\\s:])(text|font|leading|tracking|bg|fill|stroke|border|rounded|shadow|ring|accent|p[xytbse]?|m[xytbse]?|gap)-\\[',
  // bg-red-500, text-white
  '(^|[\\s:])(text|bg|fill|stroke|border|ring|accent|outline)-(white|black|(slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-\\d+)(?![\\w-])'
].join('|')
const LOOK_RULES = [
  { selector: `Literal[value=/${RAW_LOOK}/]`, message: LOOK_MESSAGE },
  { selector: `TemplateElement[value.raw=/${RAW_LOOK}/]`, message: LOOK_MESSAGE },
  {
    selector:
      'Property[key.name=/^(color|background|backgroundColor|fontSize|fontFamily|fontWeight|lineHeight|letterSpacing|borderRadius)$/] > Literal:not([value=/^var[(]/])',
    message: LOOK_MESSAGE
  },
  {
    selector: "JSXAttribute[name.name='style'] Property > Literal[raw=/^[1-9]/]",
    message: LOOK_MESSAGE
  }
]

/** The rules that hold everywhere, tests included. */
const CODE_RULES = [
  {
    selector:
      'CallExpression > MemberExpression[property.name=/^(signInWithPassword|signInWithOtp)$/]',
    message:
      'Sign-in is proxied through the API (D48): POST /auth/sign-in. The browser must not call Supabase sign-in directly.'
  },
  {
    selector: `JSXAttribute[name.name='className'] > Literal[value=/${PHYSICAL_CLASS.source}/]`,
    message:
      'This utility encodes a physical direction and breaks the RTL layout. Use the logical variant (ms-*, me-*, ps-*, pe-*, start-*, end-*).'
  },
  {
    selector: "Property[key.name='textAlign'] > Literal[value=/^(left|right)$/]",
    message: 'Use "start" or "end" instead of "left" or "right".'
  },
  {
    selector: `Property[key.name=/${PHYSICAL_PROPERTY_PATTERN.source}/]`,
    message:
      'This is a physical CSS property and breaks the RTL layout. Use its logical equivalent.'
  }
]

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  prettier,
  {
    files: ['**/*.{ts,tsx}'],
    rules: {
      'no-restricted-properties': [
        'error',
        ...PHYSICAL_PROPERTIES.map((property) => ({
          property,
          message: `"${property}" is a physical CSS property and breaks the RTL layout. Use its logical equivalent.`
        }))
      ],
      'no-restricted-syntax': ['error', ...CODE_RULES, ...LOOK_RULES]
    }
  },
  {
    // A test names the colours and sizes it checks for.
    files: ['**/*.test.{ts,tsx}'],
    rules: { 'no-restricted-syntax': ['error', ...CODE_RULES] }
  },
  {
    // D54: `cacheComponents`, the React Compiler and every `experimental.*` flag
    // are off by decision, and each needs its own decision to change.
    files: ['next.config.mjs'],
    rules: {
      'no-restricted-syntax': [
        'error',
        {
          selector: 'Property[key.name=/^(cacheComponents|reactCompiler)$/]',
          message:
            'Off by decision (D54): cacheComponents and the React Compiler each need their own decision before they are enabled.'
        },
        {
          selector: 'Property[key.name=/^experimental/]',
          message: 'No experimental.* flag may be depended on (D54, R20).'
        }
      ]
    }
  },
  globalIgnores([
    '.next/**',
    'out/**',
    'build/**',
    'node_modules/**',
    'next-env.d.ts',
    'playwright-report/**',
    'test-results/**',
    'src/styles/tokens.css',
    'src/styles/globals.css'
  ])
])
