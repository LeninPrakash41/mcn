/** Shared helpers for MCN UI components. No dependencies. */

/** A value from the backend: the components accept data of any shape. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type DataValue = any

/** A record from the backend, such as a table row. */
export type DataRow = Record<string, DataValue>

type ClassValue = string | number | null | undefined | false | Record<string, boolean | undefined> | ClassValue[]

/** Join class names, skipping falsy values: cn("p-2", active && "bg-primary"). */
export function cn(...inputs: ClassValue[]): string {
  const out: string[] = []
  const add = (v: ClassValue) => {
    if (!v) return
    if (Array.isArray(v)) v.forEach(add)
    else if (typeof v === "object") Object.entries(v).forEach(([k, on]) => on && out.push(k))
    else out.push(String(v))
  }
  inputs.forEach(add)
  return out.join(" ")
}

/** "due_date" → "Due date" */
export function humanize(key: string): string {
  const s = String(key).replace(/[_-]+/g, " ").trim()
  return s.charAt(0).toUpperCase() + s.slice(1)
}

/** Format a cell value for display: numbers with separators, booleans as Yes/No. */
export function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—"
  if (typeof value === "boolean") return value ? "Yes" : "No"
  if (typeof value === "number")
    return Number.isInteger(value)
      ? value.toLocaleString()
      : value.toLocaleString(undefined, { maximumFractionDigits: 2 })
  if (typeof value === "object") return JSON.stringify(value)
  return String(value)
}

/** Compact number for chart axes: 12500 → "12.5k". */
export function compactNumber(n: number): string {
  const abs = Math.abs(n)
  if (abs >= 1e9) return (n / 1e9).toFixed(abs >= 1e10 ? 0 : 1).replace(/\.0$/, "") + "B"
  if (abs >= 1e6) return (n / 1e6).toFixed(abs >= 1e7 ? 0 : 1).replace(/\.0$/, "") + "M"
  if (abs >= 1e3) return (n / 1e3).toFixed(abs >= 1e4 ? 0 : 1).replace(/\.0$/, "") + "k"
  return String(Math.round(n * 100) / 100)
}

/** Chart palette (also used for avatars and badges). */
/** The app's colour mode from its `mode` setting: "light", "dark" or "auto" (follow the device). */
export function appMode(): string {
  try {
    return getComputedStyle(document.documentElement).getPropertyValue("--mcn-mode").trim() || "auto"
  } catch {
    return "auto"
  }
}

/** The chart colours, starting with the app's brand colour (--primary) so charts match the app. */
export function brandPalette(): string[] {
  try {
    const v = getComputedStyle(document.documentElement).getPropertyValue("--primary").trim()
    if (v) return [`hsl(${v})`, ...PALETTE.filter((_, i) => i !== 5)]
  } catch {
    /* no document (tests, server rendering) */
  }
  return PALETTE
}

export const PALETTE = ["#6366f1", "#06b6d4", "#f59e0b", "#10b981", "#ec4899", "#8b5cf6", "#ef4444", "#64748b"]

/** Unique id for list keys and generated records. */
export function uid(prefix = "id"): string {
  return prefix + "_" + Math.random().toString(36).slice(2, 9)
}

/** A readable message from anything thrown: Error, string or API error object. */
export function errorMessage(err: unknown): string {
  if (err instanceof Error) return err.message
  if (typeof err === "string") return err
  if (err && typeof err === "object" && "error" in err) return String((err as { error: unknown }).error)
  return "Something went wrong"
}

/** Stop a form submit or link click when a handler receives an event. */
export function preventDefault(e: unknown): void {
  if (e && typeof (e as { preventDefault?: unknown }).preventDefault === "function") {
    ;(e as Event).preventDefault()
  }
}
