import { Link } from "react-router-dom";
import { grams, t, type Row } from "./data";

/** Takes the tare of a spool from the user's own empty spools. */
export function EmptyChoice({
  empties,
  chosen,
  onChoose,
}: {
  empties: Row[];
  chosen: string;
  onChoose: (id: string) => void;
}) {
  // A new tab keeps what was typed into the form; the list here refreshes
  // once the entry is saved.
  const manage = (
    <Link to="/empties" target="_blank">
      {t(empties.length ? "manageEmpties" : "firstEmpty")}
    </Link>
  );
  if (!empties.length) return <div className="empty-choice">{manage}</div>;
  return (
    <div className="empty-choice">
      <label>
        {t("ownEmpty")}
        <select value={chosen} onChange={(e) => onChoose(e.target.value)}>
          <option value="">{t("pickEmpty")}</option>
          {empties.map((row) => (
            <option key={String(row.id)} value={String(row.id)}>
              {`${row.name} (${grams(Number(row.tare))})`}
            </option>
          ))}
        </select>
      </label>
      {manage}
    </div>
  );
}
