// scripts/gen_api_client.mjs
//
// Generates `packages/api-client` from the frozen OpenAPI document.
//
// The output is committed and drift-checked in CI (`client-drift`): a contract
// change nobody regenerated fails the build rather than the runtime. This
// script is the generator, and it is the ONLY way the package is written -
// never hand-edit the output.
//
// Three artifacts, per design/p0-auth-and-contract.md section 7: request and
// response TYPES, a thin typed fetch CLIENT, and zod SCHEMAS for
// react-hook-form.
//
// Deterministic by construction: the document is walked in a fixed order and
// every emitted list is sorted, so regenerating an unchanged document
// produces a byte-identical file.

import {mkdir, readFile, writeFile} from 'node:fs/promises'
import {dirname, join} from 'node:path'
import {fileURLToPath} from 'node:url'

const repoRoot = join(dirname(fileURLToPath(import.meta.url)), '..')
const contractPath = join(repoRoot, 'contracts', 'openapi.foundation.json')
const outRoot = join(repoRoot, 'packages', 'api-client')

const document = JSON.parse(await readFile(contractPath, 'utf8'))

// ---------------------------------------------------------------------------
// JSON Schema -> TypeScript
// ---------------------------------------------------------------------------

function refName(schema) {
  const ref = schema.$ref
  if (!ref) return null
  const name = ref.split('/').pop()
  return name ?? null
}

function tsType(schema) {
  if (!schema || typeof schema !== 'object') return 'unknown'

  const ref = refName(schema)
  if (ref) return ref

  if (Array.isArray(schema.anyOf)) {
    return schema.anyOf.map(tsType).join(' | ')
  }
  if (Array.isArray(schema.oneOf)) {
    return schema.oneOf.map(tsType).join(' | ')
  }
  if (Array.isArray(schema.enum)) {
    return schema.enum.map((value) => JSON.stringify(value)).join(' | ')
  }

  switch (schema.type) {
    case 'object': {
      const properties = schema.properties ?? {}
      const required = new Set(schema.required ?? [])
      const fields = Object.keys(properties)
        .sort()
        .map((name) => {
          const optional = required.has(name) ? '' : '?'
          return `  ${JSON.stringify(name)}${optional}: ${tsType(properties[name])}`
        })
      if (fields.length === 0 && schema.additionalProperties && schema.additionalProperties !== false) {
        const value = tsType(schema.additionalProperties)
        return `Record<string, ${value}>`
      }
      if (fields.length === 0) return 'Record<string, never>'
      return `{\n${fields.join('\n')}\n}`
    }
    case 'array':
      return `Array<${tsType(schema.items)}>`
    case 'string':
      return 'string'
    case 'integer':
    case 'number':
      return 'number'
    case 'boolean':
      return 'boolean'
    case 'null':
      return 'null'
    default:
      return 'unknown'
  }
}

function tsInline(schema, indent = '  ') {
  const type = tsType(schema)
  return type.includes('\n') ? type.replace(/\n/g, `\n${indent}`) : type
}

// ---------------------------------------------------------------------------
// JSON Schema -> zod
// ---------------------------------------------------------------------------

function zodSchema(schema) {
  if (!schema || typeof schema !== 'object') return 'z.unknown()'

  const ref = refName(schema)
  if (ref) return `${camel(ref)}Schema`

  if (Array.isArray(schema.anyOf)) {
    return `z.union([${schema.anyOf.map(zodSchema).join(', ')}])`
  }
  if (Array.isArray(schema.oneOf)) {
    return `z.union([${schema.oneOf.map(zodSchema).join(', ')}])`
  }
  if (Array.isArray(schema.enum)) {
    return `z.enum([${schema.enum.map((value) => JSON.stringify(value)).join(', ')}])`
  }

  switch (schema.type) {
    case 'object': {
      const properties = schema.properties ?? {}
      const required = new Set(schema.required ?? [])
      const names = Object.keys(properties).sort()
      if (names.length === 0) {
        if (schema.additionalProperties && schema.additionalProperties !== false) {
          // zod 4 takes the key schema first.
          return `z.record(z.string(), ${zodSchema(schema.additionalProperties)})`
        }
        return 'z.object({})'
      }
      const fields = names.map((name) => {
        const base = zodSchema(properties[name])
        const key = /^[A-Za-z_$][\w$]*$/.test(name) ? name : JSON.stringify(name)
        return required.has(name) ? `  ${key}: ${base}` : `  ${key}: ${base}.optional()`
      })
      return `z.object({\n${fields.join(',\n')}\n})`
    }
    case 'array':
      return `z.array(${zodSchema(schema.items)})`
    case 'string':
      if (schema.format === 'uuid') return 'z.string().uuid()'
      if (schema.format === 'date-time') return 'z.string().datetime()'
      if (schema.format === 'email') return 'z.string().email()'
      return 'z.string()'
    case 'integer':
      return 'z.number().int()'
    case 'number':
      return 'z.number()'
    case 'boolean':
      return 'z.boolean()'
    case 'null':
      return 'z.null()'
    default:
      return 'z.unknown()'
  }
}

