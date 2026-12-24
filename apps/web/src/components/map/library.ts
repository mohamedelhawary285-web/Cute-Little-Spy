/**
 * The map library, fetched the first time a map is on the page. Everything it
 * loads afterwards comes from our own addresses: its worker from this app and
 * the streets from the address in `mapTilesUrl` (V26).
 */
let library: Promise<typeof import('maplibre-gl')> | undefined

export function loadMapLibrary() {
  library ??= (async () => {
    const [maplibre, { Protocol }] = await Promise.all([import('maplibre-gl'), import('pmtiles')])
    maplibre.setWorkerUrl(
      new URL('maplibre-gl/dist/maplibre-gl-worker.mjs', import.meta.url).toString()
    )
    maplibre.addProtocol('pmtiles', new Protocol().tile)
    return maplibre
  })().catch((cause) => {
    // A dropped connection must not break every later map.
    library = undefined
    throw cause
  })
  return library
}
