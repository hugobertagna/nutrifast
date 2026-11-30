/**
 * Typed client for the NutriFast API.
 *
 * Types come from `schema.d.ts`, generated from `services/api/openapi.json` with
 * `npm run gen:api`. Never edit `schema.d.ts` by hand.
 */
import createClient from 'openapi-fetch';

import type { components, paths } from './schema';

/** API base URL. Override with the EXPO_PUBLIC_API_URL environment variable. */
export const API_URL = process.env.EXPO_PUBLIC_API_URL ?? 'http://127.0.0.1:8000';

export const api = createClient<paths>({ baseUrl: API_URL });

export type Brand = components['schemas']['Brand'];
export type Item = components['schemas']['Item'];
export type Page = components['schemas']['Page'];
export type Product = components['schemas']['Product'];
export type Variant = components['schemas']['Variant'];
export type Nutrition = components['schemas']['Nutrition'];
export type Category = components['schemas']['Category'];
export type SortOrder = components['schemas']['SortOrder'];
export type Freshness = components['schemas']['Freshness'];
