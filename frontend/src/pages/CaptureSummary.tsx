export default function CaptureSummary({
  observation,
}: {
  observation: unknown;
}) {
  if (!observation || typeof observation !== "object") return null;
  const { capture_profile, signals, unavailable } = observation as Record<
    string,
    unknown
  >;
  if (
    typeof capture_profile !== "string" ||
    !signals ||
    typeof signals !== "object" ||
    !Array.isArray(unavailable) ||
    !unavailable.every((key) => typeof key === "string")
  )
    return null;
  const flags = Object.entries(signals).filter(
    ([, value]) => typeof value === "boolean",
  );
  return (
    <section
      aria-label="Capture profile"
      className="my-3 text-sm wrap-anywhere"
    >
      <b>Capture profile · {capture_profile}</b>
      <ul className="mt-1 space-y-1">
        {flags.map(([key, value]) => (
          <li key={key}>
            {key.replaceAll("_", " ")} · {value ? "Yes" : "No"}
          </li>
        ))}
      </ul>
      {unavailable.length > 0 && <p>Not captured · {unavailable.join(", ")}</p>}
    </section>
  );
}
