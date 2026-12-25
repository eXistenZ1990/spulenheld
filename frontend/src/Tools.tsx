import { useState, useRef, useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Download, QrCode, HardDrive, FileUp, Smartphone } from "lucide-react";
import { api, clearCache, inStock, t, title, type Inventory } from "./data";
import { Button } from "./ui/button";
import { Notifications } from "./Notifications";
import { OwnPassword, Users } from "./Accounts";

/** The server refuses larger PDFs. */
const MAX_LABELS = 500;

export function Labels({ data }: { data: Inventory }) {
  const { kind = "spools", id } = useParams();
  const key = kind === "locations" ? "locations" : "spools";
  const [size, resize] = useState([62, 29]);
  const [chosen, select] = useState<number[]>(id ? [Number(id)] : []);
  const [everything, showEverything] = useState(false);
  // Empty and archived spools need no label, except one opened from its page.
  const rows = data[key].filter(
    (r) =>
      key !== "spools" ||
      everything ||
      inStock(r) ||
      chosen.includes(Number(r.id)),
  );
  const pdf = useMutation({
    mutationFn: async (form: FormData) => {
      const ids = chosen.flatMap((id) =>
        Array(Number(form.get("copies"))).fill(id),
      );
      const res = await fetch("/api/v1/labels", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          kind: key,
          ids,
          width: size[0],
          height: size[1],
          sheet: form.get("sheet") === "on",
          origin: location.origin,
        }),
      });
      if (!res.ok) throw Error(t("fileError"));
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      a.download = "Spulenheld.pdf";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    },
  });
  return (
    <>
      <h1>{t("labels")}</h1>
      <form
        className="panel editor"
        onSubmit={(e) => {
          e.preventDefault();
          pdf.mutate(new FormData(e.currentTarget));
        }}
      >
        <div className="flex flex-wrap gap-2">
          {(["spools", "locations"] as const).map((k) => (
            <Button
              asChild
              key={k}
              variant={key === k ? "default" : "secondary"}
            >
              <Link to={"/labels/" + k} onClick={() => select([])}>
                {t(k)}
              </Link>
            </Button>
          ))}
        </div>
        <div className="flex gap-2 flex-wrap">
          {[
            [62, 29],
            [54, 25],
            [40, 20],
            [70, 37],
          ].map((pair) => (
            <Button
              key={pair[0]}
              type="button"
              variant="secondary"
              onClick={() => resize(pair)}
            >
              {pair.join(" × ")} mm
            </Button>
          ))}
        </div>
        <div className="pair">
          {["width", "height"].map((field, i) => (
            <label key={field}>
              {t(field)}
              <input
                type="number"
                step="0.1"
                min={i ? 15 : 30}
                max={i ? 287 : 200}
                value={size[i] || ""}
                required
                onChange={(e) =>
                  resize(
                    size.map((v, j) => (j === i ? Number(e.target.value) : v)),
                  )
                }
              />
            </label>
          ))}
          <label>
            {t("copies")}
            <input
              type="number"
              name="copies"
              min={1}
              max={Math.max(
                1,
                Math.floor(MAX_LABELS / Math.max(1, chosen.length)),
              )}
              defaultValue={1}
              required
            />
          </label>
          <label className="check">
            <input type="checkbox" name="sheet" />
            {t("sheet")}
          </label>
        </div>
        {key === "spools" && (
          <label className="check">
            <input
              type="checkbox"
              checked={everything}
              onChange={(e) => {
                showEverything(e.target.checked);
                // Hidden spools must not stay selected.
                if (!e.target.checked)
                  select(
                    data.spools
                      .filter(
                        (r) =>
                          (inStock(r) || Number(r.id) === Number(id)) &&
                          chosen.includes(Number(r.id)),
                      )
                      .map((r) => Number(r.id)),
                  );
              }}
            />
            {t("labelsEverything")}
          </label>
        )}
        <label className="check">
          <input
            type="checkbox"
            checked={!!rows.length && chosen.length === rows.length}
            onChange={(e) =>
              select(e.target.checked ? rows.map((r) => Number(r.id)) : [])
            }
          />
          {t("all")} ({chosen.length}/{rows.length})
        </label>
        <div className="history">
          {!rows.length && <p>{t("start")}</p>}
          {rows.map((r) => (
            <label key={Number(r.id)} className="check py-2">
              <input
                type="checkbox"
                checked={chosen.includes(Number(r.id))}
                onChange={(e) =>
                  select(
                    e.target.checked
                      ? [...chosen, Number(r.id)]
                      : chosen.filter((i) => i !== r.id),
                  )
                }
              />
              {r.number} {title(data, key, r)}
            </label>
          ))}
        </div>
        {chosen.length > MAX_LABELS && <p role="status">{t("labelsLimit")}</p>}
        {pdf.error && <p role="alert">{pdf.error.message}</p>}
        <Button
          disabled={
            !chosen.length || chosen.length > MAX_LABELS || pdf.isPending
          }
        >
          <Download size={18} />
          {t("pdf")}
        </Button>
      </form>
    </>
  );
}
export function qrPath(value: string) {
  try {
    const u = new URL(value, location.origin);
    const m = u.pathname.match(/^\/(s|l)\/(\d+)$/);
    if (m && ["http:", "https:"].includes(u.protocol))
      return (m[1] === "s" ? "/spools/" : "/locations/") + m[2];
  } catch {
    return null;
  }
  return null;
}
export function Scanner() {
  const video = useRef<HTMLVideoElement>(null),
    nav = useNavigate();
  const [error, set] = useState("");
  const canvas = useRef(document.createElement("canvas"));
  async function read(source: CanvasImageSource, w: number, h: number) {
    const jsQR = (await import("jsqr")).default;
    const c = canvas.current,
      scale = Math.min(1, 1280 / Math.max(w, h));
    c.width = w * scale;
    c.height = h * scale;
    const ctx = c.getContext("2d", { willReadFrequently: true })!;
    ctx.drawImage(source, 0, 0, c.width, c.height);
    const code = jsQR(
      ctx.getImageData(0, 0, c.width, c.height).data,
      c.width,
      c.height,
    );
    const path = code && qrPath(code.data);
    if (path) {
      nav(path);
      return true;
    }
    return false;
  }
  useEffect(() => {
    let stream: MediaStream | undefined,
      timer: number,
      stop = false;
    const end = () => stream?.getTracks().forEach((track) => track.stop());
    async function start() {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" } },
        });
        const element = video.current;
        if (stop || !element) {
          end();
          return;
        }
        element.srcObject = stream;
        await element.play();
        const frame = async () => {
          if (stop) return;
          if (
            element.videoWidth &&
            (await read(element, element.videoWidth, element.videoHeight))
          )
            return;
          timer = window.setTimeout(frame, 250);
        };
        await frame();
      } catch {
        if (!stop) set("cameraError");
      }
    }
    start();
    return () => {
      stop = true;
      end();
      clearTimeout(timer);
    };
  }, []);
  return (
    <>
      <h1>{t("scanQr")}</h1>
      <div className="panel editor">
        <p>{t("qrHelp")}</p>
        <video
          ref={video}
          muted
          playsInline
          className="w-full rounded-xl bg-black max-h-96"
        />
        {error && <p role="alert">{t(error)}</p>}
        <label>
          {t("photo")}
          <input
            type="file"
            accept="image/*"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              try {
                const img = await createImageBitmap(file);
                if (!(await read(img, img.width, img.height))) set("qrError");
                img.close();
              } catch {
                set("qrError");
              }
            }}
          />
        </label>
      </div>
    </>
  );
}
async function send(path: string, file: File) {
  const result = await fetch("/api/v1/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  });
  if (!result.ok)
    throw Error(t(result.status === 409 ? "conflict" : "fileError"));
  return result.json();
}
function Restore() {
  const backups = useQuery<{
    hours: number;
    files: { name: string; size: number }[];
  }>({
    queryKey: ["backups"],
    queryFn: () => api("backups"),
    refetchInterval: 60000,
  });
  const [file, set] = useState<File>();
  const create = useMutation({
    mutationFn: () => api("backups", "POST"),
    onSuccess: () => backups.refetch(),
  });
  const restore = useMutation({
    mutationFn: () => send("restore", file!),
    onSuccess: () => {
      clearCache();
      location.replace("/");
    },
  });
  return (
    <article className="panel">
      <h2>
        <HardDrive />
        {t("backups")}
      </h2>
      <p>{t("secretHint")}</p>
      <p>
        {t("hours")} · {backups.data?.hours ?? "—"}
      </p>
      <Button disabled={create.isPending} onClick={() => create.mutate()}>
        {t("backupNow")}
      </Button>
      {create.isSuccess && (
        <p role="status">
          {t("saved")} · {create.data.name}
        </p>
      )}
      {(create.error || backups.error) && <p role="alert">{t("failed")}</p>}
      <div className="history">
        {backups.data?.files.map((f) => (
          <a
            key={f.name}
            className="line"
            href={"/api/v1/backups/" + f.name}
            download
          >
            <span>
              {f.name} · {Math.ceil(f.size / 1024)} KB
            </span>
            <Download size={17} />
          </a>
        ))}
      </div>
      <label>
        {t("backupFile")}
        <input
          type="file"
          accept=".shb"
          onChange={(e) => set(e.target.files?.[0])}
        />
      </label>
      <Button
        disabled={!file || restore.isPending}
        variant="danger"
        onClick={() => confirm(t("restoreWarn")) && restore.mutate()}
      >
        {t("restore")}
      </Button>
      {restore.error && <p role="alert">{restore.error.message}</p>}
    </article>
  );
}
function Transfer({ write }: { write: boolean }) {
  const client = useQueryClient();
  const [file, set] = useState<File>(),
    [fmt, format] = useState("json");
  const upload = useMutation({
    mutationFn: (preview: boolean) =>
      send("import/" + fmt + "?preview=" + preview, file!),
    onSuccess: (_, preview) => {
      if (!preview) client.invalidateQueries();
    },
  });
  return (
    <article className="panel">
      <h2>
        <FileUp />
        {t("transfer")}
      </h2>
      <div className="flex gap-2 flex-wrap">
        {["csv", "json"].map((f) => (
          <Button asChild variant="secondary" key={f}>
            <a href={"/api/v1/export/" + f} download>
              <Download size={16} />
              {t("export")} · {f.toUpperCase()}
            </a>
          </Button>
        ))}
      </div>
      {write && (
        <>
          <p>{t("append")}</p>
          <label>
            {t("import")}
            <select
              disabled={upload.isPending}
              value={fmt}
              onChange={(e) => {
                format(e.target.value);
                upload.reset();
              }}
            >
              <option value="json">Spulenheld JSON</option>
              <option value="csv">Spulenheld CSV</option>
              <option value="spoolman">Spoolman JSON · /api/v1/spool</option>
            </select>
          </label>
          <input
            aria-label={t("import") + " " + fmt}
            disabled={upload.isPending}
            type="file"
            accept=".csv,.json"
            onChange={(e) => {
              set(e.target.files?.[0]);
              upload.reset();
            }}
          />
          <Button
            disabled={!file || upload.isPending}
            onClick={() => upload.mutate(true)}
          >
            {t("preview")}
          </Button>
          {upload.error && <p role="alert">{upload.error.message}</p>}
          {upload.data && (
            <>
              <p>
                {Object.keys(upload.data)
                  .map((k) => t(k) + " " + upload.data[k])
                  .join(" · ")}
              </p>
              {upload.variables ? (
                <Button onClick={() => upload.mutate(false)}>
                  {t("apply")}
                </Button>
              ) : (
                <b>{t("imported")}</b>
              )}
            </>
          )}
        </>
      )}
    </article>
  );
}
function Pairing() {
  const [url, setUrl] = useState(location.origin);
  const [image, setImage] = useState("");
  const [left, tick] = useState(0);
  const issue = useMutation({
    mutationFn: async () => {
      const qr = await import("qrcode");
      const ticket = await api("mobile/pair", "POST");
      const base = url === location.origin ? ticket.url : url;
      const origin = new URL(base);
      if (
        !/^https?:$/.test(origin.protocol) ||
        origin.username ||
        origin.password
      )
        throw Error();
      const png = await qr.toDataURL(
        JSON.stringify({ version: 1, url: origin.origin, code: ticket.code }),
        { width: 320, margin: 4 },
      );
      return { png, base: origin.origin, seconds: ticket.seconds };
    },
    onSuccess: ({ png, base, seconds }) => {
      setImage(png);
      setUrl(base);
      tick(seconds);
    },
  });
  useEffect(() => {
    if (!left) {
      setImage("");
      return;
    }
    const timer = setTimeout(() => tick(left - 1), 1000);
    return () => clearTimeout(timer);
  }, [left]);
  return (
    <article className="panel">
      <h2>
        <Smartphone />
        {t("pairApp")}
      </h2>
      <p>{t("pairHint")}</p>
      <label>
        {t("serverUrl")}
        <input
          type="url"
          disabled={issue.isPending}
          value={url}
          onChange={(e) => {
            setUrl(e.target.value);
            tick(0);
          }}
        />
      </label>
      {/^http:|localhost|127\.0\.0\.1/.test(url) && <p>{t("lanHint")}</p>}
      <Button
        disabled={!url || issue.isPending}
        onClick={() => {
          tick(0);
          issue.mutate();
        }}
      >
        {t("pairNew")}
      </Button>
      {issue.error && <p role="alert">{t("failed")}</p>}
      {image && left > 0 && (
        <>
          <img
            className="self-center w-full max-w-80"
            src={image}
            alt={t("pairApp")}
          />
          <p>
            {t("expires")} {left} s
          </p>
        </>
      )}
    </article>
  );
}
export function Tools({ role, username }: { role: string; username: string }) {
  return (
    <div className="dashboard">
      <h1>{t("tools")}</h1>
      <div className="pair">
        <div className="grid gap-5 content-start">
          <Pairing />
          <article className="panel">
            <h2>
              <QrCode />
              {t("labels")}
            </h2>
            <Button asChild>
              <Link to="/labels/spools">{t("pdf")}</Link>
            </Button>
          </article>
          <article className="panel">
            <h2>
              <Smartphone />
              {t("cache")}
            </h2>
            <p>{t("cacheHint")}</p>
            <label className="check">
              <input
                type="checkbox"
                checked={!!localStorage.offlineUser}
                onChange={async (e) => {
                  if (e.target.checked) {
                    const s = await api("session");
                    localStorage.offlineUser = s.user.username;
                  } else clearCache();
                  location.reload();
                }}
              />
              {t("cache")}
            </label>
          </article>
          <Transfer write={role !== "reader"} />
          <OwnPassword />
        </div>
        {role === "admin" && (
          <div className="grid gap-5 content-start">
            <Users me={username} />
            <Restore />
            <Notifications />
          </div>
        )}
      </div>
    </div>
  );
}
