import { useState } from "react";
import { fetchHandlers, signOff } from "./api";
import { money } from "./format";
import { useLoad } from "./useLoad";

export function SignOffPanel({
  claimId,
  amount,
  onSigned,
}: Readonly<{ claimId: string; amount: number; onSigned: () => void }>) {
  const { data: handlers } = useLoad(fetchHandlers, null);
  const [handlerId, setHandlerId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const submit = () => {
    setError(null);
    signOff(claimId, handlerId).then(onSigned, (failure: unknown) => {
      setError(failure instanceof Error ? failure.message : "Failed");
    });
  };

  return (
    <section className="panel">
      <h2>Sign-off</h2>
      <p>
        The payout of <span className="mono">{money(amount)}</span> needs a
        handler's sign-off. Signing off pays it.
      </p>
      <div className="signoff">
        <label htmlFor="handler">Handler signing off</label>
        <select
          id="handler"
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          <option value="">Choose a handler</option>
          {handlers?.map((handler) => (
            <option key={handler.handler_id} value={handler.handler_id}>
              {handler.name}
            </option>
          ))}
        </select>
        <button type="button" disabled={!handlerId} onClick={submit}>
          Sign off
        </button>
      </div>
      {error && (
        <p role="alert" className="signoff-error">
          The sign-off did not go through. {error}
        </p>
      )}
    </section>
  );
}
