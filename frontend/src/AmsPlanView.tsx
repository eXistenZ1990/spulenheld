import { useState } from "react";
import { Link } from "react-router-dom";
import { grams, place, t, title, type Inventory } from "./data";
import { suggest, type Plate, type Machine, type Limits } from "./amsPlan";
import { Filament } from "./Filament";

export function AmsPlan({
  plates,
  machines,
  data,
  limits,
  dry,
}: {
  plates: Plate[];
  machines: Machine[];
  data: Inventory;
  limits: Limits;
  dry: number[];
}) {
  const [index, setIndex] = useState(plates[0].index);
  const [printer, setPrinter] = useState<number>();
  const machine = machines.find((m) => m.id === printer) ?? machines[0];
  const plate = plates.find((p) => p.index === index)!;
  const rows = suggest(plate.items, data, limits, dry, machine);
  const total = rows.reduce((sum, r) => sum + r.needed, 0);
  const used = rows.reduce((sum, r) => sum + r.item.used, 0);
  return (
    <div className="ams-plan">
      <div className="plan-inputs">
        <label>
          {t("planPlate")}
          <select
            value={index}
            onChange={(e) => setIndex(Number(e.target.value))}
          >
            {plates.map((p) => (
              <option value={p.index} key={p.index}>
                {t("planPlate")} {p.index} ·{" "}
                {grams(p.items.reduce((sum, r) => sum + r.used, 0))}
              </option>
            ))}
          </select>
        </label>
        {machine && (
          <label>
            {t("planDevice")}
            <select
              value={machine.id}
              onChange={(e) => setPrinter(Number(e.target.value))}
            >
              {machines.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} · {t(m.status)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <div className="plan-total" role="status">
        <b>
          {t("planMatched")} {rows.filter((r) => r.pick).length} / {rows.length}
        </b>
        <span>
          {grams(used)} · {t("planNeed")} <strong>{grams(total)}</strong>
        </span>
      </div>
      <p>{t(machine ? "planAdvice" : "planOffline")}</p>
      {rows.map(({ item, needed, pick, bay, short, approx }) => (
        <article key={item.id} className="ams-demand">
          <div className="ams-request">
            <i aria-hidden style={{ background: "#" + item.color }} />
            <b>
              F{item.id} · {item.material} #{item.color}
            </b>
            <span>
              {grams(item.used)} · {t("planNeed")} {grams(needed)}
            </span>
          </div>
          {pick ? (
            <>
              <Link className="plan-row" to={"/spools/" + pick.row.id}>
                <Filament
                  colors={pick.colors.map((c) => "#" + c)}
                  level={Number(pick.row.percent) / 100}
                />
                <div>
                  <b>
                    {pick.row.number} · {title(data, "products", pick.product)}
                  </b>
                  <p>
                    {place(data, pick.row.location_id)} · {grams(pick.left)}{" "}
                    {t("planNow")}
                  </p>
                </div>
                <div>
                  <b>
                    {t("planLeft")} {grams(pick.left - item.used)}
                  </b>
                  <p>
                    {t(approx ? "planNear" : "planExact")} ·{" "}
                    {pick.colors.map((c) => "#" + c).join(" / ")}
                  </p>
                </div>
              </Link>
              <div className="ams-actions">
                {machine && (
                  <b>
                    {bay
                      ? bay.name +
                        " · " +
                        t(
                          pick.loaded
                            ? "planKeep"
                            : bay.occupied
                              ? "planSwap"
                              : "planLoad",
                        )
                      : t("planNoSlot")}
                  </b>
                )}
                {pick.warning && <strong>{t("planDry")}</strong>}
                {pick.colors.length > 1 && <strong>{t("planMulti")}</strong>}
              </div>
            </>
          ) : (
            <p>
              {short ? t("planMissing") + " " + grams(short) : t("planNone")}
            </p>
          )}
        </article>
      ))}
    </div>
  );
}