function camel(name) {
  return name.charAt(0).toLowerCase() + name.slice(1)
}

// ---------------------------------------------------------------------------
// Operations
// ---------------------------------------------------------------------------

const METHODS = ['get', 'post', 'put', 'patch', 'delete']

const operations = []
for (const path of Object.keys(document.paths ?? {}).sort()) {
  const item = document.paths[path]
  for (const method of METHODS) {
    const operation = item[method]
    if (!operation) continue
    // The success response is the first 2xx that carries a JSON schema, not
    // the key '200'. A contract whose successful answer is a 201 (a POST that
    // creates something) would otherwise get `response: unknown` while the
    // client still parsed the body -- a type that says nothing about a body
    // it does return. The 2xx is also the status the client compares against,
    // so the two come from the same place.
    // With no 2xx carrying a body (a 204 No Content), the status is still the
    // declared one: falling back to '200' told a consumer the wrong contract.
    const successes = Object.keys(operation.responses ?? {})
      .filter((code) => /^2\d\d$/.test(code))
      .sort()
      .map((code) => ({code, schema: operation.responses[code]?.content?.['application/json']?.schema ?? null}))
    const success = successes.find((candidate) => candidate.schema !== null) ?? successes[0]
    operations.push({
      operationId: operation.operationId,
      method: method.toUpperCase(),
      path,
      status: operation['x-contract-status'] ?? 'draft',
      summary: operation.summary ?? '',
      parameters: (operation.parameters ?? []).slice().sort((a, b) => a.name.localeCompare(b.name)),
      requestBody: operation.requestBody ?? null,
      response: success?.schema ?? null,
      responseStatus: success?.code ?? '200'
    })
  }
}
operations.sort((a, b) => a.operationId.localeCompare(b.operationId))

// ---------------------------------------------------------------------------
// Emit
// ---------------------------------------------------------------------------

const schemaNames = Object.keys(document.components?.schemas ?? {}).sort()

/**
 * The zod schemas are `const` declarations, so a schema that references a
 * later one would read it before its declaration. They are therefore emitted
 * in dependency order, with the alphabetical order as the tie-break, so the
 * output stays deterministic.
 */
function collectRefs(node, acc) {
  if (!node || typeof node !== 'object') return
  if (Array.isArray(node)) {
    for (const item of node) collectRefs(item, acc)
    return
  }
  if (typeof node.$ref === 'string') {
    const name = node.$ref.split('/').pop()
    if (name) acc.add(name)
  }
  for (const key of Object.keys(node)) {
    if (key === '$ref') continue
    collectRefs(node[key], acc)
  }
}

function dependencyOrder(names, schemas) {
  const state = new Map()
  const sorted = []

  const visit = (name) => {
    const seen = state.get(name)
    if (seen === 'done') return
    if (seen === 'visiting') {
      throw new Error(`circular schema dependency at ${name}`)
    }
    state.set(name, 'visiting')
    const refs = new Set()
    collectRefs(schemas[name], refs)
    refs.delete(name)
    for (const ref of [...refs].sort()) {
      if (schemas[ref]) visit(ref)
    }
    state.set(name, 'done')
    sorted.push(name)
  }

  for (const name of [...names].sort()) visit(name)
  return sorted
}

