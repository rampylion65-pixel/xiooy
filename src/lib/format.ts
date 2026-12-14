export function durationLabel(seconds?: number | null) {
  if (!seconds || !Number.isFinite(seconds)) return "Duration unavailable";
  const s = Math.floor(seconds), h = Math.floor(s/3600), m = Math.floor((s%3600)/60), r=s%60;
  return h ? `${h}:${String(m).padStart(2,"0")}:${String(r).padStart(2,"0")}` : `${m}:${String(r).padStart(2,"0")}`;
}
