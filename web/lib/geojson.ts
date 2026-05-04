import { readFile } from "fs/promises";
import path from "path";
import type { FeatureCollection } from "geojson";

export async function loadBoroughsGeojson(): Promise<FeatureCollection> {
  const filePath = path.join(process.cwd(), "public", "boroughs.geojson");
  const raw = await readFile(filePath, "utf-8");
  return JSON.parse(raw) as FeatureCollection;
}