const schemaOrder = dependencyOrder(schemaNames, document.components?.schemas ?? {})

const lines = []
lines.push('/* eslint-disable */')
lines.push('/**')
lines.push(' * GENERATED FILE - do not edit by hand.')
lines.push(' *')
lines.push(' * Source: contracts/openapi.foundation.json')
lines.push(' * Regenerate with: pnpm gen:client')
lines.push(' *')
lines.push(' * A contract change without a regeneration fails the client-drift job.')
lines.push(' */')
lines.push("import {z} from 'zod'")
lines.push('')
lines.push('// ---------------------------------------------------------------------------')
lines.push('// Component types')
lines.push('// ---------------------------------------------------------------------------')

for (const name of schemaNames) {
  // A type alias, not an interface: a schema may be an enum or a union, which
  // an interface cannot express, and an alias is valid for every shape.
  lines.push(`export type ${name} = ${tsInline(document.components.schemas[name], '')}`)
  lines.push('')
}

lines.push('// ---------------------------------------------------------------------------')
lines.push('// Component schemas (zod)')
lines.push('// ---------------------------------------------------------------------------')
lines.push('')
for (const name of schemaOrder) {
  lines.push(`export const ${camel(name)}Schema = ${zodSchema(document.components.schemas[name])}`)
  lines.push('')
}

lines.push('// ---------------------------------------------------------------------------')
lines.push('// Operations')
lines.push('// ---------------------------------------------------------------------------')
lines.push('')
lines.push('export interface Operations {')
for (const operation of operations) {
  const query = operation.parameters.filter((parameter) => parameter.in === 'query')
  const path = operation.parameters.filter((parameter) => parameter.in === 'path')
  // `X-Tenant-Id` is required by the document on every tenant-scoped
  // operation, but the wrapper in apps/web/src/lib/api/ sets it from the
  // session on every call; typing it per call would force each caller to
  // repeat what the client already supplies.
  const header = operation.parameters.filter(
    (parameter) => parameter.in === 'header' && parameter.name !== 'X-Tenant-Id'
  )

  const queryFields = query.map((parameter) => {
    const optional = parameter.required ? '' : '?'
    return `    ${JSON.stringify(parameter.name)}${optional}: ${tsType(parameter.schema)}`
  })
  const pathFields = path.map(
    (parameter) => `    ${JSON.stringify(parameter.name)}: ${tsType(parameter.schema)}`
  )
  const headerFields = header.map(
    (parameter) => `    ${JSON.stringify(parameter.name)}${parameter.required ? '' : '?'}: ${tsType(parameter.schema)}`
  )

  lines.push(`  ${operation.operationId}: {`)
  lines.push(`    method: '${operation.method}'`)
  lines.push(`    path: '${operation.path}'`)
  lines.push(`    contractStatus: '${operation.status}'`)
  if (queryFields.length > 0) {
    lines.push('    query: {')
    lines.push(...queryFields)
    lines.push('    }')
  }
  if (pathFields.length > 0) {
    lines.push('    pathParams: {')
    lines.push(...pathFields)
    lines.push('    }')
  }
  if (headerFields.length > 0) {
    // Optional as a whole when every header in it is: `X-Tenant-Id` is
    // declared on each tenant-scoped operation, but the web wrapper sets it
    // from the session, so a caller must not be forced to pass `headers`.
    const allOptional = header.every((parameter) => !parameter.required)
    lines.push(`    headers${allOptional ? '?' : ''}: {`)
    lines.push(...headerFields)
    lines.push('    }')
  }
  if (operation.requestBody) {
    const schema =
      operation.requestBody.content?.['application/json']?.schema ?? {type: 'object'}
    // The body's TYPE is a required member of `Operations` even when the
    // contract makes the body itself optional (spec 005's
    // reviewable-dimension DELETE): a consumer can always extract it
    // with `Operations[K] extends {body: infer B}` — an optional member
    // breaks that match — and the caller's right to OMIT the body is
    // expressed per operation in `OperationInit` below, through
    // `OptionalBodyOperations`.
    lines.push(`    body: ${tsType(schema)}`)
  }
  lines.push(`    response: ${operation.response ? tsType(operation.response) : 'unknown'}`)
  lines.push(`    responseStatus: ${operation.responseStatus}`)
  lines.push('  }')
}
lines.push('}')
lines.push('')
lines.push('export type OperationId = keyof Operations')
lines.push('')
// The operations whose contract makes the request body optional
// (`requestBody.required` false). `OperationInit` relaxes `body` to an
// optional member for exactly these; `Operations` itself keeps it required.
const optionalBodyIds = operations
  .filter((operation) => operation.requestBody && !operation.requestBody.required)
  .map((operation) => `'${operation.operationId}'`)
