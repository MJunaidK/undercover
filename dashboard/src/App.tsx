import { useSyncExternalStore } from "react";
import { ClaimPage } from "./ClaimPage";
import { Queue } from "./Queue";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}

function Page({ hash }: { hash: string }) {
  const claimId = /^#\/claims\/(.+)$/.exec(hash)?.[1];
  return claimId ? <ClaimPage claimId={claimId} /> : <Queue />;
}

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  return (
    <>
      <header className="bar">
        <a className="brand" href="#/">
          UnderCover
        </a>
      </header>
      <main>
        <Page hash={hash} />
      </main>
    </>
  );
}
