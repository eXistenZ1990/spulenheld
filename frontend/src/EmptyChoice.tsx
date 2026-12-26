import { Link } from "react-router-dom";
import { grams, t, type Row, type Value } from "./data";

const label = (name: Value, tare: Value) => `${name} (${grams(Number(tare))})`;
/** Takes the tare and name of a spool's empty spool from the user's own ones. */
export function EmptyChoice({
  empties,
  name,
  tare,
  onChoose,
}: {
  empties: Row[];
  /** What the form holds and saves; the list may have changed since. */
  name: string;
  tare: number;
  onChoose: (id: string) => void;
}) {
  // A new tab keeps what was typed into the form; the list here refreshes
  // once the entry is saved.
  const manage = (
    <Link to="/empties" target="_blank">
      {t(empties.length ? "manageEmpties" : "firstEmpty")}
    </Link>
  );
  if (!empties.length && !name)
    return <div className="empty-choice">{manage}</div>;
  const entry = empties.find(
    (row) => row.name === name && Number(row.tare) === tare,
  );
  const changed = name !== "" && !entry;
  return (
    <div className="empty-choice">
      <label>
        {t("ownEmpty")}
        <select
          value={changed ? "changed" : String(entry?.id ?? "")}
          onChange={(e) => onChoose(e.target.value)}
        >
          <option value="">{t("pickEmpty")}</option>
          {changed && <option value="changed">{label(name, tare)}</option>}
          {empties.map((row) => (
            <option key={String(row.id)} value={String(row.id)}>
              {label(row.name, row.tare)}
            </option>
          ))}
        </select>
      </label>
      {manage}
    </div>
  );
}
