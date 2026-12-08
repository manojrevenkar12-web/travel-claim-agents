import { useCallback, useEffect, useState } from "react";

export type State<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: T };

export function useJson<T>(url: string, hint: string) {
  const [state, setState] = useState<State<T>>({ status: "loading" });
  const load = useCallback(() => {
    setState({ status: "loading" });
    fetch(url)
      .then((r) => {
        if (!r.ok) throw new Error(`${url} returned ${r.status}. ${hint}`);
        return r.json() as Promise<T>;
      })
      .then((data) => setState({ status: "ready", data }))
      .catch((e: Error) => setState({ status: "error", message: e.message }));
  }, [url, hint]);
  useEffect(load, [load]);
  return { state, reload: load };
}
