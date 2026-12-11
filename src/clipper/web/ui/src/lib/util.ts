/** Client mirrors of the Jinja helpers — keep in sync with
 * web/routes.py (pretty_title, _ago) so both surfaces read the same. */

/** routes.py `_YT_TAIL` — strips the trailing yt-dlp [id] tag. */
const YT_TAIL = /\s*\[[A-Za-z0-9_-]{6,}\]\s*$/;

/** routes.py `pretty_title` — clean video title from the source path. */
export function prettyTitle(sourcePath: string | null): string {
  if (!sourcePath) return "";
  const name = sourcePath.replace(/\\/g, "/").replace(/\/+$/, "").split("/").pop() ?? "";
  const stem = name.includes(".") ? name.replace(/\.[^.]*$/, "") : name;
  return stem.replace(YT_TAIL, "").trim();
}

/** routes.py `_ago` — compact relative time ('14h ago'). Server writes
 * naive LOCAL timestamps (datetime.now().isoformat()), so Date parses
 * them as local too. Unparseable → the raw value, never an exception. */
export function ago(iso: string | null): string {
  if (!iso) return "";
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return iso;
  const secs = Math.floor((Date.now() - when.getTime()) / 1000);
  if (secs < 0) return "just now";
  const units: Array<[number, string]> = [
    [86400 * 30, "mo"],
    [86400, "d"],
    [3600, "h"],
    [60, "m"],
  ];
  for (const [size, name] of units) {
    if (secs >= size) return `${Math.floor(secs / size)}${name} ago`;
  }
  return "just now";
}