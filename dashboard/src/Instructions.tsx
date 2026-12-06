import { fetchInstructions } from "./api";
import { Markdown } from "./Markdown";
import { useLoad } from "./useLoad";

export function Instructions() {
  const { data: text, error } = useLoad(fetchInstructions, null);
  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        What the agent is told on every claim. This page is read only.
      </p>
      {error && (
        <p role="alert" className="notice">
          The instructions could not be loaded. {error}
        </p>
      )}
      {text !== null && (
        <section className="panel markdown">
          <Markdown text={text} />
        </section>
      )}
    </>
  );
}
