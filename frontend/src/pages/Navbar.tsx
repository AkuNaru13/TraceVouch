import { useRef, useState } from "react";
import { api, forget } from "../session";
export default function Navbar({ email }: { email?: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  return (
    <nav
      aria-label="Account"
      className="flex items-center justify-end flex-wrap gap-3 text-sm min-w-0"
    >
      <a className="hover:underline" href="/about">
        About
      </a>
      <a className="hover:underline" href="/contact">
        Contact
      </a>
      {email ? (
        <>
          <button
            className="hover:underline"
            onClick={() => dialog.current?.showModal()}
          >
            Account
          </button>
          <dialog
            onClose={(event) => {
              event.currentTarget.querySelector("form")?.reset();
              setError("");
            }}
            ref={dialog}
            aria-labelledby="erase-title"
            className="m-auto max-w-sm rounded-xl p-6 bg-base-100 text-base-content backdrop:bg-black/50"
          >
            <form
              className="grid gap-4"
              onSubmit={async (event) => {
                event.preventDefault();
                const form = event.currentTarget;
                const values = new FormData(form);
                try {
                  await api("/auth/delete", "POST", Object.fromEntries(values));
                  forget();
                  location.replace("/login");
                } catch (e) {
                  setError(String(e));
                } finally {
                  form.reset();
                }
              }}
            >
              <h2 id="erase-title">Account</h2>
              <p className="wrap-anywhere text-sm">
                Signed in as <strong>{email}</strong>
              </p>
              <h3 className="border-t border-base-300 pt-4 font-semibold">
                Delete your account
              </h3>
              <p>
                This permanently removes your local recordings, scenarios, runs
                and budgets and signs you out everywhere. Backups and exported
                copies remain separate.
              </p>
              <label>
                Password
                <input
                  className="input w-full"
                  required
                  type="password"
                  name="password"
                  autoComplete="current-password"
                />
              </label>
              <label>
                Type DELETE to confirm
                <input
                  className="input w-full"
                  required
                  pattern="DELETE"
                  name="confirm"
                />
              </label>
              {error && <p role="alert">{error}</p>}
              <button
                className="btn"
                type="button"
                onClick={() => {
                  dialog.current?.close();
                }}
              >
                Cancel
              </button>
              <button className="btn btn-error" type="submit">
                Delete account permanently
              </button>
            </form>
          </dialog>
          <button
            aria-label="Log out"
            className="btn btn-sm"
            onClick={async () => {
              if (
                document.querySelector("[data-unsaved]") &&
                !confirm("Discard unsaved changes?")
              )
                return;
              try {
                await api("/auth/logout", "POST");
              } catch {
                alert(
                  "Server logout unconfirmed. This tab will clear the session.",
                );
              } finally {
                forget();
                location.replace("/login");
              }
            }}
          >
            Log out
          </button>
        </>
      ) : (
        <>
          <a href="/login">Log in</a>
          <a href="/signup">Sign up</a>
        </>
      )}
    </nav>
  );
}
