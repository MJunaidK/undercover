import { fetchCurrentRun, type Run } from "./api";
import { TodoChip } from "./Chips";
import { dateTime } from "./format";
import { useLoad } from "./useLoad";

const keepPolling = () => true;

function RunBody({ run }: Readonly<{ run: Run }>) {
  const finished = run.finished_at !== null;
  const done = run.todos.filter((todo) => todo.status === "done").length;
  return (
    <>
      <h2>{finished ? "Last run" : "Current run"}</h2>
      <p className="muted">
        <span className={`chip ${finished ? "decided" : "in_progress"}`}>
          {finished ? "Finished" : "Running"}
        </span>{" "}
        Started {dateTime(run.started_at)}. It may work up to {run.cap} claims.
        {run.todos.length > 0 &&
          ` ${String(done)} of ${String(run.todos.length)} to-do items done.`}
      </p>
      {run.todos.length === 0 ? (
        <p className="muted">The agent has not written its to-do list yet.</p>
      ) : (
        <ul className="todos" aria-label="To-do list">
          {run.todos.map((todo) => (
            <li key={todo.task}>
              <TodoChip status={todo.status} />
              <span>{todo.task}</span>
            </li>
          ))}
        </ul>
      )}
      {run.summary && (
        <>
          <h3>Summary for the handlers</h3>
          <p className="summary">{run.summary}</p>
        </>
      )}
    </>
  );
}

export function RunPanel() {
  const { data, error } = useLoad(fetchCurrentRun, null, keepPolling);
  if (!data) {
    return error ? (
      <p role="alert" className="notice">
        The run could not be loaded. {error}
      </p>
    ) : null;
  }
  return (
    <section className="panel run">
      {data.run ? (
        <RunBody run={data.run} />
      ) : (
        <>
          <h2>Run</h2>
          <p className="muted">
            No run yet. The agent&apos;s to-do list appears here when it starts
            one.
          </p>
        </>
      )}
    </section>
  );
}
