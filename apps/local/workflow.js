export function approved(art, decision) {
  return (
    !!art &&
    decision?.action === "approve" &&
    decision.concept === art.id &&
    decision.hash === art.hash
  );
}
export function status(j) {
  if (!j) return "Draft";
  if (j.status === "done")
    return JSON.parse(j.result).machine === "EXPORTED"
      ? "Export validated"
      : "Embroidery review";
  return (
    { queued: "Digitizing queued", running: "Digitizing" }[j.status] || j.status
  );
}
