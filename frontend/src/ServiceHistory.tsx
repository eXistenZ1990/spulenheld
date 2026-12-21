import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, t } from "./data";
import { Button } from "./ui/button";

type Entry = {
  id: number;
  performed: string;
  hours: number | null;
  notes: string;
  checklist: { task: string; done: boolean }[];
};

const path = (printer: number) => "printers/" + printer + "/maintenance";

function useServiceChange(printer: number, close: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id?: number; body?: object }) => {
      const url = path(printer);
      if (id === undefined) return api(url, "POST", body);
      return api(url + "/" + id, body ? "PUT" : "DELETE", body);
    },
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["service-history", printer] }),
        client.invalidateQueries({ queryKey: ["overview"] }),
      ]);
      close();
    },
    onError: async (error) => {
      // Someone saved this entry meanwhile: show their version, not the old copy.
      if (error.message !== t("conflict_changed")) return;
      await client.invalidateQueries({
        queryKey: ["service-history", printer],
      });
      close();
    },
  });
}

function ServiceForm({
  tasks = [],
  entry,
  purchased,
  name,
  change,
  cancel,
}: {
  tasks?: string[];
  entry?: Entry;
  purchased?: string | null;
  name?: string;
  change: ReturnType<typeof useServiceChange>;
  cancel: () => void;
}) {
  const today = new Date().toLocaleDateString("sv-SE");
  const quick = name !== undefined;
  const [items, setItems] = useState(
    () => entry?.checklist ?? tasks.map((task) => ({ task, done: false })),
  );
  const completed = items.filter((item) => item.done).map((item) => item.task);
  const selection = items.length ? { completed } : {};
  return (
    <form
      className="grid gap-3 w-full"
      onSubmit={(event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        const notes = String(data.get("notes"));
        const hours = data.get("hours");
        change.mutate({
          id: entry?.id,
          body: quick
            ? { notes, ...selection }
            : {
                ...selection,
                performed: String(data.get("performed")),
                hours: hours === "" ? null : Number(hours),
                notes,
                // The server refuses the edit if the entry changed meanwhile.
                ...(entry && {
                  expected: {
                    performed: entry.performed,
                    hours: entry.hours,
                    notes: entry.notes,
                    checklist: entry.checklist ?? [],
                  },
                }),
              },
        });
      }}
    >
      <strong>
        {quick
          ? name + " · " + t("maintenanceConfirm")
          : t(entry ? "serviceEdit" : "serviceAdd")}
      </strong>
      {!quick && (
        <div className="pair">
          <label>
            {t("serviceDate")}
            <input
              type="date"
              name="performed"
              min={
                entry && purchased && entry.performed < purchased
                  ? undefined
                  : purchased || undefined
              }
              max={today}
              defaultValue={entry?.performed ?? today}
              required
            />
          </label>
          <label>
            {t("serviceMeter")}
            <input
              name="hours"
              type="number"
              min={0}
              step="0.01"
              defaultValue={entry?.hours ?? ""}
              placeholder={
                entry?.hours === null ? t("serviceUnknown") : undefined
              }
              required={entry?.hours !== null}
            />
          </label>
        </div>
      )}
      {items.length > 0 && (
        <fieldset className="grid gap-2 min-w-0">
          <legend className="font-semibold mb-2">
            {t("service_checklist")} ·{" "}
            <span aria-live="polite">
              {completed.length}/{items.length} {t("checklistDone")}
            </span>
          </legend>
          {items.map(({ task, done }) => (
            <label key={task} className="check gap-2 break-words">
              <input
                type="checkbox"
                className="shrink-0"
                checked={done}
                onChange={() =>
                  setItems((current) =>
                    current.map((item) =>
                      item.task === task ? { ...item, done: !item.done } : item,
                    ),
                  )
                }
              />
              <span className="min-w-0">{task}</span>
            </label>
          ))}
          {quick && completed.length < items.length && (
            <small>{t("checklistPartial")}</small>
          )}
        </fieldset>
      )}
      <label>
        {t(quick ? "serviceOptionalNotes" : "notes")}
        <textarea
          name="notes"
          rows={3}
          maxLength={5000}
          defaultValue={entry?.notes}
        />
      </label>
      {change.error && <p role="alert">{change.error.message}</p>}
      <div className="flex flex-wrap gap-2">
        <Button disabled={change.isPending}>
          {t(quick ? "serviceSave" : "save")}
        </Button>
        <Button
          type="button"
          variant="secondary"
          disabled={change.isPending}
          onClick={() => {
            change.reset();
            cancel();
          }}
        >
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}

export function CompleteService({
  tasks,
  printer,
  name,
}: {
  tasks: string[];
  printer: number;
  name: string;
}) {
  const [active, setActive] = useState(false);
  const close = () => setActive(false);
  const change = useServiceChange(printer, close);
  return active ? (
    <ServiceForm tasks={tasks} name={name} change={change} cancel={close} />
  ) : (
    <Button variant="secondary" onClick={() => setActive(true)}>
      {t("maintenanceDone")}
    </Button>
  );
}

export function ServiceHistory({
  tasks,
  printer,
  purchased,
  write,
}: {
  tasks: string[];
  printer: number;
  purchased: string | null;
  write: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [chosen, edit] = useState<Entry | "new" | null>(null);
  const close = () => edit(null);
  const history = useQuery<Entry[]>({
    queryKey: ["service-history", printer],
    queryFn: () => api(path(printer)),
    enabled: open,
  });
  // Someone else may delete the entry being edited; leave the edit mode then.
  const gone =
    !!chosen &&
    chosen !== "new" &&
    !!history.data &&
    !history.data.some((entry) => entry.id === chosen.id);
  const editing = gone ? null : chosen;
  const change = useServiceChange(printer, close);
  const locale = localStorage.lang || "de";
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="cursor-pointer font-semibold">
        {t("serviceHistory")}
      </summary>
      <div className="grid gap-3 py-3">
        {write && !editing && (
          <Button
            variant="secondary"
            className="justify-self-start"
            disabled={change.isPending}
            onClick={() => {
              change.reset();
              edit("new");
            }}
          >
            {t("serviceAdd")}
          </Button>
        )}
        {write && editing === "new" && (
          <ServiceForm
            tasks={tasks}
            purchased={purchased}
            change={change}
            cancel={close}
          />
        )}
        {!editing && change.error && <p role="alert">{change.error.message}</p>}
        {gone && <p role="status">{t("serviceGone")}</p>}
        {history.error && <p role="alert">{t("failed")}</p>}
        {history.isLoading && <p>{t("loading")}</p>}
        {history.data?.length === 0 && !editing && <p>{t("serviceEmpty")}</p>}
        {history.data?.map((entry) => (
          <div
            className="flex flex-wrap items-start gap-3 border-t border-[var(--line)] pt-3"
            key={entry.id}
          >
            {write &&
            editing &&
            editing !== "new" &&
            editing.id === entry.id ? (
              <ServiceForm
                entry={editing}
                purchased={purchased}
                change={change}
                cancel={close}
              />
            ) : (
              <>
                <div className="grow min-w-0">
                  <strong>
                    <time dateTime={entry.performed}>
                      {new Date(
                        entry.performed + "T12:00:00",
                      ).toLocaleDateString(locale)}
                    </time>{" "}
                    ·{" "}
                    {entry.hours === null
                      ? t("serviceUnknown")
                      : entry.hours.toLocaleString(locale) + " h"}
                  </strong>
                  {!!entry.checklist?.length && (
                    <div className="mt-2">
                      <small>
                        {entry.checklist.filter((item) => item.done).length}/
                        {entry.checklist.length} {t("checklistDone")}
                      </small>
                      <ul>
                        {entry.checklist
                          .filter((item) => item.done)
                          .map(({ task }) => (
                            <li key={task} className="break-words">
                              ✓ {task}
                            </li>
                          ))}
                      </ul>
                    </div>
                  )}
                  {entry.notes && (
                    <p className="whitespace-pre-wrap break-words">
                      {entry.notes}
                    </p>
                  )}
                </div>
                {write && !editing && (
                  <>
                    <Button
                      variant="secondary"
                      disabled={change.isPending}
                      onClick={() => {
                        change.reset();
                        edit(entry);
                      }}
                    >
                      {t("serviceEdit")}
                    </Button>
                    <Button
                      variant="ghost"
                      disabled={change.isPending}
                      onClick={() =>
                        confirm(t("serviceDelete")) &&
                        change.mutate({ id: entry.id })
                      }
                    >
                      {t("remove")}
                    </Button>
                  </>
                )}
              </>
            )}
          </div>
        ))}
      </div>
    </details>
  );
}
