import { useEffect, useState } from "react";

const POLL_MS = 2000;

interface Loaded<A, T> {
  arg: A;
  data: T | null;
  error: string | null;
}

const never = () => false;

/**
 * Loads data when `arg` changes. While `shouldPoll` says the data is still
 * changing it loads again every two seconds, and once more after it stops, to
 * catch the last write.
 */
export function useLoad<A, T>(
  load: (arg: A) => Promise<T>,
  arg: A,
  shouldPoll: (data: T) => boolean = never,
) {
  const [state, setState] = useState<Loaded<A, T> | null>(null);
  const [reloads, setReloads] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    let live = false;
    const run = () => {
      load(arg).then(
        (data) => {
          if (cancelled) return;
          setState({ arg, data, error: null });
          const more = shouldPoll(data);
          if (more || live) timer = window.setTimeout(run, POLL_MS);
          live = more;
        },
        (error: unknown) => {
          if (cancelled) return;
          const message = error instanceof Error ? error.message : "Failed";
          setState((previous) => ({
            arg,
            data: previous?.arg === arg ? previous.data : null,
            error: message,
          }));
        },
      );
    };
    run();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [load, arg, shouldPoll, reloads]);

  const current = state?.arg === arg ? state : null;
  return {
    data: current?.data ?? null,
    error: current?.error ?? null,
    reload: () => {
      setReloads((count) => count + 1);
    },
  };
}
