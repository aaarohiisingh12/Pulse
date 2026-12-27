export type Site = {
  url: string;
  checks: number;
  failures: number;
  timed: number;
  average: number | null;
  minimum: number | null;
  maximum: number | null;
  p95: number | null;
  uptime: number;
  status: string;
  last_check: string;
};
export type Check = {
  url: string;
  timestamp: string;
  response_time: number | null;
  status: string;
  status_code: number | null;
  error: string | null;
  id: number;
};
export type Point = {
  timestamp: string;
  response_time: number;
  mean: number;
  std: number;
  anomaly: boolean;
  baseline: boolean;
};
export type Model = {
  url: string;
  count: number;
  required: number;
  training: number;
  ready: boolean;
  points: Point[];
};
export const api = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
export async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(api + path, { signal });
  if (!response.ok) throw Error("HTTP " + response.status);
  return response.json();
}
