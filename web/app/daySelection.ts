export const storage = "fieldatlas.day";
type Pick = { id: string; specialty: string };
export function picks(): Pick[] {
  try {
    return JSON.parse(localStorage.getItem(storage) || "[]");
  } catch {
    return [];
  }
}
/** Add as many as fit, in order, each with its own specialty. */
export function fillDay(sites: Pick[]) {
  const entries = new Map(picks().map((p) => [p.id, p]));
  let added = 0;
  for (const { id, specialty } of sites) {
    if (entries.has(id) || entries.size >= 11) continue;
    entries.set(id, { id, specialty });
    added++;
  }
  localStorage.setItem(storage, JSON.stringify([...entries.values()]));
  return added;
}
export function addDay(ids: string[], specialty: string) {
  const entries = new Map(picks().map((p) => [p.id, p]));
  ids.forEach((id) => entries.set(id, { id, specialty }));
  if (entries.size > 11) return false;
  localStorage.setItem(storage, JSON.stringify([...entries.values()]));
  return true;
}
