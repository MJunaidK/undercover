import { useSyncExternalStore } from "react";
import { ClaimPage } from "./ClaimPage";
import { Instructions } from "./Instructions";
import { Queue } from "./Queue";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}

function Page({ hash }: Readonly<{ hash: string }>) {
  if (hash === "#/instructions") return <Instructions />;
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
        <nav>
          <a
            href="#/"
            aria-current={hash === "#/instructions" ? undefined : "page"}
          >
            Claims
          </a>
          <a
            href="#/instructions"
            aria-current={hash === "#/instructions" ? "page" : undefined}
          >
            Instructions
          </a>
        </nav>
      </header>
      <main>
        <Page hash={hash} />
      </main>
    </>
  );
}