lines.push('/** Operations whose request body the contract marks optional. */')
lines.push(
  `export type OptionalBodyOperations = ${optionalBodyIds.length > 0 ? optionalBodyIds.join(' | ') : 'never'}`
)
lines.push('')
lines.push(`/**
 * The request arguments of one operation, DERIVED from \`Operations[K]\` rather
 * than restated by hand. A query parameter the contract does not declare, or
 * one with the wrong type, is a compile error at the call site instead of a
 * value the API silently ignores.
 *
 * \`headers\` is the one field that is not the contract's alone: the declared
 * headers keep their types through the intersection, and any further header
 * (an Authorization bearer, a request id) is still accepted.
 *
 * \`body\` is optional here for the operations in \`OptionalBodyOperations\`
 * and keeps its \`Operations\` modifier everywhere else.
 */`)
lines.push(
  'export type OperationInit<K extends OperationId> = Omit<Operations[K],',
)
lines.push("  'method' | 'path' | 'contractStatus' | 'response' | 'responseStatus'")
lines.push("  | (K extends OptionalBodyOperations ? 'body' : never)> &")
lines.push("  (K extends OptionalBodyOperations ? Partial<Pick<Operations[K], 'body' & keyof Operations[K]>> : unknown) & {")
lines.push('  headers?: Record<string, string>')
lines.push('}')
lines.push('')
lines.push('export const operationPaths = {')
for (const operation of operations) {
  lines.push(
    `  ${operation.operationId}: {method: '${operation.method}', path: '${operation.path}'},`
  )
}
lines.push('} as const satisfies Record<OperationId, {method: string; path: string}>')
lines.push('')
lines.push('// ---------------------------------------------------------------------------')
lines.push('// The client')
lines.push('// ---------------------------------------------------------------------------')
lines.push('')
lines.push(`/**
 * A non-2xx answer from the API. The body is handed over untouched: turning a
 * \`problem+json\` body into a typed error belongs to the wrapper in
 * \`apps/web/src/lib/api/\`, which owns that concern and nothing else.
 */`)
