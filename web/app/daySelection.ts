export const storage = "fieldatlas.day";
type Pick = { id: string; specialty: string };
export function picks(): Pick[] {
  try {
    return JSON.parse(localStorage.getItem(storage) || "[]");
  } catch {
    return [];
  }
}
export function addDay(ids: string[], specialty: string) {
  const entries = new Map(picks().map((p) => [p.id, p]));
  ids.forEach((id) => entries.set(id, { id, specialty }));
  if (entries.size > 11) return false;
  localStorage.setItem(storage, JSON.stringify([...entries.values()]));
  return true;
}
