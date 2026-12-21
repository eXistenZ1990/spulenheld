import { useState, useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell, BellRing } from "lucide-react";
import { api, t } from "./data";
import { money, useShop, type Shop, type Offer } from "./shop";
import { Button } from "./ui/button";

export function BambuAssignment({ id, write }: { id: number; write: boolean }) {
  const { data } = useShop();
  const current = data?.products?.[id];
  if (!data?.enabled || !current) return null;
  return <Assignment key={id} shop={data} id={id} write={write} />;
}

function Assignment({
  shop,
  id,
  write,
}: {
  shop: Shop;
  id: number;
  write: boolean;
}) {
  const current = shop.products[id];
  const [choice, setChoice] = useState(current.manual ?? "");
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: () => api("offers/" + id, "PUT", { sku: choice || null }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["offers"] }),
  });
  const linked = shop.rows[current.sku ?? ""];
  const preview = choice ? shop.rows[choice] : !current.manual ? linked : null;
  return (
    <details className="shop-assignment">
      <summary>
        {t("offersAssign")}
        {linked ? " · " + linked.name : ""}
      </summary>
      <p>{t("assignmentHelp")}</p>
      {write && (
        <form
          className="grid gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate();
          }}
        >
          <label>
            {t("offersVariant")}
            <select
              value={choice}
              onChange={(e) => {
                setChoice(e.target.value);
                save.reset();
              }}
            >
              <option value="">{t("offersAuto")}</option>
              <option value="-">{t("offersNone")}</option>
              {choice && choice !== "-" && !preview && (
                <option value={choice}>
                  {t("offersStale")} · {choice}
                </option>
              )}
              {Object.values(shop.rows)
                .sort((a, b) => a.name.localeCompare(b.name))
                .map((r) => (
                  <option key={r.sku} value={r.sku}>
                    {r.name} · {money(r.price)}
                  </option>
                ))}
            </select>
          </label>
          {preview && (
            <div className="flex gap-3 items-center">
              {preview.photo && (
                <img
                  className="basket-photo"
                  alt=""
                  src={"/api/v1/offers/" + preview.sku + "/photo"}
                />
              )}
              <b>{preview.name}</b>
            </div>
          )}
          {!choice && !linked && !current.manual && <p>{t("offersNoMatch")}</p>}
          <div className="flex items-center gap-3">
            <Button
              disabled={save.isPending || choice === (current.manual ?? "")}
            >
              {t("save")}
            </Button>
            {save.isSuccess && <span role="status">{t("saved")}</span>}
          </div>
          {save.error && <p role="alert">{save.error.message}</p>}
        </form>
      )}
    </details>
  );
}

export function PriceBell({
  sku,
  shop,
  row,
}: {
  sku: string;
  shop: Shop;
  row?: Offer;
}) {
  const watch = shop.watches[sku];
  const name = row?.name ?? watch?.name;
  const dialog = useRef<HTMLDialogElement>(null);
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const change = useMutation({
    mutationFn: (body: object) => api("offers/" + sku + "/watch", "PUT", body),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["offers"] });
      dialog.current?.close();
    },
  });
  const label = t(watch ? "editAlarm" : "addAlarm");
  return (
    <>
      <button
        className="price-bell"
        type="button"
        aria-label={label + " · " + name}
        title={label}
        data-active={!!watch}
        onClick={() => {
          change.reset();
          setOpen(true);
          dialog.current?.showModal();
        }}
      >
        {watch ? <BellRing size={20} /> : <Bell size={20} />}
      </button>
      <dialog
        ref={dialog}
        aria-label={t("priceAlarm")}
        className="watch-dialog"
        onClose={() => setOpen(false)}
      >
        {open && (
          <form
            className="grid gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              const form = new FormData(e.currentTarget);
              change.mutate({
                target: form.get("target")
                  ? Math.round(Number(form.get("target")) * 100)
                  : null,
                restock: form.has("restock"),
              });
            }}
          >
            <h2>{t("priceAlarm")}</h2>
            <strong>{name}</strong>
            {row && (
              <>
                <p>
                  {t("alarmPrice")} · {money(row.price)}
                </p>
                <AlarmFields initial={watch} />
                <p>{t("offersNotice")}</p>
                {!shop.channels && <p role="status">{t("alarmChannels")}</p>}
              </>
            )}
            <div className="flex gap-2 flex-wrap">
              {row && <Button disabled={change.isPending}>{t("save")}</Button>}
              <Button
                type="button"
                variant="secondary"
                onClick={() => dialog.current?.close()}
              >
                {t("cancel")}
              </Button>
              {watch && (
                <Button
                  type="button"
                  variant="ghost"
                  disabled={change.isPending}
                  onClick={() => change.mutate({})}
                >
                  {t("removeAlarm")}
                </Button>
              )}
            </div>
            {change.error && <p role="alert">{change.error.message}</p>}
          </form>
        )}
      </dialog>
    </>
  );
}

function AlarmFields({ initial }: { initial?: Shop["watches"][string] }) {
  const [restock, setRestock] = useState(initial?.restock ?? false);
  return (
    <>
      <label>
        {t("offersTarget")}
        <input
          name="target"
          type="number"
          min=".01"
          max="9999.99"
          step=".01"
          required={!restock}
          defaultValue={initial?.target ? initial.target / 100 : ""}
        />
      </label>
      <label>
        <input
          name="restock"
          type="checkbox"
          checked={restock}
          onChange={(e) => setRestock(e.target.checked)}
        />
        {t("offersAlert")}
      </label>
    </>
  );
}
