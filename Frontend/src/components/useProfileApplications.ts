import { useEffect, useState } from "react";
import type { BackendApplication } from "../services/platform";
import { apiRequest } from "../services/api";

export function useProfileApplications() {
  const [items, setItems] = useState<BackendApplication[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true); setError("");
    async function load() {
      const rows: BackendApplication[] = [];
      for (let offset = 0; active; offset += 200) {
        const batch = await apiRequest<BackendApplication[]>(`/api/applications?limit=200&offset=${offset}`);
        rows.push(...batch);
        if (batch.length < 200) break;
      }
      if (active) setItems(rows);
    }
    load()
      .catch(failure => { if (active) setError(failure instanceof Error ? failure.message : "Unable to load your applications."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [revision]);
  return { items, loading, error, refresh: () => setRevision(value => value + 1) };
}
