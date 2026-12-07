import { fetchInstructions } from "./api";
import { Markdown } from "./Markdown";
import { useLoad } from "./useLoad";

export function Instructions() {
  const { data, error } = useLoad(fetchInstructions, null);
  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        What the agent is told when it runs the queue, and when it works a
        claim. This page is read only.
      </p>
      {error && (
        <p role="alert" className="notice">
          The instructions could not be loaded. {error}
        </p>
      )}
      {data && (
        <>
          <section className="panel markdown">
            <Markdown text={data.queue} />
          </section>
          <section className="panel markdown">
            <Markdown text={data.claim} />
          </section>
        </>
      )}
    </>
  );
}
