#!/usr/bin/env node
/**
 * Cuts the street map file of ADR 0016 from the free Protomaps build of
 * OpenStreetMap, and checks it. It uploads nothing.
 *
 *   node scripts/build_map_tiles.mjs [--build 20261224] [--out <folder>] [--dry-run]
 *
 * Needs `pmtiles` (https://github.com/protomaps/go-pmtiles, BSD-3-Clause) on
 * the PATH, or its full path in PMTILES. The data is © OpenStreetMap
 * contributors, ODbL.
 *
 * Writes `gulf-<build>.pmtiles` and `gulf-<build>.json` with its size and
 * SHA-256, to compare after the upload (docs/architecture/infrastructure.md §4).
 */

import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { createReadStream, existsSync, mkdirSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'

/** West, south, east, north, and the detail (ADR 0016). */
const AREA = [34.4, 12, 60, 32.6]
const ZOOM = 15
/** About 1.3 GB on 2026-12-24. Far from that, something is wrong with the cut. */
const SIZE = { least: 0.8e9, most: 3e9 }

const { values } = parseArgs({
  options: {
    build: { type: 'string' },
    out: { type: 'string', default: join(tmpdir(), 'cute-little-spy-map') },
    'dry-run': { type: 'boolean', default: false }
  }
})
const pmtiles = process.env.PMTILES || 'pmtiles'
const run = (...args) => execFileSync(pmtiles, args, { encoding: 'utf8' })

const addressOf = (build) => `https://build.protomaps.com/${build}.pmtiles`

/** The newest daily build of the last ten days. */
async function newest() {
  for (let back = 0; back < 10; back++) {
    const day = new Date(Date.now() - back * 86_400_000).toISOString().slice(0, 10)
    const build = day.replaceAll('-', '')
    const reply = await fetch(addressOf(build), { method: 'HEAD' })
    if (reply.ok) return build
  }
  throw new Error('no build of the last ten days was found; pass one with --build')
}

async function main() {
  const build = values.build ?? (await newest())
  if (!/^\d{8}$/.test(build)) throw new Error('--build is a date such as 20261224')
  const folder = resolve(values.out)
  const file = join(folder, `gulf-${build}.pmtiles`)
  if (existsSync(file)) throw new Error(`${file} exists; move it away first`)
  mkdirSync(folder, { recursive: true })

  console.log(`cutting ${AREA.join(', ')} at zoom ${ZOOM} from the build of ${build}`)
  const args = ['extract', addressOf(build), file, `--bbox=${AREA.join(',')}`, `--maxzoom=${ZOOM}`]
  if (values['dry-run']) args.push('--dry-run')
  execFileSync(pmtiles, args, { stdio: 'inherit' })
  if (values['dry-run']) return

  try {
    const { size } = statSync(file)
    if (size < SIZE.least || size > SIZE.most) {
      throw new Error(`${size} bytes is not between ${SIZE.least} and ${SIZE.most}`)
    }
    run('verify', file)
    const header = JSON.parse(run('show', file, '--header-json'))
    if (header.maxzoom !== ZOOM) throw new Error(`the detail is ${header.maxzoom}, not ${ZOOM}`)

    const hash = createHash('sha256')
    for await (const chunk of createReadStream(file)) hash.update(chunk)
    const facts = { file: `gulf-${build}.pmtiles`, build, size, sha256: hash.digest('hex') }
    writeFileSync(join(folder, `gulf-${build}.json`), `${JSON.stringify(facts, null, 2)}\n`)
    console.log(facts)
  } catch (error) {
    // A file that failed a check must not be the one somebody uploads.
    rmSync(file, { force: true })
    throw error
  }
}

main().catch((error) => {
  console.error(`map tiles: ${error.message}`)
  process.exit(1)
})