lines.push('export class ApiHttpError extends Error {')
lines.push('  constructor(')
lines.push('    readonly status: number,')
lines.push('    readonly body: unknown')
lines.push('  ) {')
lines.push('    super(`The API answered ${status}`)')
lines.push("    this.name = 'ApiHttpError'")
lines.push('  }')
lines.push('}')
lines.push('')
lines.push('export type ApiClientOptions = {')
lines.push('  baseUrl: string')
lines.push('  fetch?: typeof globalThis.fetch')
lines.push('  headers?: Record<string, string>')
lines.push('}')
lines.push('')
lines.push('export class ApiClient {')
lines.push('  readonly #options: ApiClientOptions')
lines.push('')
lines.push('  constructor(options: ApiClientOptions) {')
lines.push('    this.#options = options')
lines.push('  }')
lines.push('')
lines.push('  async call<K extends OperationId>(')
lines.push('    operation: K,')
lines.push('    init?: OperationInit<K>,')
lines.push('  ): Promise<Operations[K][\'response\']> {')
lines.push("    const spec = operationPaths[operation]")
lines.push("    const fetchImpl = this.#options.fetch ?? globalThis.fetch")
lines.push('')
lines.push('    // The public signature is typed by the contract; the body works with a')
lines.push('    // widened view of it, because Operations[K] stays unresolved while K is')
lines.push('    // generic and its fields cannot be indexed yet.')
lines.push('    const args = init as {')
lines.push('      query?: Record<string, unknown>')
lines.push('      pathParams?: Record<string, unknown>')
lines.push('      body?: unknown')
lines.push('      headers?: Record<string, string>')
lines.push('    } | undefined')
lines.push('')
lines.push('    let path: string = spec.path')
lines.push('    for (const [key, value] of Object.entries(args?.pathParams ?? {})) {')
lines.push('      path = path.replace(`{${key}}`, encodeURIComponent(String(value)))')
lines.push('    }')
lines.push('')
lines.push('    const params = new URLSearchParams()')
lines.push('    for (const [key, value] of Object.entries(args?.query ?? {})) {')
lines.push('      if (value === undefined || value === null) continue')
lines.push('      if (Array.isArray(value)) {')
lines.push('        for (const item of value) params.append(key, String(item))')
lines.push('      } else {')
lines.push('        params.append(key, String(value))')
lines.push('      }')
lines.push('    }')
lines.push('    const search = params.toString()')
lines.push('')
lines.push('    const headers: Record<string, string> = {')
lines.push("      Accept: 'application/json',")
lines.push('      ...this.#options.headers,')
lines.push('      ...args?.headers')
lines.push('    }')
lines.push('')
lines.push("    if (args?.body !== undefined) headers['Content-Type'] = 'application/json'")
lines.push('')
lines.push('    const response = await fetchImpl(')
lines.push("      `${this.#options.baseUrl}${path}${search ? `?${search}` : ''}`,")
lines.push('      {')
lines.push('        method: spec.method,')
lines.push('        headers,')
lines.push('        body: args?.body === undefined ? undefined : JSON.stringify(args.body)')
lines.push('      }')
lines.push('    )')
lines.push('')
lines.push('    if (!response.ok) {')
lines.push('      let body: unknown = null')
lines.push('      try {')
lines.push('        body = await response.json()')
lines.push('      } catch {')
lines.push('        // A body that is not JSON is still an answer; it is handed over as null.')
lines.push('      }')
lines.push('      throw new ApiHttpError(response.status, body)')
lines.push('    }')
lines.push('')
// A 204 carries no body. The cast goes through `unknown` because a typed
// operation's response is a concrete object type, which `undefined` does not
// overlap: TS2352. This only compiled while some operation still had an
// `unknown` response -- the executive dashboard's, until it gained a schema
// (C17) -- so typing the last untyped route turned a latent bug into a
// build error. Fixed here, in the generator: the emitted file is generated
// and a hand-edit would be erased by the next run and fail the drift job.
lines.push("    if (response.status === 204) return undefined as unknown as Operations[K]['response']")
lines.push('    return (await response.json()) as Operations[K][\'response\']')
lines.push('  }')
lines.push('}')
lines.push('')

await mkdir(join(outRoot, 'src'), {recursive: true})
await writeFile(join(outRoot, 'src', 'index.ts'), lines.join('\n'), 'utf8')

const packageJson = {
  name: '@cute-little-spy/api-client',
  version: '0.1.0',
  private: true,
  type: 'module',
  description:
    'GENERATED from contracts/openapi.foundation.json by scripts/gen_api_client.mjs. Never hand-edit it: a contract change without a regeneration must fail the client-drift job.',
  exports: {
    '.': './src/index.ts'
  },
  types: './src/index.ts',
  scripts: {
    typecheck: 'tsc --noEmit -p tsconfig.json'
  },
  dependencies: {
    zod: '4.6.7'
  },
  devDependencies: {
    typescript: '5.9.3'
  }
}
await writeFile(join(outRoot, 'package.json'), `${JSON.stringify(packageJson, null, 2)}\n`, 'utf8')

const tsconfig = {
  compilerOptions: {
    target: 'ES2022',
    lib: ['ES2022', 'DOM'],
    module: 'esnext',
    moduleResolution: 'bundler',
    strict: true,
    noUncheckedIndexedAccess: true,
    noEmit: true,
    skipLibCheck: true,
    isolatedModules: true,
    verbatimModuleSyntax: true,
    resolveJsonModule: true
  },
  include: ['src/**/*.ts']
}
await writeFile(join(outRoot, 'tsconfig.json'), `${JSON.stringify(tsconfig, null, 2)}\n`, 'utf8')

console.log(
  `gen:client — ${operations.length} operations, ${schemaNames.length} schemas from contracts/openapi.foundation.json`
)
