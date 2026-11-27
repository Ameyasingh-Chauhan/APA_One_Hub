/** Join class names, skipping falsy values (including 0 and '' from `cond && 'cls'`). */
export function cn(...parts: Array<string | number | boolean | null | undefined>): string {
  return parts.filter((p): p is string => typeof p === 'string' && p.length > 0).join(' ');
}
