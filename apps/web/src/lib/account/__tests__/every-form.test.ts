// @vitest-environment node
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'

import ts from 'typescript'
import { describe, expect, it } from 'vitest'

/**
 * Every save goes through `apiForForm()` (spec 002 T065; R12, FR-041). A new
 * Server Action or a route that changes something fails here until it does.
 */

const ROOT = join(import.meta.dirname, '../../../..')

/** What saves nothing in a team, each with the reason. */
const NOT_IN_A_TEAM: Record<string, string> = {
  signIn: 'nobody is signed in yet',
  requestLink: 'nobody is signed in yet',
  confirmLink: 'nobody is signed in yet',
  setPassword: 'changes the account',
  signOut: 'ends the session',
  switchTenant: 'chooses the team, after reading the memberships',
  signOutToInvitation: 'ends the session',
  keepInvitation: 'keeps a link in a cookie',
  lookAtInvitation: 'asks as nobody, and changes nothing',
  acceptInvitation: 'the link names the team'
}
const CHANGES = ['POST', 'PUT', 'PATCH', 'DELETE']

function filesIn(folder: string): string[] {
  return readdirSync(join(ROOT, folder), { recursive: true, encoding: 'utf8' })
    .filter((name) => /\.tsx?$/.test(name) && !/__tests__|\.test\./.test(name))
    .map((name) => join(ROOT, folder, name))
}

/** `save` calls `change`, which calls `apiForForm`: followed inside one file. */
function savesOf(path: string, source: string): { unguarded: string[]; found: string[] } {
  const file = ts.createSourceFile(path, source, ts.ScriptTarget.Latest, true)
  const says = (body: ts.Node | undefined) => {
    const first = body && ts.isBlock(body) ? body.statements[0] : undefined
    return Boolean(
      first &&
      ts.isExpressionStatement(first) &&
      ts.isStringLiteral(first.expression) &&
      first.expression.text === 'use server'
    )
  }
  const first = file.statements[0]
  const whole = Boolean(
    first &&
    ts.isExpressionStatement(first) &&
    ts.isStringLiteral(first.expression) &&
    first.expression.text === 'use server'
  )
  const route = /[\\/]route\.ts$/.test(path)

  const functions: { name: string; node: ts.Node }[] = []
  const entries: { name: string; node: ts.Node }[] = []
  const add = (name: string, node: ts.FunctionLikeDeclaration, exported: boolean) => {
    functions.push({ name, node })
    if (says(node.body) || (exported && (whole || (route && CHANGES.includes(name))))) {
      entries.push({ name, node })
    }
  }
  const visit = (node: ts.Node) => {
    const exported = (of: ts.Node) =>
      ts.canHaveModifiers(of) &&
      Boolean(ts.getModifiers(of)?.some((m) => m.kind === ts.SyntaxKind.ExportKeyword))
    if (ts.isFunctionDeclaration(node)) add(node.name?.text ?? 'default', node, exported(node))
    else if (ts.isArrowFunction(node) || ts.isFunctionExpression(node)) {
      const parent = node.parent
      if (ts.isVariableDeclaration(parent) && ts.isIdentifier(parent.name)) {
        add(parent.name.text, node, exported(parent.parent.parent))
      } else if (says(node.body)) add(`unnamed at ${node.pos}`, node, false)
    }
    ts.forEachChild(node, visit)
  }
  visit(file)

  function guarded(node: ts.Node, seen = new Set<ts.Node>()): boolean {
    if (seen.has(node)) return false
    seen.add(node)
    let found = false
    const look = (inner: ts.Node) => {
      // A named function inside this one counts only where it is called.
      if (inner !== node && functions.some((one) => one.node === inner)) return
      if (ts.isCallExpression(inner) && ts.isIdentifier(inner.expression)) {
        const called = inner.expression.text
        const named = functions.filter((one) => one.name === called)
        // Which of two with one name is called is not worked out: both must be.
        found ||=
          called === 'apiForForm' ||
          (named.length > 0 && named.every((one) => guarded(one.node, seen)))
      }
      if (!found) ts.forEachChild(inner, look)
    }
    look(node)
    return found
  }
  // Beside a guarded call, another way to the API would still be a way around it.
  const around = entries.length > 0 && /\b(getApi|createApiClient)\b/.test(source)
  const open = entries.filter(({ name }) => !(name in NOT_IN_A_TEAM))
  return {
    found: entries.map(({ name }) => name),
    unguarded: open.filter(({ node }) => around || !guarded(node)).map(({ name }) => name)
  }
}

describe('every save names the team its form was drawn for', () => {
  const all = [...filesIn('src'), ...filesIn('app')].map((path) => ({
    path: relative(ROOT, path),
    ...savesOf(path, readFileSync(path, 'utf8'))
  }))

  it('none saves without apiForForm()', () => {
    const open = all.flatMap(({ path, unguarded }) => unguarded.map((name) => `${path}: ${name}`))
    expect(open).toEqual([])
  })

  it('looks at the saves that exist', () => {
    const found = all.flatMap((file) => file.found)
    expect(found).toEqual(
      expect.arrayContaining(['saveCompetitor', 'removeRecord', 'invite', 'revoke', 'POST'])
    )
    expect(found).toEqual(expect.arrayContaining(Object.keys(NOT_IN_A_TEAM)))
  })

  it.each([
    ['a plain action', "'use server'\nexport async function save() { await fetch('/x') }"],
    ['an arrow', "'use server'\nexport const save = async () => { await fetch('/x') }"],
    ['one inside a page', "function Page() { async function save() { 'use server'; await go() } }"],
    [
      'a helper inside it that is never called',
      "'use server'\nexport async function save(f) { const go = () => apiForForm(f); await fetch('/x') }"
    ],
    [
      'one with a way around',
      "'use server'\nexport async function save(f) { await apiForForm(f); (await getApi()).call() }"
    ]
  ])('would notice %s', (_, source) => {
    expect(savesOf('src/new.ts', source).unguarded).toEqual(['save'])
  })

  it('would notice one of two with the same name', () => {
    const save = (call: string) => `async function save(f) { 'use server'; await ${call}(f) }`
    const source = `function A() { ${save('go')} }\nfunction B() { ${save('apiForForm')} }`
    expect(savesOf('src/new.tsx', source).unguarded).toEqual(['save'])
  })

  it('would notice a route', () => {
    const source = 'export async function DELETE() { await fetch("/x") }'
    expect(savesOf('app/api/x/route.ts', source).unguarded).toEqual(['DELETE'])
  })

  it('follows a helper in the same file', () => {
    const source =
      "'use server'\nasync function go(f) { return apiForForm(f) }\nexport async function save(f) { return go(f) }"
    expect(savesOf('src/new.ts', source).unguarded).toEqual([])
  })
})
