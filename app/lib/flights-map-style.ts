/** Recolor OpenFreeMap (OpenMapTiles) styles to a Google Maps-like look. No API key. */
import type { Map as MapLibreMap } from 'maplibre-gl'

type Palette = {
  background: string
  water: string
  park: string
  wood: string
  residential: string
  glacier: string
  building: string
  road: string
  roadCasing: string
  motorway: string
  railway: string
  boundary: string
  label: string
  labelHalo: string
  waterLabel: string
}

// Dark palette tuned to Google Flights Explore (teal-navy water, muted land, pale labels).
const DARK: Palette = {
  background: '#1e2633',
  water: '#163948',
  park: '#24352c',
  wood: '#243328',
  residential: '#222a36',
  glacier: '#1a222c',
  building: '#1a2028',
  road: '#2e3848',
  roadCasing: '#1a2028',
  motorway: '#3a4452',
  railway: '#2a3340',
  boundary: '#5a6574',
  label: '#c5ccd3',
  labelHalo: '#1e2633',
  waterLabel: '#8aa4b0',
}

// Light palette: muted land, soft navy-blue water, subtle grey labels.
const LIGHT: Palette = {
  background: '#e6e8eb',
  water: '#8eafc4',
  park: '#d2e3cc',
  wood: '#c9ddc2',
  residential: '#eceeef',
  glacier: '#eef2f4',
  building: '#e0e3e6',
  road: '#ffffff',
  roadCasing: '#d0d4d8',
  motorway: '#f4f1ea',
  railway: '#d0d4d8',
  boundary: '#b4bac2',
  label: '#5f6368',
  labelHalo: '#f4f5f6',
  waterLabel: '#4e7388',
}

function paint(map: MapLibreMap, layer: string, prop: string, value: unknown) {
  if (!map.getLayer(layer)) return
  try { map.setPaintProperty(layer, prop, value) } catch { /* layer may not support the paint prop */ }
}

export function applyGoogleLikeStyle(map: MapLibreMap, theme?: string) {
  const dark = theme === 'dark' || theme === 'dim'
  const c = dark ? DARK : LIGHT
  paint(map, 'background', 'background-color', c.background)
  paint(map, 'water', 'fill-color', c.water)
  paint(map, 'waterway', 'line-color', c.water)
  paint(map, 'landcover_ice_shelf', 'fill-color', c.glacier)
  paint(map, 'landcover_glacier', 'fill-color', c.glacier)
  paint(map, 'landuse_residential', 'fill-color', c.residential)
  paint(map, 'landcover_wood', 'fill-color', c.wood)
  paint(map, 'landuse_park', 'fill-color', c.park)
  paint(map, 'building', 'fill-color', c.building)
  paint(map, 'building', 'fill-outline-color', c.roadCasing)
  paint(map, 'road_area_pier', 'fill-color', c.background)
  paint(map, 'road_pier', 'line-color', c.background)
  paint(map, 'highway_path', 'line-color', c.road)
  paint(map, 'highway_minor', 'line-color', c.road)
  paint(map, 'highway_major_casing', 'line-color', c.roadCasing)
  paint(map, 'highway_major_inner', 'line-color', c.road)
  paint(map, 'highway_major_subtle', 'line-color', c.road)
  paint(map, 'highway_motorway_casing', 'line-color', c.roadCasing)
  paint(map, 'highway_motorway_inner', 'line-color', c.motorway)
  paint(map, 'highway_motorway_subtle', 'line-color', c.motorway)
  paint(map, 'aeroway-taxiway', 'line-color', c.road)
  paint(map, 'aeroway-runway-casing', 'line-color', c.roadCasing)
  paint(map, 'aeroway-runway', 'line-color', c.road)
  paint(map, 'aeroway-area', 'fill-color', c.residential)
  paint(map, 'railway_transit', 'line-color', c.railway)
  paint(map, 'railway_minor', 'line-color', c.railway)
  paint(map, 'railway', 'line-color', c.railway)
  paint(map, 'boundary_state', 'line-color', c.boundary)
  paint(map, 'boundary_state', 'line-width', 0.6)
  paint(map, 'boundary_country_z0-4', 'line-color', c.boundary)
  paint(map, 'boundary_country_z0-4', 'line-width', 0.8)
  paint(map, 'boundary_country_z5-', 'line-color', c.boundary)
  paint(map, 'boundary_country_z5-', 'line-width', 0.9)
  const labels = [
    'place_other', 'place_suburb', 'place_village', 'place_town', 'place_city', 'place_city_large',
    'place_state', 'place_country_other', 'place_country_minor', 'place_country_major',
    'highway_name_other', 'highway_name_motorway',
  ]
  for (const id of labels) {
    paint(map, id, 'text-color', c.label)
    paint(map, id, 'text-halo-color', c.labelHalo)
    paint(map, id, 'text-halo-width', 1)
  }
  paint(map, 'water_name', 'text-color', c.waterLabel)
  paint(map, 'water_name', 'text-halo-color', c.water)
}
